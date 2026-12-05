from datetime import datetime

from shared.schemas import SignedDecisionPayload

from decisions.clock_service import (
    format_timestamp,
)

from decisions.challenge import (
    verify_challenge_binding,
)


def build_signed_decision_payload(
    *,
    request: dict,
    challenge: dict,
    device_id: str,
    decision: str,
    signed_at: datetime,
) -> dict:

    payload = {
        "version": 1,
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": (
            request["expectedSenderId"]
        ),
        "deviceId": device_id,
        "decision": decision,
        "challengeId": challenge["challengeId"],
        "challengeCommitment": (
            challenge["challengeCommitment"]
        ),
        "policyVersion": request["policyVersion"],
        "expiresAt": challenge["expiresAt"],
        "signedAt": format_timestamp(signed_at),
    }

    SignedDecisionPayload.model_validate(payload)

    verify_challenge_binding(
        request,
        challenge,
        payload,
    )

    return payload
