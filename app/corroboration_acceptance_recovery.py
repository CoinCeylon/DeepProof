"""Internal read-only corroboration acceptance recovery.

This module does not expose an HTTP endpoint, create submission
identities, generate proofs, sign evidence or accept new responses.
"""

import sqlite3

from policy.models.proof import MidnightProofSubmission

from app.corroboration_idempotency import (
    lookup_submission_identity,
)

from app.corroboration_session_boundary import (
    require_transactional_session,
)

from app.corroboration_service import (
    _load_corroboration_policy_dependencies,
    _resolve_authoritative_accepted_corroboration_retry,
)


class AcceptanceRecoveryUnavailable(RuntimeError):
    """The authoritative recovery boundary is unavailable."""


def _require_readonly_transaction(connection):
    try:
        valid = (
            connection.in_transaction
            and connection.execute(
                "PRAGMA query_only"
            ).fetchone()[0] == 1
        )
    except sqlite3.Error as exc:
        raise AcceptanceRecoveryUnavailable(
            "Recovery transaction unavailable"
        ) from exc

    if not valid:
        raise AcceptanceRecoveryUnavailable(
            "Active read-only transaction required"
        )


def recover_persisted_corroboration(
    *,
    connection,
    validate_session,
    authenticated_user_id,
    authenticated_device_id,
    request_id,
    idempotency_key,
    response,
    proof,
):
    """Resolve an existing acceptance within a caller-owned snapshot.

    The caller must supply a validator bound to the actual authenticated
    session, not a validator derived from client-supplied identifiers.

    A None result means no authoritative acceptance was observed.
    It does not establish refusal or permission to submit again.

    Exceptions from authentication, identity binding and historical
    validation must propagate to the trusted caller.
    """

    _require_readonly_transaction(connection)

    if not callable(validate_session):
        raise AcceptanceRecoveryUnavailable(
            "Session validator unavailable"
        )

    session_arguments = {
        "connection": connection,
        "validate_session": validate_session,
        "authenticated_user_id": authenticated_user_id,
        "authenticated_device_id": authenticated_device_id,
    }

    require_transactional_session(**session_arguments)

    _require_readonly_transaction(connection)

    identity = lookup_submission_identity(
        connection=connection,
        authenticated_user_id=authenticated_user_id,
        authenticated_device_id=authenticated_device_id,
        request_id=request_id,
        idempotency_key=idempotency_key,
        response=response,
        proof=proof,
    )

    _require_readonly_transaction(connection)

    if identity is None:
        require_transactional_session(**session_arguments)
        _require_readonly_transaction(connection)
        return None

    dependencies = _load_corroboration_policy_dependencies()

    _require_readonly_transaction(connection)

    if not isinstance(proof, dict):
        raise AcceptanceRecoveryUnavailable(
            "Invalid recovery proof representation"
        )

    try:
        typed_proof = MidnightProofSubmission(**proof)
    except (TypeError, ValueError) as exc:
        raise AcceptanceRecoveryUnavailable(
            "Invalid recovery proof contract"
        ) from exc

    result = _resolve_authoritative_accepted_corroboration_retry(
        dependencies=dependencies,
        submission_id=identity.submission_id,
        received_at=identity.received_at,
        authenticated_user_id=authenticated_user_id,
        authenticated_device_id=authenticated_device_id,
        request_id=request_id,
        response=response,
        proof=typed_proof,
        connection=connection,
    )

    _require_readonly_transaction(connection)

    require_transactional_session(**session_arguments)

    _require_readonly_transaction(connection)

    return result
