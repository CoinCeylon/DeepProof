
"""
DeepProof - Atomic Cancellation Persistence

Owner: Person 2

Coordinates request cancellation metadata and
request/challenge lifecycle transitions.

Transaction ownership belongs to the calling service.
"""

import sqlite3

from request_management.app.models.request import RequestCancellation

from request_management.app.repositories.request_repository import (
    get_request,
    get_request_cancellation,
    insert_request_cancellation,
    _cancel_request,
)

from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
    _cancel_challenge,
)

# --------------------------------------------------
# 1. Persistence exceptions
# --------------------------------------------------

class CancellationPersistenceError(RuntimeError):
    """Raised when cancellation persistence fails."""


# --------------------------------------------------
# 2. Atomic cancellation persistence
# --------------------------------------------------

def persist_request_cancellation(
    cancellation: RequestCancellation,
    *,
    connection: sqlite3.Connection,
) -> RequestCancellation:
    """
    The calling lifecycle service must already have
    validated authentication, policy eligibility,
    accepted direct decisions and finalisation.

    The cancellation timestamp must be captured by
    the authoritative lifecycle service within the
    same caller-managed transaction.

    This repository validates the supplied timestamp
    against the challenge lifetime without reading
    the lifecycle clock again.
    """

    if not connection.in_transaction:

        raise RuntimeError(
            "An active caller transaction is required."
        )

    if not isinstance(
        cancellation,
        RequestCancellation,
    ):

        raise TypeError(
            "A RequestCancellation model is required."
        )

    validated = RequestCancellation.model_validate(
        cancellation.model_dump(mode="python")
    )

    request_id = validated.requestId

    # ----------------------------------------------
    # 2.1 Retrieve authoritative lifecycle records
    # ----------------------------------------------

    request = get_request(
        request_id,
        connection=connection,
    )

    if request is None:

        raise CancellationPersistenceError(
            "Associated request does not exist."
        )

    challenge = get_challenge_for_request(
        request_id,
        connection=connection,
    )

    if challenge is None:

        raise CancellationPersistenceError(
            "Associated challenge does not exist."
        )

    # ----------------------------------------------
    # 2.2 Validate lifecycle conditions
    # ----------------------------------------------

    if request["status"] != "delivered":

        raise CancellationPersistenceError(
            "Request must have delivered status."
        )

    if challenge["state"] != "issued":

        raise CancellationPersistenceError(
            "Challenge must have issued state."
        )

    if validated.cancelledBy != request["requesterId"]:

        raise CancellationPersistenceError(
            "Cancellation requester binding mismatch."
        )

    # ----------------------------------------------
    # 2.3 Validate existing cancellation metadata
    # ----------------------------------------------

    existing = get_request_cancellation(
        request_id,
        connection=connection,
    )

    if existing is not None:

        raise CancellationPersistenceError(
            "Cancellation metadata already exists."
        )


    # ----------------------------------------------
    # 2.4 Validate authoritative cancellation time
    # ----------------------------------------------

    # The calling lifecycle service captures and
    # validates the authoritative timestamp once
    # within the same transaction.

    cancelled_at = validated.cancelledAt

    if not (
        challenge["issuedAt"]
        <= cancelled_at
        < challenge["expiresAt"]
    ):

        raise CancellationPersistenceError(
            "Cancellation is outside the valid "
            "challenge lifetime."
        )


    # ----------------------------------------------
    # 2.5 Persist cancellation metadata
    # ----------------------------------------------

    stored = insert_request_cancellation(
        validated,
        connection=connection,
    )

    # ----------------------------------------------
    # 2.6 Transition challenge
    # ----------------------------------------------

    challenge_cancelled = _cancel_challenge(
        challenge_id=challenge["challengeId"],
        cancelled_at=cancelled_at,
        connection=connection,
    )

    if challenge_cancelled is not True:

        raise CancellationPersistenceError(
            "Challenge cancellation transition failed."
        )

    # ----------------------------------------------
    # 2.7 Transition request
    # ----------------------------------------------

    request_cancelled = _cancel_request(
        request_id=request_id,
        cancelled_at=cancelled_at,
        connection=connection,
    )

    if request_cancelled is not True:

        raise CancellationPersistenceError(
            "Request cancellation transition failed."
        )

    # ----------------------------------------------
    # 2.8 Verify final persisted state
    # ----------------------------------------------

    final_request = get_request(
        request_id,
        connection=connection,
    )

    final_challenge = get_challenge_for_request(
        request_id,
        connection=connection,
    )

    final_metadata = get_request_cancellation(
        request_id,
        connection=connection,
    )

    expected_request = {
        **request,
        "status": "cancelled",
    }

    expected_challenge = {
        **challenge,
        "state": "cancelled",
    }

    if final_request != expected_request:

        raise CancellationPersistenceError(
            "Final request state is inconsistent."
        )

    if final_challenge != expected_challenge:

        raise CancellationPersistenceError(
            "Final challenge state is inconsistent."
        )

    if final_metadata != validated.model_dump(
        mode="python"
    ):

        raise CancellationPersistenceError(
            "Final cancellation metadata is inconsistent."
        )

    return stored
