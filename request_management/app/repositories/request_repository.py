"""
DeepProof - Request Persistence Repository

Owner: Person 2
Reference: Integration Specification v5.4

Provides SQLite persistence for immutable requests
and their associated lifecycle information.

Transaction ownership belongs to the calling service.
"""

import sqlite3

from collections.abc import Callable
from contextlib import closing
from typing import Any

from request_management.app.models.request import (
    LockedRequest,
    StoredRequest,
    RequestCancellation,
)

from request_management.app.services.request_locking_service import (
    get_canonical_payload,
    verify_request_integrity,
)


# --------------------------------------------------
# 1. Repository exceptions
# --------------------------------------------------

class RequestIntegrityError(ValueError):
    """Raised when request hash consistency fails."""


class RequestRepositoryConfigurationError(RuntimeError):
    """Raised when no read connection is available."""

class CancellationIntegrityError(ValueError):
    """Raised when cancellation metadata binding fails."""

# --------------------------------------------------
# 2. Database connection configuration
# --------------------------------------------------

_read_connection_factory: (
    Callable[[], sqlite3.Connection] | None
) = None


def configure_request_repository(
    connection_factory: Callable[
        [], sqlite3.Connection
    ],
) -> None:
    """
    Configure the connection factory for standalone
    request retrieval.

    During actual integration, Person 1's shared
    get_connection function will be supplied here.
    """

    if not callable(connection_factory):
        raise TypeError(
            "A callable connection factory is required."
        )

    global _read_connection_factory

    _read_connection_factory = connection_factory


# --------------------------------------------------
# 3. Database field mapping
# --------------------------------------------------

REQUEST_COLUMNS = (
    "schemaVersion",
    "requestId",
    "circleId",
    "requesterId",
    "expectedSenderId",
    "channel",
    "requestType",
    "amountMinor",
    "currency",
    "recipientName",
    "destinationAccount",
    "description",
    "policyVersion",
    "createdAt",
    "requestHash",
    "status",
    "earlyCorroborationRequestedAt",
)


IMMUTABLE_REQUEST_COLUMNS = (
    "schemaVersion",
    "requestId",
    "circleId",
    "requesterId",
    "expectedSenderId",
    "channel",
    "requestType",
    "amountMinor",
    "currency",
    "recipientName",
    "destinationAccount",
    "description",
    "policyVersion",
    "createdAt",
    "requestHash",
)

# --------------------------------------------------
# 3.1 Cancellation metadata field mapping
# --------------------------------------------------

CANCELLATION_COLUMNS = (
    "requestId",
    "cancelledAt",
    "cancelledBy",
    "cancellationPolicyDecisionId",
)

# --------------------------------------------------
# 4. Request table schema
# --------------------------------------------------

CREATE_REQUESTS_TABLE = """
CREATE TABLE IF NOT EXISTS requests (

    schemaVersion TEXT NOT NULL
        CHECK (schemaVersion = '1.1'),

    requestId TEXT PRIMARY KEY NOT NULL,

    circleId TEXT NOT NULL,

    requesterId TEXT NOT NULL,

    expectedSenderId TEXT NOT NULL,

    channel TEXT NOT NULL
        CHECK (
            channel IN (
                'voice',
                'video',
                'text',
                'email'
            )
        ),

    requestType TEXT NOT NULL,

    amountMinor INTEGER
        CHECK (
            amountMinor IS NULL
            OR (
                amountMinor > 0
                AND amountMinor <= 9007199254740991
            )
        ),

    currency TEXT,

    recipientName TEXT,

    destinationAccount TEXT,

    description TEXT NOT NULL
        CHECK (
            length(description) BETWEEN 1 AND 280
        ),

    policyVersion INTEGER NOT NULL
        CHECK (
            policyVersion >= 1
            AND policyVersion <= 9007199254740991
        ),

    createdAt TEXT NOT NULL,

    requestHash TEXT NOT NULL
        CHECK (
            length(requestHash) = 64
            AND requestHash NOT GLOB '*[^0-9a-f]*'
        ),

    status TEXT NOT NULL
        CHECK (
            status IN (
                'created',
                'delivered',
                'confirmed',
                'rejected',
                'expired',
                'cancelled'
            )
        ),

    earlyCorroborationRequestedAt TEXT

) STRICT
"""

