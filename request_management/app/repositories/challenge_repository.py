"""
DeepProof - Challenge Persistence Repository

Owner: Person 2
Reference: Integration Specification v5.4

Provides challenge storage, request binding,
immutable field protection and retrieval.
"""

import sqlite3

from collections.abc import Callable
from contextlib import closing
from typing import Any

from request_management.app.models.challenge import Challenge

from request_management.app.repositories.request_repository import (
    get_request,
    get_request_cancellation,
)


# --------------------------------------------------
# 1. Repository exceptions
# --------------------------------------------------

class ChallengeBindingError(ValueError):
    """Raised when challenge request binding fails."""


class ChallengeRepositoryConfigurationError(RuntimeError):
    """Raised when no read connection is available."""


# --------------------------------------------------
# 2. Connection configuration
# --------------------------------------------------

_read_connection_factory: (
    Callable[[], sqlite3.Connection] | None
) = None


def configure_challenge_repository(
    connection_factory: Callable[
        [], sqlite3.Connection
    ],
) -> None:

    if not callable(connection_factory):
        raise TypeError(
            "A callable connection factory is required."
        )

    global _read_connection_factory

    _read_connection_factory = connection_factory


# --------------------------------------------------
# 3. Database field mapping
# --------------------------------------------------

CHALLENGE_COLUMNS = (
    "schemaVersion",
    "challengeId",
    "requestId",
    "requestHash",
    "requesterId",
    "expectedSenderId",
    "challengeCommitment",
    "issuedAt",
    "expiresAt",
    "state",
)


IMMUTABLE_CHALLENGE_COLUMNS = tuple(
    column
    for column in CHALLENGE_COLUMNS
    if column != "state"
)


# --------------------------------------------------
# 4. Challenge table schema
# --------------------------------------------------

CREATE_CHALLENGES_TABLE = """
CREATE TABLE IF NOT EXISTS challenges (

    schemaVersion TEXT NOT NULL
        CHECK (schemaVersion = '1.0'),

    challengeId TEXT PRIMARY KEY NOT NULL,

    requestId TEXT NOT NULL UNIQUE,

    requestHash TEXT NOT NULL
        CHECK (
            length(requestHash) = 64
            AND requestHash NOT GLOB '*[^0-9a-f]*'
        ),

    requesterId TEXT NOT NULL,

    expectedSenderId TEXT NOT NULL,

    challengeCommitment TEXT NOT NULL UNIQUE
        CHECK (
            length(challengeCommitment) = 64
            AND challengeCommitment
                NOT GLOB '*[^0-9a-f]*'
        ),

    issuedAt TEXT NOT NULL,

    expiresAt TEXT NOT NULL,

    state TEXT NOT NULL
        CHECK (
            state IN (
                'issued',
                'used',
                'expired',
                'cancelled'
            )
        ),


    CHECK (requesterId <> expectedSenderId),

    CHECK (expiresAt > issuedAt),

    FOREIGN KEY (requestId)
        REFERENCES requests (requestId)
        ON UPDATE RESTRICT
        ON DELETE RESTRICT

) STRICT
"""


# --------------------------------------------------
# 5. Database indexes
# --------------------------------------------------

CREATE_CHALLENGE_INBOX_INDEX = """
CREATE INDEX IF NOT EXISTS idx_challenges_inbox
ON challenges (
    expectedSenderId,
    state,
    expiresAt
)
"""


CREATE_CHALLENGE_EXPIRY_INDEX = """
CREATE INDEX IF NOT EXISTS idx_challenges_expiry
ON challenges (state, expiresAt)
"""


# --------------------------------------------------
# 6. Immutable field protection
# --------------------------------------------------

IMMUTABLE_CHANGE_CONDITION = " OR ".join(
    f'NEW."{column}" IS NOT OLD."{column}"'
    for column in IMMUTABLE_CHALLENGE_COLUMNS
)


CREATE_CHALLENGE_IMMUTABILITY_TRIGGER = f"""
CREATE TRIGGER IF NOT EXISTS
    prevent_challenge_immutable_update

BEFORE UPDATE ON challenges

FOR EACH ROW

WHEN {IMMUTABLE_CHANGE_CONDITION}

BEGIN

    SELECT RAISE(
        ABORT,
        'Immutable challenge fields cannot be modified.'
    );

END
"""


CREATE_CHALLENGE_DELETE_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    prevent_challenge_delete

BEFORE DELETE ON challenges

FOR EACH ROW

BEGIN

    SELECT RAISE(
        ABORT,
        'Stored challenges cannot be deleted.'
    );

END
"""


CREATE_CHALLENGE_REPLACEMENT_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    prevent_challenge_replacement

BEFORE INSERT ON challenges

FOR EACH ROW

WHEN EXISTS (
    SELECT 1
    FROM challenges
    WHERE challengeId = NEW.challengeId
       OR requestId = NEW.requestId
       OR challengeCommitment = NEW.challengeCommitment
)

BEGIN

    SELECT RAISE(
        ABORT,
        'Challenge already exists.'
    );

END
"""


# --------------------------------------------------
# 7. Challenge state protection
# --------------------------------------------------

