"""Isolated Person 4 HTTP acceptance adapter.

Not registered with production startup.
Preserves existing Person 2 submission contracts and
compatible Person 3 domain mappings.

Corroboration-specific mappings remain subject to
consolidated API validation.
"""

import logging

from datetime import datetime, timezone
from typing import Callable

from starlette.responses import JSONResponse, Response

from policy.models.proof import MidnightProofSubmission

from . import corroboration_service as service
from .corroboration_http_contract import validate_acceptance_result


logger = logging.getLogger(__name__)

PROOF_FIELDS = frozenset({
    "proof",
    "circle_id",
    "action",
    "request_id",
    "request_hash",
    "challenge_id",
    "challenge_commitment",
    "policy_version",
    "response",
})


REFUSAL_STATUS = {
    "INVALID_REQUEST": 400,
    "INVALID_SUBMISSION_BINDING": 400,
    "INVALID_SIGNATURE": 400,
    "INVALID_SIGNED_PAYLOAD": 400,
    "INVALID_SUBMITTED_TIME": 400,
    "INVALID_TIMESTAMP_ORDER": 400,
    "INVALID_CORROBORATION_TIMESTAMP": 400,
    "INVALID_CORROBORATION_RESPONSE": 400,
    "REQUEST_HASH_MISMATCH": 400,
    "REQUEST_CHALLENGE_TIME_MISMATCH": 400,
    "INVALID_CHALLENGE_WINDOW": 400,

    "UNAUTHENTICATED": 401,

    "ACCESS_DENIED": 403,
    "UNAUTHORISED_SENDER": 403,
    "NOT_A_MEMBER": 403,
    "MEMBER_NOT_ACTIVE": 403,
    "DEVICE_NOT_TRUSTED": 403,
    "MEMBERSHIP_CONTEXT_MISMATCH": 403,
    "DEVICE_NOT_TRUSTED_WHEN_SIGNED": 403,
    "MEMBERSHIP_NOT_ELIGIBLE_WHEN_SIGNED": 403,

    "REQUEST_NOT_FOUND": 404,
    "CHALLENGE_NOT_FOUND": 404,
    "DEVICE_NOT_FOUND": 404,

    "DUPLICATE_MEMBER": 409,
    "DECISION_ALREADY_ACCEPTED": 409,
    "CHALLENGE_ALREADY_USED": 409,
    "CHALLENGE_NOT_AVAILABLE": 409,
    "REQUEST_CANCELLED": 409,
    "INVALID_REQUEST_STATUS": 409,
    "CORROBORATION_LOCKED": 409,

    "REQUEST_EXPIRED": 410,
    "CHALLENGE_EXPIRED": 410,

    "BODY_TOO_LARGE": 413,
    "UNSUPPORTED_MEDIA_TYPE": 415,
    "INVALID_SUBMISSION": 422,

    # Corroboration-specific mappings requiring final
    # consolidated validation.
    "PROOF_INVALID": 422,
    "PROOF_WRONG_CONTEXT": 422,

    "INTERNAL_ERROR": 500,

    "DEPENDENCY_UNAVAILABLE": 503,
    "INTEGRATION_PENDING": 503,
    "VERIFIER_UNAVAILABLE": 503,
    "POLICY_NOT_FOUND": 503,
    "DEVICE_PUBLIC_KEY_UNAVAILABLE": 503,
    "SUBMISSION_CONTEXT_UNAVAILABLE": 503,
    "INVALID_ACCEPTANCE_RESPONSE": 503,
}


ERROR_ALIASES = {
    "CORROBORATION_BINDING_MISMATCH":
        "INVALID_SUBMISSION_BINDING",
}


def _refusal(code: str) -> Response:
    code = ERROR_ALIASES.get(code, code)

    if code not in REFUSAL_STATUS:
        code = "INTERNAL_ERROR"

    return JSONResponse(
        status_code=REFUSAL_STATUS[code],
        content={
            "detail": {
                "code": code,
                "message": code.replace("_", " ").capitalize(),
            }
        },
    )


