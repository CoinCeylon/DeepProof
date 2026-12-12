"""Authenticated read-only recovery of persisted corroboration."""

import json
import re
from contextlib import closing

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app import database
from app.account_authentication import AccountAuthenticatedIdentity
from app.corroboration_account_session import (
    build_account_session_validator,
)
from app.corroboration_acceptance_recovery import (
    recover_persisted_corroboration,
)
from app.corroboration_idempotency import IdempotencyConflict
from app.corroboration_service import CorroborationError


MAX_BODY_BYTES = 98304

KEY_PATTERN = re.compile(r"[A-Za-z0-9._~-]{16,128}")

REQUEST_PATTERN = re.compile(
    r"req_[0-9a-f]{8}-[0-9a-f]{4}-"
    r"[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)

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

RESPONSES = frozenset({
    "SUPPORTS_REQUEST",
    "RAISES_CONCERN",
})


def _error(status, code):
    headers = {"Cache-Control": "no-store"}

    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"

    return JSONResponse(
        status_code=status,
        content={"detail": {"code": code}},
        headers=headers,
    )


def _unique_object(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")

        result[key] = value

    return result


def _reject_constant(value):
    raise ValueError("Invalid JSON constant")


def _validate_body(body, request_id, principal):
    if type(body) is not dict:
        raise ValueError("Invalid submission")

    if set(body) != {"response", "proof"}:
        raise ValueError("Invalid submission fields")

    response = body["response"]
    proof = body["proof"]

    if type(response) is not str or response not in RESPONSES:
        raise ValueError("Invalid response")

    if type(proof) is not dict or set(proof) != PROOF_FIELDS:
        raise ValueError("Invalid proof fields")

    for field in PROOF_FIELDS - {"policy_version"}:
        value = proof[field]

        if (
            type(value) is not str
            or not value
            or value != value.strip()
        ):
            raise ValueError("Invalid proof field")

    if (
        type(proof["policy_version"]) is not int
        or proof["policy_version"] <= 0
        or proof["policy_version"] > 9007199254740991
    ):
        raise ValueError("Invalid policy version")

    if (
        proof["request_id"] != request_id
        or proof["circle_id"] != principal.circle_id
        or proof["action"] != "CORROBORATE"
        or proof["response"] != response
    ):
        raise ValueError("Invalid submission binding")

    if len(proof["proof"]) > 87384:
        raise ValueError("Invalid proof length")

    for field in ("request_hash", "challenge_commitment"):
        if not re.fullmatch(r"[0-9a-f]{64}", proof[field]):
            raise ValueError("Invalid commitment")

    return response, proof


def _recover(principal, request_id, key, response, proof):
    validator = build_account_session_validator(
        identity=principal,
        request_id=request_id,
    )

    with closing(database.get_connection()) as connection:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("BEGIN")

        try:
            result = recover_persisted_corroboration(
                connection=connection,
                validate_session=validator,
                authenticated_user_id=principal.user_id,
                authenticated_device_id=principal.device_id,
                request_id=request_id,
                idempotency_key=key,
                response=response,
                proof=proof,
            )

            if (
                not connection.in_transaction
                or connection.total_changes != 0
                or connection.execute(
                    "PRAGMA query_only"
                ).fetchone()[0] != 1
            ):
                raise RuntimeError("Recovery transaction violated")

            return result

        finally:
            connection.rollback()


def create_corroboration_recovery_router(*, authenticate):
    router = APIRouter(prefix="/api/corroboration")

    @router.post("/requests/{request_id}/recovery")
    async def recover(request_id: str, request: Request):
        try:
            principal = await run_in_threadpool(
                authenticate,
                request,
            )

        except HTTPException as exc:
            if exc.status_code == 401:
                return _error(401, "UNAUTHENTICATED")

            if exc.status_code == 403:
                return _error(403, "ACCESS_DENIED")

            return _error(503, "DEPENDENCY_UNAVAILABLE")

        except Exception:
            return _error(503, "DEPENDENCY_UNAVAILABLE")

        if (
            not isinstance(
                principal,
                AccountAuthenticatedIdentity,
            )
            or principal.simulated is not False
        ):
            return _error(401, "UNAUTHENTICATED")

        if not REQUEST_PATTERN.fullmatch(request_id):
            return _error(422, "INVALID_SUBMISSION")

        keys = request.headers.getlist("idempotency-key")

        if len(keys) != 1 or not KEY_PATTERN.fullmatch(keys[0]):
            return _error(422, "INVALID_IDEMPOTENCY_KEY")

        media_type = request.headers.get(
            "content-type", ""
        ).split(";", 1)[0].strip().lower()

        if media_type != "application/json":
            return _error(415, "UNSUPPORTED_MEDIA_TYPE")

        if request.headers.get("content-encoding", "identity") != "identity":
            return _error(415, "UNSUPPORTED_MEDIA_TYPE")

        lengths = request.headers.getlist("content-length")

        if lengths:
            if (
                len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,10}", lengths[0])
            ):
                return _error(400, "INVALID_SUBMISSION")

            if int(lengths[0]) > MAX_BODY_BYTES:
                return _error(413, "REQUEST_TOO_LARGE")

        raw = bytearray()

        try:
            async for chunk in request.stream():
                if len(raw) + len(chunk) > MAX_BODY_BYTES:
                    return _error(413, "REQUEST_TOO_LARGE")

                raw.extend(chunk)

            body = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_unique_object,
                parse_constant=_reject_constant,
            )

            response, proof = _validate_body(
                body,
                request_id,
                principal,
            )

        except (
            ValueError,
            TypeError,
            UnicodeError,
            RecursionError,
        ):
            return _error(422, "INVALID_SUBMISSION")

        except Exception:
            return _error(400, "INVALID_SUBMISSION")

        try:
            result = await run_in_threadpool(
                _recover,
                principal,
                request_id,
                keys[0],
                response,
                proof,
            )

            if result is None:
                return _error(409, "RECOVERY_UNRESOLVED")

            return JSONResponse(
                status_code=200,
                content=result,
                headers={"Cache-Control": "no-store"},
            )

        except IdempotencyConflict:
            return _error(409, "IDEMPOTENCY_CONFLICT")

        except CorroborationError as exc:
            code = getattr(exc, "code", str(exc))

            if code == "UNAUTHENTICATED":
                return _error(401, "UNAUTHENTICATED")

            if code in {
                "ACCESS_DENIED",
                "DEVICE_UNTRUSTED",
                "DEVICE_INELIGIBLE",
                "MEMBERSHIP_INELIGIBLE",
                "REQUEST_NOT_FOUND",
                "CORROBORATION_INELIGIBLE",
            }:
                return _error(403, "ACCESS_DENIED")

            return _error(503, "DEPENDENCY_UNAVAILABLE")

        except Exception:
            return _error(503, "DEPENDENCY_UNAVAILABLE")

    return router