CREATE_CHALLENGE_STATE_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    prevent_invalid_challenge_state_transition

BEFORE UPDATE OF state ON challenges

FOR EACH ROW

WHEN NEW.state IS NOT OLD.state

AND NOT (
    OLD.state = 'issued'
    AND NEW.state IN ('used', 'expired', 'cancelled')
)

BEGIN

    SELECT RAISE(
        ABORT,
        'Invalid challenge state transition.'
    );

END
"""


CREATE_CHALLENGE_INITIAL_STATE_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    enforce_initial_challenge_state

BEFORE INSERT ON challenges

FOR EACH ROW

WHEN NEW.state IS NOT 'issued'

BEGIN

    SELECT RAISE(
        ABORT,
        'New challenges must be issued.'
    );

END
"""


# --------------------------------------------------
# 8. Database request binding protection
# --------------------------------------------------

CREATE_CHALLENGE_BINDING_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    enforce_challenge_request_binding

BEFORE INSERT ON challenges

FOR EACH ROW

WHEN NOT EXISTS (
    SELECT 1
    FROM requests
    WHERE requestId = NEW.requestId
      AND requestHash = NEW.requestHash
      AND requesterId = NEW.requesterId
      AND expectedSenderId = NEW.expectedSenderId
      AND createdAt = NEW.issuedAt
)

BEGIN

    SELECT RAISE(
        ABORT,
        'Challenge request binding failed.'
    );

END
"""


# --------------------------------------------------
# 9. Initialize challenge persistence
# --------------------------------------------------

def initialize_challenge_tables(
    connection: sqlite3.Connection,
) -> None:
    """
    Initialize challenge storage.

    The request table must already exist.
    The caller owns the transaction.
    """

    request_table = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name = 'requests'
        """
    ).fetchone()

    if request_table is None:

        raise sqlite3.OperationalError(
            "Request table must be initialized first."
        )

    statements = (
        CREATE_CHALLENGES_TABLE,
        CREATE_CHALLENGE_INBOX_INDEX,
        CREATE_CHALLENGE_EXPIRY_INDEX,
        CREATE_CHALLENGE_IMMUTABILITY_TRIGGER,
        CREATE_CHALLENGE_DELETE_TRIGGER,
        CREATE_CHALLENGE_REPLACEMENT_TRIGGER,
        CREATE_CHALLENGE_STATE_TRIGGER,
        CREATE_CHALLENGE_INITIAL_STATE_TRIGGER,
        CREATE_CHALLENGE_BINDING_TRIGGER,
    )

    for statement in statements:

        connection.execute(statement)


# --------------------------------------------------
# 10. Verify challenge request binding
# --------------------------------------------------

def validate_challenge_request_binding(
    challenge: Challenge,
    *,
    connection: sqlite3.Connection,
) -> None:

    request = get_request(
        challenge.requestId,
        connection=connection,
    )

    if request is None:

        raise ChallengeBindingError(
            "Associated request does not exist."
        )

    bindings = {
        "requestId": "requestId",
        "requestHash": "requestHash",
        "requesterId": "requesterId",
        "expectedSenderId": "expectedSenderId",
        "issuedAt": "createdAt",
    }

    for challenge_field, request_field in bindings.items():

        if getattr(
            challenge,
            challenge_field,
        ) != request[request_field]:

            raise ChallengeBindingError(
                f"Challenge binding mismatch: "
                f"{challenge_field}."
            )


# --------------------------------------------------
# 11. Insert challenge
# --------------------------------------------------

def insert_challenge(
    challenge: Challenge,
    *,
    connection: sqlite3.Connection,
) -> Challenge:
    """
    Insert one challenge for an existing request.

    No commit, rollback or connection closure
    is performed by this function.
    """

    if not isinstance(challenge, Challenge):

        raise TypeError(
            "A Challenge model is required."
        )

    validated = Challenge.model_validate(
        challenge.model_dump(mode="python")
    )

    if validated.state != "issued":

        raise ValueError(
            "New challenges must have issued state."
        )

    validate_challenge_request_binding(
        validated,
        connection=connection,
    )

    payload = validated.model_dump(
        mode="python"
    )

    columns = ", ".join(
        f'"{column}"'
        for column in CHALLENGE_COLUMNS
    )

    placeholders = ", ".join(
        "?" for _ in CHALLENGE_COLUMNS
    )

    values = tuple(
        payload[column]
        for column in CHALLENGE_COLUMNS
    )

    connection.execute(
        f"""
        INSERT INTO challenges ({columns})
        VALUES ({placeholders})
        """,
        values,
    )

    return validated


# --------------------------------------------------
# 12. Internal challenge retrieval
# --------------------------------------------------

