"""Read-only historical direct sender policy verification."""

import sqlite3

from app.membership_service import get_membership

from request_management.app.repositories.request_repository import (
    get_request,
)

from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)

from decisions.decision_store import (
    get_accepted_sender_decision,
)

from decisions.historical_trust_store import (
    get_decision_trust,
)

from decisions.policy_record_verification import (
    verify_policy_decision_record,
    verify_policy_acceptance_timestamps,
)

from decisions.policy_validation import (
    PolicyEligibilityError,
)

from policy.services import eligibility_service


def verify_historical_policy_acceptance(
    envelope,
    evidence,
    connection,
):
    """Verify original accepted policy evidence without re-evaluation."""

    if connection is None or not connection.in_transaction:
        raise RuntimeError("Active verification snapshot required")

    try:
        payload = evidence.signedPayload
        decision = payload.get("decision")

        if decision == "CORROBORATED":
            from app.corroboration_receipt_history import (
                verify_corroboration_receipt_history,
            )

            return verify_corroboration_receipt_history(
                envelope,
                evidence,
                connection=connection,
            )

        if decision not in ("CONFIRMED", "REJECTED"):
            return False

        request_id = envelope.receipt.requestId

        if payload.get("requestId") != request_id:
            return False

        request = get_request(
            request_id,
            connection=connection,
        )

        challenge = get_challenge_for_request(
            request_id,
            connection=connection,
        )

        if request is None or challenge is None:
            return False

        if request["requestId"] != request_id:
            return False

        if request["requesterId"] == request["expectedSenderId"]:
            return False

        for field in (
            "requestId",
            "requestHash",
            "requesterId",
            "expectedSenderId",
            "policyVersion",
        ):
            if payload.get(field) != request.get(field):
                return False

        for field in (
            "requestId",
            "requestHash",
            "requesterId",
            "expectedSenderId",
            "challengeId",
            "challengeCommitment",
            "expiresAt",
        ):
            if payload.get(field) != challenge.get(field):
                return False

        stored = get_accepted_sender_decision(
            request_id,
            connection=connection,
        )

        if stored is None:
            return False

        supplied = evidence.model_dump(mode="json")

        if supplied != stored:
            return False

        policy_id = stored["policyDecisionId"]

        record = eligibility_service.get_policy_decision(
            policy_id,
            connection=connection,
        )

        if record is None:
            return None

        # Legacy rows may lack submission or outcome metadata.
        # Missing historical metadata must not produce success.

        if record.submission_id is None or record.decision is None:
            return None

        if (
            not isinstance(record.submission_id, str)
            or not record.submission_id.strip()
        ):
            return False

        references = get_decision_trust(
            request_id=request_id,
            connection=connection,
        )

        if references is not None:
            signing = references["signingReference"]
            acceptance = references["acceptanceReference"]

            member_id = signing["memberId"]

            for reference in (signing, acceptance):
                if (
                    reference.get("memberId") != member_id
                    or reference.get("userId") != request["expectedSenderId"]
                    or reference.get("circleId") != request["circleId"]
                    or reference.get("deviceId") != payload["deviceId"]
                ):
                    return False
        else:
            member = get_membership(
                circle_id=request["circleId"],
                user_id=request["expectedSenderId"],
                connection=connection,
            )

            if member is None:
                return None

            member_id = member["memberId"]

        if record.reason_code != "ELIGIBLE_SENDER":
            return False

        if verify_policy_decision_record(
            policy_service=eligibility_service,
            policy_decision_id=policy_id,
            request_id=request_id,
            circle_id=request["circleId"],
            member_id=member_id,
            device_id=payload["deviceId"],
            policy_version=request["policyVersion"],
            submission_id=record.submission_id,
            decision=decision,
            request_hash=request["requestHash"],
            connection=connection,
        ) is not True:
            return False

        if verify_policy_acceptance_timestamps(
            policy_service=eligibility_service,
            policy_decision_id=policy_id,
            http_received_at=record.received_at,
            issued_at=challenge["issuedAt"],
            signed_at=payload["signedAt"],
            received_at=stored["receivedAt"],
            accepted_at=stored["acceptedAt"],
            expires_at=payload["expiresAt"],
            connection=connection,
        ) is not True:
            return False

        return True

    except PolicyEligibilityError:
        return False

    except sqlite3.Error:
        return None

    except (KeyError, TypeError, ValueError, AttributeError):
        return False
