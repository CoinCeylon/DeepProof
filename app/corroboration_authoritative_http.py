"""Authoritative account-bound corroboration HTTP composition.

Not registered with the public application until route integration.
"""

import logging
import re
import sqlite3

from datetime import datetime, timezone
from uuid import UUID

from starlette.responses import JSONResponse

from policy.models.proof import MidnightProofSubmission

from app import database
from app import corroboration_service as service

from app.corroboration_account_session import (
    build_account_session_validator,
)

from app.corroboration_session_boundary import (
    require_transactional_session,
)

from app.corroboration_idempotency import (
    SubmissionIdentity,
    IdempotencyConflict,
    IdempotencyUnavailable,
)

from app.corroboration_idempotent_acceptance import (
    execute_idempotent_corroboration,
)

from app.corroboration_http_adapter import (
    PROOF_FIELDS,
    REFUSAL_STATUS,
    ERROR_ALIASES,
)

from app.corroboration_http_contract import (
    validate_acceptance_result,
)


logger = logging.getLogger(__name__)


def refusal(code):
    code = ERROR_ALIASES.get(code, code)

    status = {
        **REFUSAL_STATUS,
        "IDEMPOTENCY_CONFLICT": 409,
        "INVALID_IDEMPOTENCY_KEY": 422,
    }

    if code not in status:
        code = "INTERNAL_ERROR"

    headers = {"Cache-Control": "no-store"}

    if status[code] == 401:
        headers["WWW-Authenticate"] = "Bearer"

    return JSONResponse(
        status_code=status[code],
        content={
            "detail": {
                "code": code,
                "message": code.replace("_", " ").capitalize(),
            },
        },
        headers=headers,
    )


from contextlib import contextmanager
from threading import Lock

# HTTP-boundary coordination only.
# Internal acceptance remains independently concurrent.
# SQLite remains authoritative for durable identities
# and atomic acceptance.
_http_submission_locks = tuple(
    Lock() for _ in range(256)
)


@contextmanager
def _http_submission_guard(idempotency_key, scope):
    if idempotency_key is None:
        yield
        return

    lock = _http_submission_locks[
        hash(scope) % len(_http_submission_locks)
    ]

    acquired = lock.acquire(timeout=10)

    if not acquired:
        raise service.CorroborationDependencyError(
            "Concurrent HTTP submission is still processing"
        )

    try:
        yield
    finally:
        lock.release()


def accept_authoritative_corroboration_http(
    *,
    identity,
    idempotency_key,
    submission_id,
    received_at,
    request_id,
    response,
    proof,
):
    """Authenticate, reconcile and execute a corroboration submission."""

    try:
        validator = build_account_session_validator(
            identity=identity,
            request_id=request_id,
        )

        # Validate the actual session before processing proof content.
        with database.transaction() as connection:
            require_transactional_session(
                connection=connection,
                validate_session=validator,
                authenticated_user_id=identity.user_id,
                authenticated_device_id=identity.device_id,
            )

        if idempotency_key is not None and (
            type(idempotency_key) is not str
            or re.fullmatch(
                r"[A-Za-z0-9._~-]{16,128}",
                idempotency_key,
            ) is None
        ):
            return refusal("INVALID_IDEMPOTENCY_KEY")

        try:
            if (
                type(submission_id) is not str
                or not submission_id.startswith("sub_")
            ):
                return refusal("INVALID_SUBMISSION_BINDING")

            parsed = UUID(submission_id[4:])

            if (
                parsed.version != 4
                or submission_id != "sub_" + str(parsed)
            ):
                return refusal("INVALID_SUBMISSION_BINDING")

        except (ValueError, TypeError):
            return refusal("INVALID_SUBMISSION_BINDING")

        if (
            not isinstance(received_at, datetime)
            or received_at.tzinfo is None
            or received_at.utcoffset()
                != timezone.utc.utcoffset(None)
            or received_at.microsecond != 0
        ):
            return refusal("INVALID_SUBMITTED_TIME")

        if response not in (
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        ):
            return refusal("INVALID_SUBMISSION")

        if type(proof) is not dict or set(proof) != PROOF_FIELDS:
            return refusal("INVALID_SUBMISSION")

        if (
            proof["request_id"] != request_id
            or proof["response"] != response
            or proof["action"] != "CORROBORATE"
            or proof["circle_id"] != identity.circle_id
        ):
            return refusal("INVALID_SUBMISSION_BINDING")

        if (
            type(proof["policy_version"]) is not int
            or proof["policy_version"] <= 0
        ):
            return refusal("INVALID_SUBMISSION")

        if any(
            type(proof[field]) is not str
            or not proof[field]
            or proof[field] != proof[field].strip()
            for field in PROOF_FIELDS
            if field != "policy_version"
        ):
            return refusal("INVALID_SUBMISSION")

        if len(proof["proof"]) > 87384:
            return refusal("BODY_TOO_LARGE")

        try:
            submitted_proof = MidnightProofSubmission(**proof)

        except (TypeError, ValueError):
            return refusal("INVALID_SUBMISSION")

        with _http_submission_guard(idempotency_key, (identity.user_id, identity.device_id, request_id, idempotency_key)):
            result, original = execute_idempotent_corroboration(
                validate_session=validator,
                idempotency_key=idempotency_key,
                submission_id=submission_id,
                received_at=received_at,
                authenticated_user_id=identity.user_id,
                authenticated_device_id=identity.device_id,
                request_id=request_id,
                response=response,
                proof=submitted_proof,
                return_submission_identity=True,
            )

        if not isinstance(original, SubmissionIdentity):
            return refusal("INVALID_ACCEPTANCE_RESPONSE")

        if not validate_acceptance_result(
            result,
            submission_id=original.submission_id,
            received_at=original.received_at,
            authenticated_device_id=identity.device_id,
            authenticated_member_id=identity.member_id,
            authenticated_user_id=identity.user_id,
            request_id=request_id,
            response=response,
            proof=submitted_proof,
        ):
            return refusal("INVALID_ACCEPTANCE_RESPONSE")

        return JSONResponse(
            status_code=200,
            content=result,
            headers={"Cache-Control": "no-store"},
        )

    except IdempotencyConflict:
        return refusal("IDEMPOTENCY_CONFLICT")

    except (
        IdempotencyUnavailable,
        service.CorroborationDependencyError,
        sqlite3.Error,
    ):
        return refusal("DEPENDENCY_UNAVAILABLE")

    except service.CorroborationError as exc:
        return refusal(exc.code)

    except Exception:
        logger.error(
            "Unexpected authoritative corroboration HTTP failure"
        )

        return refusal("INTERNAL_ERROR")
