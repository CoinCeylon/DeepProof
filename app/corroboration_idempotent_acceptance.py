
"""Internal durable submission reconciliation.

Independent candidate; not a public HTTP endpoint.
"""

from dataclasses import asdict

from . import database
from . import corroboration_service as service

from .corroboration_idempotency import (
    SubmissionIdentity,
    resolve_submission_identity,
)

from .corroboration_session_boundary import (
    require_transactional_session,
)


def execute_idempotent_corroboration(
    *,
    validate_session,
    idempotency_key,
    submission_id,
    received_at,
    authenticated_user_id,
    authenticated_device_id,
    request_id,
    response,
    proof,
    return_submission_identity=False,
):
    """Reserve the original context before authoritative acceptance.

    The candidate submission ID and timestamp must originate
    from the trusted HTTP submission-context provider.

    The validator must identify the actual authenticated
    session, not merely its user and device.
    """

    if not callable(validate_session):
        raise service.CorroborationDependencyError(
            "Authoritative session validator unavailable"
        )

    # The existing authoritative composition performs
    # its own dependency and proof checks again.
    #
    # No proof verification or signing occurs during
    # the identity reservation transaction.

    proof_payload = asdict(proof)

    candidate = SubmissionIdentity(
        submission_id=submission_id,
        received_at=received_at,
    )

    with database.transaction() as connection:
        require_transactional_session(
            connection=connection,
            validate_session=validate_session,
            authenticated_user_id=authenticated_user_id,
            authenticated_device_id=authenticated_device_id,
        )

        if idempotency_key is None:
            # Each independent HTTP submission retains its
            # backend-generated identity and receipt timestamp.
            identity = candidate
        else:
            identity = resolve_submission_identity(
                connection=connection,
                authenticated_user_id=authenticated_user_id,
                authenticated_device_id=authenticated_device_id,
                request_id=request_id,
                idempotency_key=idempotency_key,
                response=response,
                proof=proof_payload,
                candidate_identity=candidate,
            )

    # Reservation is committed before the executor
    # begins independent proof preparation.

    result = (
        service._execute_session_bound_authoritative_corroboration_acceptance(
            validate_session=validate_session,
            submission_id=identity.submission_id,
            received_at=identity.received_at,
            authenticated_user_id=authenticated_user_id,
            authenticated_device_id=authenticated_device_id,
            request_id=request_id,
            response=response,
            proof=proof,
        )
    )

    if return_submission_identity:
        return result, identity

    return result