# --------------------------------------------------
# 4.1 Cancellation metadata table
# --------------------------------------------------

CREATE_REQUEST_CANCELLATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS request_cancellations (

    requestId TEXT PRIMARY KEY NOT NULL,

    cancelledAt TEXT NOT NULL
        CHECK (
            length(cancelledAt) = 20
            AND cancelledAt GLOB
                '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'
        ),

    cancelledBy TEXT NOT NULL
        CHECK (length(trim(cancelledBy)) > 0),

    cancellationPolicyDecisionId TEXT NOT NULL UNIQUE
        CHECK (
            length(trim(cancellationPolicyDecisionId)) > 0
        ),

    FOREIGN KEY (requestId)
        REFERENCES requests (requestId)
        ON DELETE RESTRICT
        ON UPDATE RESTRICT

) STRICT
"""


# --------------------------------------------------
# 5. Request indexes
# --------------------------------------------------

CREATE_REQUESTER_INDEX = """
CREATE INDEX IF NOT EXISTS idx_requests_requester
ON requests (requesterId, createdAt)
"""


CREATE_EXPECTED_SENDER_INDEX = """
CREATE INDEX IF NOT EXISTS idx_requests_expected_sender
ON requests (expectedSenderId, status)
"""


CREATE_CIRCLE_INDEX = """
CREATE INDEX IF NOT EXISTS idx_requests_circle
ON requests (circleId)
"""


# --------------------------------------------------
# 6. Immutable field protection
# --------------------------------------------------

IMMUTABLE_CHANGE_CONDITION = " OR ".join(
    f'NEW."{column}" IS NOT OLD."{column}"'
    for column in IMMUTABLE_REQUEST_COLUMNS
)


CREATE_IMMUTABILITY_TRIGGER = f"""
CREATE TRIGGER IF NOT EXISTS
    prevent_request_immutable_update

BEFORE UPDATE ON requests

FOR EACH ROW

WHEN {IMMUTABLE_CHANGE_CONDITION}

BEGIN

    SELECT RAISE(
        ABORT,
        'Immutable request fields cannot be modified.'
    );

END
"""


CREATE_REQUEST_DELETE_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    prevent_request_delete

BEFORE DELETE ON requests

FOR EACH ROW

BEGIN

    SELECT RAISE(
        ABORT,
        'Stored requests cannot be deleted.'
    );

END
"""


CREATE_REQUEST_REPLACEMENT_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    prevent_request_replacement

BEFORE INSERT ON requests

FOR EACH ROW

WHEN EXISTS (
    SELECT 1
    FROM requests
    WHERE requestId = NEW.requestId
)

BEGIN

    SELECT RAISE(
        ABORT,
        'Request ID already exists.'
    );

END
"""

# --------------------------------------------------
# 6.1 Cancellation metadata protection
# --------------------------------------------------

CREATE_CANCELLATION_UPDATE_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    prevent_cancellation_update

BEFORE UPDATE ON request_cancellations

FOR EACH ROW

BEGIN

    SELECT RAISE(
        ABORT,
        'Cancellation metadata cannot be modified.'
    );

END
"""


CREATE_CANCELLATION_DELETE_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    prevent_cancellation_delete

BEFORE DELETE ON request_cancellations

FOR EACH ROW

BEGIN

    SELECT RAISE(
        ABORT,
        'Cancellation metadata cannot be deleted.'
    );

END
"""


CREATE_CANCELLATION_REPLACEMENT_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    prevent_cancellation_replacement

BEFORE INSERT ON request_cancellations

FOR EACH ROW

WHEN EXISTS (
    SELECT 1
    FROM request_cancellations
    WHERE requestId = NEW.requestId
       OR cancellationPolicyDecisionId =
          NEW.cancellationPolicyDecisionId
)

BEGIN

    SELECT RAISE(
        ABORT,
        'Cancellation metadata already exists.'
    );

END
"""


