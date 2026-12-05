"""
DeepProof - Request Lifecycle Service

Owner: Person 2
Reference: Integration Specification v5.4

Independent implementation with injected team
dependencies. All mutations use caller-owned
transactions.
"""

import sqlite3

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from request_management.app.repositories.request_repository import (
    get_request,
    update_request_status,
)

from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
    expire_challenge,
)

from request_management.app.services.lifecycle_clock import (
    lifecycle_now,
)


TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

NORMAL_UNLOCK_MINUTES = 5


class LifecycleConflictError(ValueError):
    """The requested lifecycle operation is refused."""


class LifecycleIntegrityError(ValueError):
    """Stored lifecycle information is inconsistent."""


class LifecycleDependencyError(RuntimeError):
    """An authoritative dependency is unavailable."""


class LifecycleNotFoundError(LookupError):
    """The requested record does not exist."""


class LifecycleForbiddenError(PermissionError):
    """The authenticated user cannot perform this action."""


AcceptedDecisionLookup = Callable[..., bool]

_accepted_decision_lookup: AcceptedDecisionLookup | None = None


# --------------------------------------------------
# 1. Dependency configuration
# --------------------------------------------------

def configure_accepted_decision_lookup(
    lookup: AcceptedDecisionLookup,
) -> None:

    if not callable(lookup):
        raise TypeError(
            "Accepted decision lookup must be callable."
        )

    global _accepted_decision_lookup

    _accepted_decision_lookup = lookup


def has_accepted_direct_decision(
    request_id: str,
    *,
    connection: sqlite3.Connection,
) -> bool:

    require_transaction(connection)

    if _accepted_decision_lookup is None:

        raise LifecycleDependencyError(
            "Accepted decision lookup is not configured."
        )

    result = _accepted_decision_lookup(
        request_id,
        connection=connection,
    )

    if type(result) is not bool:

        raise LifecycleDependencyError(
            "Accepted decision lookup must return bool."
        )

    return result


# --------------------------------------------------
# 2. Transaction validation
# --------------------------------------------------

def require_transaction(
    connection: sqlite3.Connection,
) -> None:

    if not connection.in_transaction:

        raise RuntimeError(
            "An active caller-managed transaction "
            "is required."
        )


# --------------------------------------------------
# 3. Load authoritative lifecycle records
# --------------------------------------------------

def load_lifecycle_context(
    request_id: str,
    *,
    connection: sqlite3.Connection,
) -> tuple[dict[str, Any], dict[str, Any]]:

    request = get_request(
        request_id,
        connection=connection,
    )

    if request is None:

        raise LifecycleNotFoundError(
            "Request does not exist."
        )

    challenge = get_challenge_for_request(
        request_id,
        connection=connection,
    )

    if challenge is None:

        raise LifecycleIntegrityError(
            "Associated challenge is missing."
        )

    binding_fields = (
        ("requestId", "requestId"),
        ("requestHash", "requestHash"),
        ("requesterId", "requesterId"),
        ("expectedSenderId", "expectedSenderId"),
        ("createdAt", "issuedAt"),
    )

    for request_field, challenge_field in binding_fields:
        if (
            request_field not in request
            or challenge_field not in challenge
            or request[request_field] != challenge[challenge_field]
        ):
            raise LifecycleIntegrityError(
                "Request and challenge binding mismatch."
            )

    return request, challenge


# --------------------------------------------------
# 4. Normal corroboration unlock
# --------------------------------------------------

def calculate_normal_unlock_at(
    created_at: str,
) -> str:

    created = datetime.strptime(
        created_at,
        TIMESTAMP_FORMAT,
    )

    unlock = created + timedelta(
        minutes=NORMAL_UNLOCK_MINUTES
    )

    return unlock.strftime(
        TIMESTAMP_FORMAT
    )


# --------------------------------------------------
# 5. Effective corroboration unlock
# --------------------------------------------------

