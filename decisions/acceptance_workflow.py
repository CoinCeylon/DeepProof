from datetime import datetime, timezone

from app import clock as historical_clock

from decisions.historical_trust_store import (
    save_decision_trust,
)

from decisions.decision_store import (
    write_connection,
    save_decision,
    has_accepted_sender_decision,
)

from decisions.finalisation_store import (
    get_finalisation_record,
    save_finalisation,
)

from decisions.integrity import (
    build_canonical_request_payload,
    verify_request_integrity,
)

from decisions.membership_service import (
    resolve_member_id,
)

from decisions.clock_service import (
    get_authoritative_time,
    format_timestamp,
)

from decisions.decision_payload import (
    build_signed_decision_payload,
)

from decisions.decision_signing import (
    sign_sender_decision,
)

from decisions.decision_pipeline import (
    validate_signed_decision,
)

from decisions.policy_validation import (
    verify_sender_eligibility,
)

from decisions.policy_record_verification import (
    verify_policy_decision_record,
    verify_policy_acceptance_timestamps,
)

from decisions.decision_pipeline import (
    parse_utc_timestamp,
)

from decisions.challenge import (
    verify_request_challenge_timing,
)

def accept_sender_decision(
    *,
    request_service,
    membership_service,
    identity_service,
    policy_service,
    clock_service,
    authenticated_user_id: str,
    challenge_id: str,
    device_id: str,
    decision: str,
    submitted_at: datetime,
    submission_id: str,
    connection=None,
    authenticated_identity=None,
) -> dict:

    if decision not in (
        "CONFIRMED",
        "REJECTED",
    ):
        raise ValueError("INVALID_REQUEST")

    if (
        not isinstance(submitted_at, datetime)
        or submitted_at.utcoffset() is None
    ):
        raise ValueError("INVALID_SUBMITTED_TIME")

    from request_management.app.services.submission_service import SubmissionContext
    SubmissionContext(submission_id=submission_id, received_at=submitted_at)

    with write_connection(
        connection=connection
    ) as conn:

        challenge = request_service.get_challenge(
            challenge_id,
            connection=conn,
        )

        if challenge is None:
            raise ValueError("CHALLENGE_NOT_FOUND")

        if challenge.get("challengeId") != challenge_id:
            raise ValueError(
                "CHALLENGE_CONTEXT_MISMATCH"
            )
        request_id = challenge["requestId"]

        request = request_service.get_request(
            request_id,
            connection=conn,
        )

        if request is None:
            raise ValueError("REQUEST_NOT_FOUND")

        if request.get("requestId") != request_id:
            raise ValueError(
                "REQUEST_CONTEXT_MISMATCH"
            )

        from app.account_authentication import (
            AccountAuthenticatedIdentity,
            revalidate_authenticated_identity,
        )

        def revalidate_account_session():
            if isinstance(authenticated_identity, AccountAuthenticatedIdentity):
                if (authenticated_identity.user_id != authenticated_user_id
                        or authenticated_identity.device_id != device_id):
                    raise ValueError("UNAUTHENTICATED")
                revalidate_authenticated_identity(
                    identity=authenticated_identity,
                    circle_id=request["circleId"],
                    connection=conn,
                )

        revalidate_account_session()

        issued_at = parse_utc_timestamp(
            challenge["issuedAt"]
        )

        expires_at = parse_utc_timestamp(
            challenge["expiresAt"]
        )

        current_time = get_authoritative_time(
            clock_service
        )

        if not (
            issued_at <= submitted_at
            <= current_time < expires_at
        ):
            raise ValueError(
                "CHALLENGE_EXPIRED"
            )

        if (
            authenticated_user_id
            != request["expectedSenderId"]
        ):
            raise ValueError(
                "UNAUTHORISED_SENDER"
            )

        if get_finalisation_record(
            request_id,
            connection=conn,
        ) is not None:
            raise ValueError(
                "DECISION_ALREADY_ACCEPTED"
            )

        if has_accepted_sender_decision(
            request_id,
            connection=conn,
        ):
            raise ValueError(
                "DECISION_ALREADY_ACCEPTED"
            )

        if request.get("status") != "delivered":
            raise ValueError(
                "INVALID_REQUEST_STATUS"
            )

        if challenge.get("state") != "issued":
            raise ValueError(
                "CHALLENGE_NOT_AVAILABLE"
            )

        # Extract the original immutable canonical fields
        # from the authoritative request record.

        details = build_canonical_request_payload(
            request
        )

        verify_request_challenge_timing(
            request,
            challenge,
        )

        if not verify_request_integrity(
            details,
            request["requestHash"],
        ):
            raise ValueError(
                "REQUEST_HASH_MISMATCH"
            )

        for field in (
            "requestId",
            "circleId",
            "requesterId",
            "expectedSenderId",
            "policyVersion",
        ):

            if request.get(field) != details.get(field):
                raise ValueError(
                    "REQUEST_CONTEXT_MISMATCH"
                )

        # Retrieve the authoritative registered device.
        device = membership_service.get_device(
            device_id,
            connection=conn,
        )

        if device is None:
            raise ValueError("DEVICE_NOT_FOUND")

        # Ensure the returned device matches the requested device.
        if device.get("deviceId") != device_id:
            raise ValueError("ACCESS_DENIED")

        # Verify authenticated device ownership before signing.
        if device.get("ownerId") != authenticated_user_id:
            raise ValueError("UNAUTHORISED_SENDER")

        # Reject devices that are not currently active.
        if device.get("status") != "ACTIVE":
            raise ValueError("DEVICE_NOT_TRUSTED")

        # Verify current trust using the authoritative identity service.
        if identity_service.is_circle_device_trusted_now(
            device_id=device_id,
            circle_id=request["circleId"],
            connection=conn,
        ) is not True:
            raise ValueError("DEVICE_NOT_TRUSTED")

        member_id = resolve_member_id(
            membership_service=membership_service,
            circle_id=request["circleId"],
            user_id=authenticated_user_id,
            connection=conn,
            require_active=True,
        )

        eligibility_result = (
            verify_sender_eligibility(
                policy_service=policy_service,
                circle_id=request["circleId"],
                member_id=member_id,
                requester_id=request["requesterId"],
                expected_sender_id=(
                    request["expectedSenderId"]
                ),
                authenticated_user_id=(
                    authenticated_user_id
                ),
                request_id=request_id,
                device_id=device_id,
                policy_version=request["policyVersion"],
                decision=decision,
                submission_id=submission_id,
                received_at=submitted_at,
                connection=conn,
            )
        )

        def capture_trust():
            reference = identity_service.capture_historical_trust_reference(
                user_id=authenticated_user_id,
                member_id=member_id,
                circle_id=request["circleId"],
                device_id=device_id,
                connection=conn,
            )

            if not isinstance(reference, dict):
                raise ValueError("DEPENDENCY_UNAVAILABLE")

            return reference

        revalidate_account_session()

        signing_reference = capture_trust()

        signed_at = historical_clock.parse_internal_timestamp(
            signing_reference["observedAt"]
        )

        payload = build_signed_decision_payload(
            request=request,
            challenge=challenge,
            device_id=device_id,
            decision=decision,
            signed_at=signed_at,
        )

        signature = sign_sender_decision(
            identity_service=identity_service,
            authenticated_user_id=authenticated_user_id,
            device_id=device_id,
            circle_id=request["circleId"],
            signed_payload=payload,
            connection=conn,
        )
        signed_evidence_received_at = (
            get_authoritative_time(clock_service)
        )
        public_key = (
            identity_service.get_device_public_key(
                device_id,
                connection=conn,
            )
        )

        validate_signed_decision(
            request=request,
            challenge=challenge,
            device=device,
            request_details=details,
            signed_payload=payload,
            signature_b64=signature,
            public_key=public_key,
            current_user_id=authenticated_user_id,
            current_time=get_authoritative_time(
                clock_service
            ),
            identity_service=identity_service,
            connection=conn,
        )

        # Revalidate authoritative device trust before acceptance.
        if identity_service.is_circle_device_trusted_now(
            device_id=device_id,
            circle_id=request["circleId"],
            connection=conn,
        ) is not True:
            raise ValueError("DEVICE_NOT_TRUSTED")

        revalidate_account_session()

        acceptance_reference = capture_trust()

        accepted_at = historical_clock.parse_internal_timestamp(
            acceptance_reference["observedAt"]
        )

        signing_observed_at = historical_clock.parse_internal_timestamp(
            signing_reference["observedAt"]
        )

        acceptance_observed_at = historical_clock.parse_internal_timestamp(
            acceptance_reference["observedAt"]
        )

        if not (
            submitted_at
            <= signing_observed_at
            <= signed_at
            <= signed_evidence_received_at
            <= acceptance_observed_at
            <= accepted_at
            <= get_authoritative_time(clock_service)
        ):
            raise ValueError("INVALID_TIMESTAMP_ORDER")

        expiry = datetime.strptime(
            challenge["expiresAt"],
            "%Y-%m-%dT%H:%M:%SZ",
        ).replace(tzinfo=timezone.utc)

        if accepted_at >= expiry:
            raise ValueError("CHALLENGE_EXPIRED")

        # Phase 1 server-side signing occurs after
        # the authenticated decision submission arrives.
        # Persist evidence receipt using the time the
        # signed evidence became available.
        evidence_received_at = signed_evidence_received_at

        if not (
            issued_at
            <= submitted_at
            <= signed_at
            <= evidence_received_at
            <= accepted_at
            < expires_at
        ):
            raise ValueError(
                "INVALID_TIMESTAMP_ORDER"
            )
        record = policy_service.record_accepted_policy_decision(
            connection=conn,
            result=eligibility_result,
            received_at=submitted_at,
            accepted_at=accepted_at,
        )
        policy_decision_id = record.policy_decision_id
        verify_policy_decision_record(
            policy_service=policy_service,
            policy_decision_id=policy_decision_id,
            request_id=request_id,
            circle_id=request["circleId"],
            member_id=member_id,
            device_id=device_id,
            policy_version=request["policyVersion"],
            connection=conn,
            submission_id=submission_id,
            decision=decision,
            request_hash=request["requestHash"],
        )
        verify_policy_acceptance_timestamps(
            policy_service=policy_service,
            policy_decision_id=policy_decision_id,
            http_received_at=submitted_at,
            issued_at=challenge["issuedAt"],
            signed_at=payload["signedAt"],
            received_at=format_timestamp(
                evidence_received_at
            ),
            accepted_at=format_timestamp(
                accepted_at
            ),
            expires_at=challenge["expiresAt"],
            connection=conn,
        )

        save_decision(
            request_id=request_id,
            challenge_id=challenge_id,
            decision=decision,
            device_id=device_id,
            signed_at=payload["signedAt"],
            signature=signature,
            signed_payload=payload,
            received_at=format_timestamp(
                evidence_received_at
            ),
            accepted_at=format_timestamp(
                accepted_at
            ),
            policy_decision_id=policy_decision_id,
            connection=conn,
            request_service=request_service,
        )

        save_decision_trust(
            request_id=request_id,
            user_id=authenticated_user_id,
            member_id=member_id,
            circle_id=request["circleId"],
            device_id=device_id,
            signing_reference=signing_reference,
            acceptance_reference=acceptance_reference,
            connection=conn,
        )

        confirmed = decision == "CONFIRMED"

        status = (
            "confirmed" if confirmed
            else "rejected"
        )

        status_updated = (
            request_service.update_request_status(
                request_id=request_id,
                status=status,
                connection=conn,
            )
        )

        if status_updated is not True:
            raise ValueError(
                "INVALID_REQUEST_STATUS"
            )

        save_finalisation(
            request_id=request_id,
            request_hash=request["requestHash"],
            outcome=(
                "DIRECTLY_AUTHORISED"
                if confirmed
                else "REJECTED"
            ),
            reason_code=(
                "SENDER_CONFIRMED"
                if confirmed
                else "SENDER_REJECTED"
            ),
            policy_version=request["policyVersion"],
            finalised_at=format_timestamp(
                accepted_at
            ),
            connection=conn,
        )

        return {
            "success": True,
            "requestId": request_id,
            "decision": decision,
            "status": status,
            "signedAt": payload["signedAt"],
            "signature": signature,
            "deviceId": device_id,
        }