CREATE_CANCELLATION_BINDING_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS
    enforce_cancellation_request_binding

BEFORE INSERT ON request_cancellations

FOR EACH ROW

WHEN NOT EXISTS (
    SELECT 1
    FROM requests
    WHERE requestId = NEW.requestId
      AND requesterId = NEW.cancelledBy
      AND createdAt <= NEW.cancelledAt
)

BEGIN

    SELECT RAISE(
        ABORT,
        'Invalid cancellation request binding.'
    );

END
"""

# --------------------------------------------------
# 7. Initialise request persistence
# --------------------------------------------------

def initialize_request_tables(
    connection: sqlite3.Connection,
) -> None:
    """
    Create request storage, cancellation metadata,
    indexes and protection triggers using the
    supplied connection.

    The caller owns the transaction.
    """

    statements = (
        CREATE_REQUESTS_TABLE,
        CREATE_REQUESTER_INDEX,
        CREATE_EXPECTED_SENDER_INDEX,
        CREATE_CIRCLE_INDEX,
        CREATE_IMMUTABILITY_TRIGGER,
        CREATE_REQUEST_DELETE_TRIGGER,
        CREATE_REQUEST_REPLACEMENT_TRIGGER,
        CREATE_REQUEST_CANCELLATIONS_TABLE,
        CREATE_CANCELLATION_UPDATE_TRIGGER,
        CREATE_CANCELLATION_DELETE_TRIGGER,
        CREATE_CANCELLATION_REPLACEMENT_TRIGGER,
        CREATE_CANCELLATION_BINDING_TRIGGER,
    )

    for statement in statements:

        connection.execute(statement)

# --------------------------------------------------
# 8. Convert locked request to stored request
# --------------------------------------------------

def build_stored_request(
    request: LockedRequest,
) -> StoredRequest:
    """
    Construct the initial persistent request record.

    Newly created requests begin with status 'created'.
    The atomic creation workflow will subsequently
    deliver the request with its associated challenge.
    """

    if not isinstance(request, LockedRequest):
        raise TypeError(
            "A locked request is required."
        )

    if isinstance(request, StoredRequest):
        raise TypeError(
            "Request is already a stored request."
        )

    if not verify_request_integrity(request):
        raise RequestIntegrityError(
            "Request hash does not match "
            "the canonical payload."
        )

    return StoredRequest(
        **get_canonical_payload(request),
        requestHash=request.requestHash,
        status="created",
        earlyCorroborationRequestedAt=None,
    )


# --------------------------------------------------
# 9. Insert request
# --------------------------------------------------

def insert_request(
    request: LockedRequest,
    *,
    connection: sqlite3.Connection,
) -> StoredRequest:
    """
    Insert a new locked request.

    Duplicate request IDs and invalid requests are
    rejected. No existing request is overwritten.

    The caller must commit or roll back the transaction.
    """

    stored_request = build_stored_request(request)

    payload = stored_request.model_dump(
        mode="python"
    )

    columns = ", ".join(
        f'"{column}"'
        for column in REQUEST_COLUMNS
    )

    placeholders = ", ".join(
        "?" for _ in REQUEST_COLUMNS
    )

    values = tuple(
        payload[column]
        for column in REQUEST_COLUMNS
    )

    statement = (
        f"INSERT INTO requests ({columns}) "
        f"VALUES ({placeholders})"
    )

    connection.execute(
        statement,
        values,
    )

    return stored_request


# --------------------------------------------------
# 10. Retrieve request using supplied connection
# --------------------------------------------------

def _get_request_with_connection(
    request_id: str,
    connection: sqlite3.Connection,
) -> dict[str, Any] | None:
    """
    Retrieve and validate an authoritative stored
    request using the supplied database connection.
    """

    columns = ", ".join(
        f'"{column}"'
        for column in REQUEST_COLUMNS
    )

    cursor = connection.execute(
        f"""
        SELECT {columns}
        FROM requests
        WHERE requestId = ?
        """,
        (request_id,),
    )

    try:

        row = cursor.fetchone()

    finally:

        cursor.close()

    if row is None:
        return None

    # Works with ordinary SQLite tuple rows and
    # Person 1's sqlite3.Row configuration.

    payload = dict(
        zip(
            REQUEST_COLUMNS,
            row,
            strict=True,
        )
    )

    stored_request = StoredRequest.model_validate(
        payload
    )

    if not verify_request_integrity(stored_request):
        raise RequestIntegrityError(
            "Stored request hash does not match "
            "the canonical payload."
        )

    return stored_request.model_dump(
        mode="python"
    )


# --------------------------------------------------
# 11. Public request retrieval interface
# --------------------------------------------------

def get_request(
    request_id: str,
    connection: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """
    Retrieve the complete 17-field request record.

    None means that the request genuinely does not
    exist.

    Validation, integrity and database failures are
    propagated to the caller.

    Supplied connections are never committed,
    rolled back or closed by this function.
    """

    if (
        not isinstance(request_id, str)
        or not request_id.strip()
    ):
        raise ValueError(
            "A valid request ID is required."
        )

    if connection is not None:

        return _get_request_with_connection(
            request_id,
            connection,
        )

    if _read_connection_factory is None:

        raise RequestRepositoryConfigurationError(
            "Request repository read connection "
            "factory has not been configured."
        )

    with closing(
        _read_connection_factory()
    ) as owned_connection:

        return _get_request_with_connection(
            request_id,
            owned_connection,
        )


# 12. Authoritative lifecycle mutation (caller-managed transaction)
def update_request_status(*, request_id: str, status: str,
                          connection: sqlite3.Connection) -> bool:
    from request_management.app.repositories.challenge_repository import get_challenge_for_request
    from request_management.app.services.lifecycle_clock import lifecycle_now

    if not isinstance(status, str) or status not in (
        'delivered', 'confirmed', 'rejected', 'expired'
    ):
        return False
    if not connection.in_transaction:
        raise RuntimeError('An active caller transaction is required.')
    request = get_request(request_id, connection=connection)
    if request is None:
        return False
    old = request['status']
    if not ((old == 'created' and status == 'delivered') or
            (old == 'delivered' and status in ('confirmed', 'rejected', 'expired'))):
        return False
    challenge = get_challenge_for_request(request_id, connection=connection)
    if challenge is None:
        return False
    now = lifecycle_now()
    if now < challenge['issuedAt']:
        return False
    if status == 'expired':
        if now < challenge['expiresAt'] or challenge['state'] not in ('issued', 'expired'):
            return False
    else:
        if now >= challenge['expiresAt']:
            return False
        allowed_states = ('issued',) if status == 'delivered' else ('issued', 'used')
        if challenge['state'] not in allowed_states:
            return False
    cursor = connection.execute(
        'UPDATE requests SET status = ? WHERE requestId = ? AND status = ?',
        (status, request_id, old),
    )
    return cursor.rowcount == 1

# --------------------------------------------------
# 13. Cancellation metadata binding validation
# --------------------------------------------------

def validate_cancellation_request_binding(
    cancellation: RequestCancellation,
    *,
    connection: sqlite3.Connection,
) -> None:

    request = get_request(
        cancellation.requestId,
        connection=connection,
    )

    if request is None:

        raise CancellationIntegrityError(
            "Associated request does not exist."
        )

    if cancellation.cancelledBy != request["requesterId"]:

        raise CancellationIntegrityError(
            "Cancellation requester binding mismatch."
        )

    if cancellation.cancelledAt < request["createdAt"]:

        raise CancellationIntegrityError(
            "Cancellation timestamp precedes request creation."
        )

  # --------------------------------------------------
# 14. Insert cancellation metadata
# --------------------------------------------------

def insert_request_cancellation(
    cancellation: RequestCancellation,
    *,
    connection: sqlite3.Connection,
) -> RequestCancellation:
    """
    Persist validated cancellation metadata.

    The caller owns the transaction.

    Policy eligibility and lifecycle checks must
    be performed by the cancellation workflow.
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

    validate_cancellation_request_binding(
        validated,
        connection=connection,
    )

    payload = validated.model_dump(
        mode="python"
    )

    columns = ", ".join(
        f'"{column}"'
        for column in CANCELLATION_COLUMNS
    )

    placeholders = ", ".join(
        "?" for _ in CANCELLATION_COLUMNS
    )

    values = tuple(
        payload[column]
        for column in CANCELLATION_COLUMNS
    )

    connection.execute(
        f"""
        INSERT INTO request_cancellations ({columns})
        VALUES ({placeholders})
        """,
        values,
    )

    return validated
 # --------------------------------------------------
