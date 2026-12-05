from datetime import datetime

from shared.schemas import DecisionError


class DecisionValidationException(Exception):
    def __init__(self, code: DecisionError):
        self.code = code
        super().__init__(code.value)


def validate_decision(
    *,
    request: dict,
    challenge: dict,
    current_user_id: str,
    device: dict,
    current_time: datetime,
) -> None:
    """
    Validate whether a sender may submit a decision.

    This function does not sign or save anything.
    It raises an exception when validation fails.
    """

    # 1. Check the expected sender
    if current_user_id != request["expectedSenderId"]:
        raise DecisionValidationException(
            DecisionError.UNAUTHORISED_SENDER
        )

    # 2. Check device ownership
    if device["ownerId"] != current_user_id:
        raise DecisionValidationException(
            DecisionError.UNAUTHORISED_SENDER
        )

    # 3. Check current device status
    if device["status"] != "ACTIVE":
        raise DecisionValidationException(
            DecisionError.DEVICE_NOT_TRUSTED
        )

    # 4. Check challenge state
    if challenge["state"] == "used":
        raise DecisionValidationException(
            DecisionError.CHALLENGE_ALREADY_USED
        )

    if challenge["state"] == "expired":
        raise DecisionValidationException(
            DecisionError.CHALLENGE_EXPIRED
        )

    if challenge["state"] != "issued":
        raise DecisionValidationException(
            DecisionError.INVALID_REQUEST
        )

    # 5. Check challenge expiry
    expires_at = datetime.fromisoformat(
        challenge["expiresAt"].replace("Z", "+00:00")
    )

    if current_time >= expires_at:
        raise DecisionValidationException(
            DecisionError.CHALLENGE_EXPIRED
        )

    # 6. Check whether a decision already exists
    if request.get("acceptedDecision") is not None:
        raise DecisionValidationException(
            DecisionError.DECISION_ALREADY_ACCEPTED
        )