"""Read-only authoritative outcome provider for Person 2."""

from app import clock

from request_management.app.services.request_api_dependencies import (
    AuthoritativeOutcome,
    RequestFinalisationRequired,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencyError,
)

from decisions.request_repository_adapter import (
    AuthoritativeRequestService,
)

from decisions.decision_store import (
    has_accepted_sender_decision,
)

from decisions.finalisation_store import (
    get_finalisation_record,
)


def get_authoritative_outcome(
    request_id,
    connection,
) -> AuthoritativeOutcome:

    if connection is None or not connection.in_transaction:
        raise CreationDependencyError(
            "An active read transaction is required."
        )

    service = AuthoritativeRequestService()

    request = service.get_request(
        request_id,
        connection=connection,
    )

    if request is None:
        raise CreationDependencyError(
            "Authoritative request unavailable."
        )

    record = get_finalisation_record(
        request_id,
        connection=connection,
    )

    if record is not None:

        if (
            record["requestId"] != request_id
            or record["requestHash"] != request["requestHash"]
            or record["policyVersion"] != request["policyVersion"]
            or record["isFinal"] is not True
        ):
            raise CreationDependencyError(
                "Finalisation binding mismatch."
            )

        expected_status = {
            "DIRECTLY_AUTHORISED": "confirmed",
            "REJECTED": "rejected",
            "CORROBORATED_NOT_AUTHORISED": "expired",
            "UNVERIFIED": "expired",
        }.get(record["outcome"])

        if (
            expected_status is None
            or request["status"] != expected_status
        ):
            raise CreationDependencyError(
                "Finalisation lifecycle mismatch."
            )

        return AuthoritativeOutcome(
            request_id=request_id,
            request_hash=record["requestHash"],
            policy_version=record["policyVersion"],
            outcome=record["outcome"],
            reason_code=record["reasonCode"],
            is_final=True,
        )

    if has_accepted_sender_decision(
        request_id,
        connection=connection,
    ):
        raise CreationDependencyError(
            "Accepted decision has no finalisation."
        )

    if request["status"] not in ("created", "delivered"):
        raise CreationDependencyError(
            "Authoritative finalisation unavailable."
        )

    challenge = service.get_challenge_for_request(
        request_id,
        connection=connection,
    )

    if (
        challenge is None
        or challenge["state"] != "issued"
        or challenge["requestId"] != request_id
        or challenge["requestHash"] != request["requestHash"]
    ):
        raise CreationDependencyError(
            "Authoritative challenge unavailable."
        )

    if clock.format_timestamp(clock.now()) >= challenge["expiresAt"]:
        raise RequestFinalisationRequired(
            "Request requires finalisation."
        )

    return AuthoritativeOutcome(
        request_id=request_id,
        request_hash=request["requestHash"],
        policy_version=request["policyVersion"],
        outcome="UNVERIFIED",
        reason_code="AWAITING_RESPONSES",
        is_final=False,
    )