# 15. Internal cancellation metadata retrieval
# --------------------------------------------------

def _get_cancellation_with_connection(
    request_id: str,
    connection: sqlite3.Connection,
) -> dict[str, Any] | None:

    columns = ", ".join(
        f'"{column}"'
        for column in CANCELLATION_COLUMNS
    )

    cursor = connection.execute(
        f"""
        SELECT {columns}
        FROM request_cancellations
        WHERE requestId = ?
        """,
        (request_id,),
    )

    try:

        row = cursor.fetchone()

    finally:

        cursor.close()

    if row is None:

        return None

    payload = dict(
        zip(
            CANCELLATION_COLUMNS,
            row,
            strict=True,
        )
    )

    cancellation = RequestCancellation.model_validate(
        payload
    )

    validate_cancellation_request_binding(
        cancellation,
        connection=connection,
    )

    return cancellation.model_dump(
        mode="python"
    )
   # --------------------------------------------------
# 16. Public cancellation metadata retrieval
# --------------------------------------------------

def get_request_cancellation(
    request_id: str,
    connection: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """
    Retrieve immutable cancellation metadata.

    None means no cancellation metadata exists.

    Validation, integrity and database failures
    are propagated to the caller.

    Supplied connections remain caller-owned.
    """

    if (
        not isinstance(request_id, str)
        or not request_id.strip()
    ):

        raise ValueError(
            "A valid request ID is required."
        )

    if connection is not None:

        return _get_cancellation_with_connection(
            request_id,
            connection,
        )

    if _read_connection_factory is None:

        raise RequestRepositoryConfigurationError(
            "Request repository read connection "
            "factory has not been configured."
        )

    with closing(
        _read_connection_factory()
    ) as owned_connection:

        return _get_cancellation_with_connection(
            request_id,
            owned_connection,
        )
# --------------------------------------------------
# 17. Internal request cancellation transition
# --------------------------------------------------

def _cancel_request(
    *,
    request_id: str,
    cancelled_at: str,
    connection: sqlite3.Connection,
) -> bool:
    """
    Transition a delivered request to cancelled.

    This internal persistence operation must only
    be called by the atomic cancellation workflow.

    The associated challenge must already have
    been transitioned to cancelled within the
    same caller-managed transaction.

    Authoritative policy and evidence checks are
    the responsibility of the cancellation service.
    """

    from request_management.app.repositories.challenge_repository import (
        get_challenge_for_request,
    )

    if not connection.in_transaction:

        raise RuntimeError(
            "An active caller transaction is required."
        )

    request = get_request(
        request_id,
        connection=connection,
    )

    if request is None:

        return False

    if request["status"] != "delivered":

        return False

    challenge = get_challenge_for_request(
        request_id,
        connection=connection,
    )

    if challenge is None:

        return False

    if challenge["state"] != "cancelled":

        return False

    metadata = get_request_cancellation(
        request_id,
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
        UPDATE requests
        SET status = 'cancelled'
        WHERE requestId = ?
          AND status = 'delivered'
        """,
        (request_id,),
    )

    try:

        return cursor.rowcount == 1

    finally:

        cursor.close()