def calculate_effective_unlock_at(
    request: dict[str, Any],
    challenge: dict[str, Any],
) -> str:

    normal_unlock = calculate_normal_unlock_at(
        request["createdAt"]
    )

    early_unlock = request[
        "earlyCorroborationRequestedAt"
    ]

    if normal_unlock >= challenge["expiresAt"]:

        raise LifecycleIntegrityError(
            "Normal unlock must precede expiry."
        )

    if early_unlock is None:

        return normal_unlock

    if not (
        request["createdAt"]
        <= early_unlock
        < normal_unlock
    ):

        raise LifecycleIntegrityError(
            "Invalid persisted early unlock timestamp."
        )

    if early_unlock >= challenge["expiresAt"]:

        raise LifecycleIntegrityError(
            "Early unlock must precede expiry."
        )

    return min(
        normal_unlock,
        early_unlock,
    )


# --------------------------------------------------
# 6. Validate lifecycle consistency
# --------------------------------------------------


def validate_lifecycle_consistency(
    request: dict[str, Any],
    challenge: dict[str, Any],
    accepted_direct_decision: bool,
) -> None:

    if type(accepted_direct_decision) is not bool:

        raise LifecycleDependencyError(
            "Accepted decision state must be boolean."
        )

    valid_pairs = {
        ("created", "issued"),
        ("delivered", "issued"),
        ("confirmed", "used"),
        ("rejected", "used"),
        ("expired", "expired"),
        ("cancelled", "cancelled"),
    }

    pair = (
        request["status"],
        challenge["state"],
    )

    if pair not in valid_pairs:

        raise LifecycleIntegrityError(
            "Request and challenge states "
            "are inconsistent."
        )

    expected_accepted = request["status"] in (
        "confirmed",
        "rejected",
    )

    if accepted_direct_decision != expected_accepted:

        raise LifecycleIntegrityError(
            "Accepted decision and lifecycle "
            "states are inconsistent."
        )



# --------------------------------------------------
# 7. General corroboration availability
# --------------------------------------------------

def calculate_corroboration_availability(
    *,
    request: dict[str, Any],
    challenge: dict[str, Any],
    current_time: str,
    accepted_direct_decision: bool,
) -> bool:

    effective_unlock = (
        calculate_effective_unlock_at(
            request,
            challenge,
        )
    )

    return (
        request["status"] == "delivered"
        and challenge["state"] == "issued"
        and not accepted_direct_decision
        and effective_unlock <= current_time
        and current_time < challenge["expiresAt"]
    )


# --------------------------------------------------
# 8. Process request expiry
# --------------------------------------------------

def process_request_expiry(
    *,
    request_id: str,
    connection: sqlite3.Connection,
) -> bool:
    """
    Expire the request and its challenge together.

    Returns True only when expiry is performed.
    The caller must roll back on any exception.

    Does not calculate or persist a final outcome.
    """

    require_transaction(connection)

    request, challenge = load_lifecycle_context(
        request_id,
        connection=connection,
    )

    accepted = has_accepted_direct_decision(
        request_id,
        connection=connection,
    )

    validate_lifecycle_consistency(
        request,
        challenge,
        accepted,
    )

    if request["status"] != "delivered":

        return False

    if accepted:

        return False

    current_time = lifecycle_now()

    if current_time < challenge["expiresAt"]:

        return False

    expired = expire_challenge(
        challenge_id=challenge["challengeId"],
        connection=connection,
    )

    if not expired:

        raise LifecycleConflictError(
            "Challenge expiry was refused."
        )

    updated = update_request_status(
        request_id=request_id,
        status="expired",
        connection=connection,
    )

    if not updated:

        raise LifecycleConflictError(
            "Request expiry was refused. "
            "The transaction must be rolled back."
        )

    return True


# --------------------------------------------------
# 9. Waiting-screen timing information
# --------------------------------------------------

