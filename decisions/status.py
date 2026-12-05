from datetime import datetime, timezone

from shared.schemas import RequestStatus


ALLOWED_TRANSITIONS = {
    RequestStatus.CREATED: {
        RequestStatus.DELIVERED,
        RequestStatus.CANCELLED,
    },
    RequestStatus.DELIVERED: {
        RequestStatus.CONFIRMED,
        RequestStatus.REJECTED,
        RequestStatus.EXPIRED,
        RequestStatus.CANCELLED,
    },
    RequestStatus.CONFIRMED: set(),
    RequestStatus.REJECTED: set(),
    RequestStatus.EXPIRED: set(),
    RequestStatus.CANCELLED: set(),
}


def change_request_status(
    current_status: RequestStatus,
    new_status: RequestStatus,
) -> RequestStatus:
    """
    Validate a request status transition.

    DELIVERED means the challenge is successfully
    available in the expected sender's authorised inbox.

    The sender does not need to open the request.

    When request creation and challenge issuance
    are atomic, the request can transition to
    DELIVERED immediately upon successful creation.
    """

    current_status = RequestStatus(current_status)
    new_status = RequestStatus(new_status)

    if new_status not in ALLOWED_TRANSITIONS[current_status]:
        raise ValueError(
            f"Invalid status transition: "
            f"{current_status.value} -> {new_status.value}"
        )

    return new_status


def get_effective_status(
    request: dict,
    challenge: dict | None,
    current_time: datetime,
) -> RequestStatus:
    """
    Calculate effective request status using the
    associated challenge without modifying stored data.
    """

    status = RequestStatus(request["status"])

    # Terminal statuses cannot change.
    if status in {
        RequestStatus.CONFIRMED,
        RequestStatus.REJECTED,
        RequestStatus.EXPIRED,
        RequestStatus.CANCELLED,
    }:
        return status

    # Validate the server time.
    if current_time.tzinfo is None:
        raise ValueError(
            "Current time must be timezone-aware"
        )

    # A created request may not yet have a challenge.
    if challenge is None:
        if status == RequestStatus.CREATED:
            return status

        raise ValueError(
            "Missing associated challenge"
        )

    # Ensure the challenge belongs to the request.
    if challenge.get("requestId") != request["requestId"]:
        raise ValueError(
            "Challenge does not belong to request"
        )

    # Read expiry from the associated challenge.
    try:
        expires_at = datetime.strptime(
            challenge["expiresAt"],
            "%Y-%m-%dT%H:%M:%SZ",
        ).replace(tzinfo=timezone.utc)

    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "Invalid challenge expiry timestamp"
        ) from exc

    # Check challenge expiry.
    if current_time >= expires_at:
        return RequestStatus.EXPIRED

    return status