def _get_challenge_with_connection(
    lookup_field: str,
    lookup_value: str,
    connection: sqlite3.Connection,
) -> dict[str, Any] | None:

    if lookup_field not in (
        "challengeId",
        "requestId",
    ):

        raise ValueError(
            "Unsupported challenge lookup field."
        )

    columns = ", ".join(
        f'"{column}"'
        for column in CHALLENGE_COLUMNS
    )

    cursor = connection.execute(
        f"""
        SELECT {columns}
        FROM challenges
        WHERE "{lookup_field}" = ?
        """,
        (lookup_value,),
    )

    try:

        row = cursor.fetchone()

    finally:

        cursor.close()

    if row is None:

        return None

    payload = dict(
        zip(
            CHALLENGE_COLUMNS,
            row,
            strict=True,
        )
    )

    challenge = Challenge.model_validate(
        payload
    )

    validate_challenge_request_binding(
        challenge,
        connection=connection,
    )

    return challenge.model_dump(
        mode="python"
    )


# --------------------------------------------------
# 13. Connection ownership handling
# --------------------------------------------------

def _retrieve_challenge(
    lookup_field: str,
    lookup_value: str,
    connection: sqlite3.Connection | None,
) -> dict[str, Any] | None:

    if (
        not isinstance(lookup_value, str)
        or not lookup_value.strip()
    ):

        raise ValueError(
            "A valid lookup ID is required."
        )

    if connection is not None:

        return _get_challenge_with_connection(
            lookup_field,
            lookup_value,
            connection,
        )

    if _read_connection_factory is None:

        raise ChallengeRepositoryConfigurationError(
            "Challenge repository read connection "
            "factory has not been configured."
        )

    with closing(
        _read_connection_factory()
    ) as owned_connection:

        return _get_challenge_with_connection(
            lookup_field,
            lookup_value,
            owned_connection,
        )


# --------------------------------------------------
# 14. Public challenge retrieval interfaces
# --------------------------------------------------

def get_challenge(
    challenge_id: str,
    connection: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:

    return _retrieve_challenge(
        "challengeId",
        challenge_id,
        connection,
    )


def get_challenge_for_request(
    request_id: str,
    connection: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:

    return _retrieve_challenge(
        "requestId",
        request_id,
        connection,
    )


def get_challenge_commitment(
    challenge_id: str,
    connection: sqlite3.Connection | None = None,
) -> str | None:

    challenge = get_challenge(
        challenge_id,
        connection=connection,
    )

    if challenge is None:

        return None

    return challenge["challengeCommitment"]


# 15. Authoritative lifecycle mutations (caller-managed transaction)
def _transition_challenge(*, challenge_id: str, target: str,
                          connection: sqlite3.Connection) -> bool:
    from request_management.app.services.lifecycle_clock import lifecycle_now

    if not connection.in_transaction:
        raise RuntimeError('An active caller transaction is required.')
    challenge = get_challenge(challenge_id, connection=connection)
    if challenge is None or challenge['state'] != 'issued':
        return False
    request = get_request(challenge['requestId'], connection=connection)
    now = lifecycle_now()
    if now < challenge['issuedAt']:
        return False
    if target == 'used':
        if now >= challenge['expiresAt'] or request['status'] not in (
            'delivered', 'confirmed', 'rejected'
        ):
            return False
    elif target == 'expired':
        if now < challenge['expiresAt'] or request['status'] not in (
            'delivered', 'expired'
        ):
            return False
    else:
        raise ValueError('Unsupported challenge transition.')
    cursor = connection.execute(
        "UPDATE challenges SET state = ? WHERE challengeId = ? AND state = 'issued'",
        (target, challenge_id),
    )
    return cursor.rowcount == 1


def consume_challenge(*, challenge_id: str,
                      connection: sqlite3.Connection) -> bool:
    return _transition_challenge(challenge_id=challenge_id, target='used',
                                 connection=connection)


def expire_challenge(*, challenge_id: str,
                     connection: sqlite3.Connection) -> bool:
    return _transition_challenge(challenge_id=challenge_id, target='expired',
                                 connection=connection)

# --------------------------------------------------
# 16. Internal challenge cancellation transition
# --------------------------------------------------

def _cancel_challenge(
    *,
    challenge_id: str,
    cancelled_at: str,
    connection: sqlite3.Connection,
) -> bool:
    """
    Transition an issued challenge to cancelled.

    This internal persistence operation must only
    be called by the atomic cancellation workflow.

    The caller owns the transaction and is responsible
    for authoritative policy and evidence checks.

    No commit, rollback or connection closure is
    performed by this function.
    """

    if not connection.in_transaction:

        raise RuntimeError(
            "An active caller transaction is required."
        )

    challenge = get_challenge(
        challenge_id,
        connection=connection,
    )

    if challenge is None:

        return False

    if challenge["state"] != "issued":

        return False

    request = get_request(
        challenge["requestId"],
        connection=connection,
    )

    if request is None:

        return False

    if request["status"] != "delivered":

        return False

    metadata = get_request_cancellation(
        challenge["requestId"],
        connection=connection,
    )

    if metadata is None:

        return False

    if metadata["cancelledAt"] != cancelled_at:

        return False

    if not (
        challenge["issuedAt"]
        <= cancelled_at
        < challenge["expiresAt"]
    ):

        return False

    cursor = connection.execute(
        """
        UPDATE challenges
        SET state = 'cancelled'
        WHERE challengeId = ?
          AND state = 'issued'
        """,
        (challenge_id,),
    )

    try:

        return cursor.rowcount == 1

    finally:

        cursor.close()