"""Authoritative corroboration historical reference capture."""

from copy import deepcopy

from app import clock

from app.historical_trust_service import (
    capture_historical_trust_reference,
)

from app.historical_credential_service import (
    capture_historical_credential_reference,
)

from app.corroboration_historical_credential import (
    require_historical_credential,
)

from app.corroboration_historical_timestamps import (
    require_precise_observation,
    require_public_timestamp,
)

from app.corroboration_history_store import (
    save_corroboration_history,
)


def capture_acceptance_history(
    *,
    context,
    stored_proof,
    verified_evidence,
    historical_references,
    connection,
):
    if not connection.in_transaction:
        raise RuntimeError(
            "Active acceptance transaction required"
        )

    if connection.execute(
        "PRAGMA query_only"
    ).fetchone()[0]:
        raise RuntimeError(
            "Writable acceptance transaction required"
        )

    if (
        not isinstance(historical_references, dict)
        or set(historical_references) != {
            "signingReference"
        }
    ):
        raise ValueError(
            "Signing trust reference unavailable"
        )

    request = context["request_context"]
    challenge = context["challenge_context"]
    member_id = context["member"]["memberId"]

    user_id = context["authenticated_user_id"]
    device_id = context["authenticated_device_id"]

    binding = stored_proof.context_binding

    if (
        binding.context_version != 1
        or binding.member_id != member_id
        or binding.device_id != device_id
        or binding.circle_id != request["circleId"]
        or binding.request_id != request["requestId"]
        or not binding.credential_id
    ):
        raise ValueError(
            "Native credential binding mismatch"
        )

    payload = verified_evidence["signedPayload"]

    if (
        verified_evidence.get("verified") is not True
        or verified_evidence.get("corroboratorMemberId")
            != member_id
        or payload["corroboratorId"] != member_id
        or payload["deviceId"] != device_id
        or payload["requestId"] != request["requestId"]
        or payload["expiresAt"] != challenge["expiresAt"]
    ):
        raise ValueError(
            "Verified evidence identity mismatch"
        )

    signing_reference = historical_references[
        "signingReference"
    ]

    signing_observed = require_precise_observation(
        signing_reference
    )

    if (
        clock.format_timestamp(signing_observed)
        != payload["signedAt"]
    ):
        raise ValueError(
            "Signing observation mismatch"
        )

    credential_reference = (
        capture_historical_credential_reference(
            member_id=member_id,
            credential_id=binding.credential_id,
            connection=connection,
        )
    )

    acceptance_reference = (
        capture_historical_trust_reference(
            user_id=user_id,
            member_id=member_id,
            circle_id=request["circleId"],
            device_id=device_id,
            connection=connection,
        )
    )

    credential_observed = require_precise_observation(
        credential_reference
    )

    accepted_at = require_precise_observation(
        acceptance_reference
    )

    expires_at = require_public_timestamp(
        challenge["expiresAt"]
    )

    if not (
        stored_proof.verified_at
        <= signing_observed
        <= credential_observed
        <= accepted_at
        < expires_at
    ):
        raise ValueError(
            "Invalid historical acceptance ordering"
        )

    if not (
        require_public_timestamp(payload["signedAt"])
        <= require_public_timestamp(
            verified_evidence["receivedAt"]
        )
        <= accepted_at.replace(microsecond=0)
    ):
        raise ValueError(
            "Invalid evidence receipt ordering"
        )

    original_credential = require_historical_credential(
        binding=binding,
        verified_at=stored_proof.verified_at,
        accepted_at=accepted_at,
        connection=connection,
    )

    if original_credential is None:
        raise ValueError(
            "Original native credential unavailable"
        )

    if not connection.in_transaction:
        raise RuntimeError(
            "Acceptance transaction interrupted"
        )

    return {
        "signingReference": deepcopy(signing_reference),
        "credentialReference": deepcopy(
            credential_reference
        ),
        "acceptanceReference": deepcopy(
            acceptance_reference
        ),
        "acceptedAt": accepted_at,
    }


def persist_acceptance_history(
    *,
    policy_decision_id,
    history,
    connection,
):
    if not connection.in_transaction:
        raise RuntimeError(
            "Active acceptance transaction required"
        )

    save_corroboration_history(
        policy_decision_id=policy_decision_id,
        signing_reference=history["signingReference"],
        acceptance_reference=history["acceptanceReference"],
        credential_reference=history["credentialReference"],
        connection=connection,
    )

    if not connection.in_transaction:
        raise RuntimeError(
            "Historical persistence interrupted transaction"
        )