def build_corroboration_http_adapter(
    *,
    revalidate_session: Callable,
) -> Callable:
    """Require a request-bound authoritative session validator.

    User/device identifiers alone are not session credentials.
    Transactional session revalidation remains a release gate.
    """

    if not callable(revalidate_session):
        raise service.CorroborationDependencyError(
            "Authoritative session revalidation unavailable"
        )

    def accept(
        *,
        submission_id: str,
        received_at: datetime,
        authenticated_user_id: str,
        authenticated_device_id: str,
        request_id: str,
        response: str,
        proof: dict,
    ) -> Response:

        # Authenticate before processing proof content.
        try:
            session_result = revalidate_session(
                authenticated_user_id=authenticated_user_id,
                authenticated_device_id=authenticated_device_id,
            )

        except Exception:
            return _refusal("DEPENDENCY_UNAVAILABLE")

        if session_result is False:
            return _refusal("UNAUTHENTICATED")

        if session_result is not True:
            return _refusal("DEPENDENCY_UNAVAILABLE")

        try:
            if not all(
                isinstance(value, str) and value.strip()
                for value in (
                    submission_id,
                    authenticated_user_id,
                    authenticated_device_id,
                    request_id,
                )
            ):
                return _refusal("INVALID_SUBMISSION_BINDING")

            if (
                not isinstance(received_at, datetime)
                or received_at.tzinfo is None
                or received_at.utcoffset() != timezone.utc.utcoffset(None)
                or received_at.microsecond != 0
            ):
                return _refusal("INVALID_SUBMITTED_TIME")

            if response not in (
                "SUPPORTS_REQUEST",
                "RAISES_CONCERN",
            ):
                return _refusal("INVALID_SUBMISSION")

            if type(proof) is not dict:
                return _refusal("INVALID_SUBMISSION")

            if set(proof) != PROOF_FIELDS:
                return _refusal("INVALID_SUBMISSION")

            if (
                proof["request_id"] != request_id
                or proof["response"] != response
                or proof["action"] != "CORROBORATE"
            ):
                return _refusal("INVALID_SUBMISSION_BINDING")

            if (
                type(proof["policy_version"]) is not int
                or proof["policy_version"] <= 0
            ):
                return _refusal("INVALID_SUBMISSION")

            if any(
                not isinstance(proof[key], str)
                or not proof[key].strip()
                for key in PROOF_FIELDS
                if key != "policy_version"
            ):
                return _refusal("INVALID_SUBMISSION")

            try:
                submitted_proof = MidnightProofSubmission(
                    **proof
                )

            except (TypeError, ValueError):
                return _refusal("INVALID_SUBMISSION")

            # Preserve the original submission identity and
            # timestamp. The executor owns acceptance validation.
            result = (
                service._execute_authoritative_corroboration_acceptance(
                    submission_id=submission_id,
                    received_at=received_at,
                    authenticated_user_id=authenticated_user_id,
                    authenticated_device_id=authenticated_device_id,
                    request_id=request_id,
                    response=response,
                    proof=submitted_proof,
                )
            )

            if not validate_acceptance_result(
                result,
                submission_id=submission_id,
                received_at=received_at,
                authenticated_device_id=authenticated_device_id,
                request_id=request_id,
                response=response,
                proof=submitted_proof,
            ):
                return _refusal("INVALID_ACCEPTANCE_RESPONSE")

            return JSONResponse(
                status_code=200,
                content=result,
            )

        except service.CorroborationDependencyError:
            return _refusal("DEPENDENCY_UNAVAILABLE")

        except service.CorroborationError as exc:
            return _refusal(exc.code)

        except Exception:
            # Never expose SQL, credentials, proof material
            # or internal exception messages.
            logger.error("Unexpected corroboration acceptance failure")
            return _refusal("INTERNAL_ERROR")

    return accept