def get_waiting_timing_status(
    *,
    request_id: str,
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    """
    Return Person 2's authoritative timing fields.

    Outcome and corroboration evidence fields are
    supplied by their respective team dependencies.
    """

    require_transaction(connection)

    request, challenge = load_lifecycle_context(
        request_id,
        connection=connection,
    )

    accepted = has_accepted_direct_decision(
        request_id,
        connection=connection,
    )

    validate_lifecycle_consistency(
        request,
        challenge,
        accepted,
    )

    current_time = lifecycle_now()

    available_at = calculate_effective_unlock_at(
        request,
        challenge,
    )

    available = (
        calculate_corroboration_availability(
            request=request,
            challenge=challenge,
            current_time=current_time,
            accepted_direct_decision=accepted,
        )
    )

    return {
        "requestId": request["requestId"],
        "requestStatus": request["status"],
        "challengeState": challenge["state"],
        "serverTime": current_time,
        "expiresAt": challenge["expiresAt"],
        "corroborationAvailableAt": available_at,
        "corroborationAvailable": available,
        "earlyCorroborationRequestedAt": request[
            "earlyCorroborationRequestedAt"
        ],
        "policyVersion": request["policyVersion"],
    }


# --------------------------------------------------
# 10. Request early corroboration
# --------------------------------------------------

def request_early_corroboration(
    *,
    request_id: str,
    authenticated_requester_id: str,
    early_corroboration_allowed: bool,
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    """
    Persist the first valid early unlock timestamp.

    The authenticated identity and policy permission
    must come from authoritative backend dependencies,
    never from the client request body.
    """

    require_transaction(connection)

    if (
        not isinstance(
            authenticated_requester_id,
            str,
        )
        or not authenticated_requester_id.strip()
    ):

        raise LifecycleForbiddenError(
            "Authenticated requester is required."
        )

    request, challenge = load_lifecycle_context(
        request_id,
        connection=connection,
    )

    if (
        request["requesterId"]
        != authenticated_requester_id
    ):

        raise LifecycleForbiddenError(
            "Only the original requester may "
            "request early corroboration."
        )

    if type(early_corroboration_allowed) is not bool:

        raise LifecycleDependencyError(
            "Authoritative policy permission "
            "must be a boolean."
        )

    if not early_corroboration_allowed:

        raise LifecycleForbiddenError(
            "Original policy does not permit "
            "early corroboration."
        )

    accepted = has_accepted_direct_decision(
        request_id,
        connection=connection,
    )

    validate_lifecycle_consistency(
        request,
        challenge,
        accepted,
    )

    current_time = lifecycle_now()

    if (
        request["status"] != "delivered"
        or challenge["state"] != "issued"
        or accepted
    ):

        raise LifecycleConflictError(
            "Request is no longer active."
        )

    if current_time < challenge["issuedAt"]:

        raise LifecycleConflictError(
            "Current time precedes request issuance."
        )

    if current_time >= challenge["expiresAt"]:

        raise LifecycleConflictError(
            "Request deadline has been reached."
        )

    normal_unlock = calculate_normal_unlock_at(
        request["createdAt"]
    )

    effective_unlock = calculate_effective_unlock_at(
        request,
        challenge,
    )

    existing = request[
        "earlyCorroborationRequestedAt"
    ]

    if existing is not None:

        if current_time < existing:

            raise LifecycleConflictError(
                "Current time precedes the stored "
                "early corroboration timestamp."
            )

    else:

        if current_time >= normal_unlock:

            raise LifecycleConflictError(
                "Normal corroboration is already "
                "available."
            )

        cursor = connection.execute(
            """
            UPDATE requests
            SET earlyCorroborationRequestedAt = ?
            WHERE requestId = ?
              AND status = 'delivered'
              AND earlyCorroborationRequestedAt IS NULL
            """,
            (
                current_time,
                request_id,
            ),
        )

        if cursor.rowcount != 1:

            raise LifecycleConflictError(
                "Early corroboration update refused."
            )

        existing = current_time

        effective_unlock = min(
            normal_unlock,
            existing,
        )

    return {
        "requestId": request_id,
        "earlyCorroborationRequestedAt": existing,
        "corroborationAvailable": True,
        "corroborationAvailableAt": effective_unlock,
        "expiresAt": challenge["expiresAt"],
    }
