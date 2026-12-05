
"""
DeepProof - Request Persistence Tests

Owner: Person 2
Reference: Integration Specification v5.4

Tests request storage, retrieval, immutability,
database constraints and transaction ownership.
"""

import sqlite3

import pytest
from pydantic import ValidationError

from request_management.app.models.request import (
    CanonicalRequest,
    LockedRequest,
    StoredRequest,
    MAX_SAFE_INTEGER,
)

from request_management.app.services.request_locking_service import (
    lock_request,
    verify_request_integrity,
)

from request_management.app.repositories import request_repository

from request_management.app.repositories.request_repository import (
    REQUEST_COLUMNS,
    IMMUTABLE_REQUEST_COLUMNS,
    RequestIntegrityError,
    RequestRepositoryConfigurationError,
    configure_request_repository,
    initialize_request_tables,
    build_stored_request,
    insert_request,
    get_request,
)


# --------------------------------------------------
# 1. Constants and fixtures
# --------------------------------------------------

EXPECTED_HASH = (
    "ab1d301ab1f6e503e9a2257a3895e689"
    "bc2bbb5556d61b21e1be287e1b4d07c7"
)

REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)


@pytest.fixture
def canonical_data():

    return {
        "schemaVersion": "1.1",
        "requestId": REQUEST_ID,
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": (
            "Please confirm the request to transfer "
            "USD 4,850.00 to Northbridge Supplies "
            "for invoice NB-208."
        ),
        "policyVersion": 1,
        "createdAt": "2026-11-23T12:00:00Z",
    }


@pytest.fixture
def canonical_request(canonical_data):

    return CanonicalRequest.model_validate(
        canonical_data
    )


@pytest.fixture
def locked_request(canonical_request):

    return lock_request(canonical_request)


@pytest.fixture
def stored_request(locked_request):

    return build_stored_request(locked_request)


@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("BEGIN IMMEDIATE")

    initialize_request_tables(conn)

    conn.commit()

    try:

        yield conn

    finally:

        conn.close()


@pytest.fixture
def persisted_request(connection, locked_request):

    stored = insert_request(
        locked_request,
        connection=connection,
    )

    connection.commit()

    return stored


@pytest.fixture(autouse=True)
def reset_repository_configuration(monkeypatch):

    monkeypatch.setattr(
        request_repository,
        "_read_connection_factory",
        None,
    )


# --------------------------------------------------
# 2. Stored request model tests
# --------------------------------------------------

def test_stored_request_has_exact_fields(
    stored_request,
):

    assert len(stored_request.model_dump()) == 17

    assert set(stored_request.model_dump()) == (
        set(REQUEST_COLUMNS)
    )


def test_stored_request_inherits_locked_request(
    stored_request,
):

    assert isinstance(
        stored_request,
        LockedRequest,
    )


def test_initial_request_status(stored_request):

    assert stored_request.status == "created"


def test_initial_early_corroboration_is_null(
    stored_request,
):

    assert (
        stored_request.earlyCorroborationRequestedAt
        is None
    )


def test_stored_request_preserves_hash(
    stored_request,
):

    assert stored_request.requestHash == EXPECTED_HASH

    assert verify_request_integrity(
        stored_request
    ) is True


@pytest.mark.parametrize(
    "status",
    [
        "created",
        "delivered",
        "confirmed",
        "rejected",
        "expired",
        "cancelled",
    ],
)
def test_supported_status_values(
    stored_request,
    status,
):

    data = stored_request.model_dump()

    data["status"] = status

    result = StoredRequest.model_validate(data)

    assert result.status == status


@pytest.mark.parametrize(
    "status",
    [
        "",
        "pending",
        "CONFIRMED",
        "unknown",
        None,
        123,
        True,
    ],
)
def test_invalid_status_values(
    stored_request,
    status,
):

    data = stored_request.model_dump()

    data["status"] = status

    with pytest.raises(ValidationError):

        StoredRequest.model_validate(data)


@pytest.mark.parametrize(
    "timestamp",
    [
        None,
        "2026-11-23T12:01:00Z",
        "2026-11-23T12:05:00Z",
    ],
)
def test_valid_early_corroboration_timestamp(
    stored_request,
    timestamp,
):

    data = stored_request.model_dump()

    data["earlyCorroborationRequestedAt"] = (
        timestamp
    )

    result = StoredRequest.model_validate(data)

    assert (
        result.earlyCorroborationRequestedAt
        == timestamp
    )


@pytest.mark.parametrize(
    "timestamp",
    [
        "",
        "invalid",
        "2026-02-30T12:00:00Z",
        "2026-11-23T25:00:00Z",
        "2026-11-23T12:00:00+00:00",
        "2026-11-23T12:00:00.000Z",
        "2026-11-23",
        123,
        True,
    ],
)
def test_invalid_early_corroboration_timestamp(
    stored_request,
    timestamp,
):

    data = stored_request.model_dump()

    data["earlyCorroborationRequestedAt"] = (
        timestamp
    )

    with pytest.raises(ValidationError):

        StoredRequest.model_validate(data)


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "earlyCorroborationRequestedAt",
    ],
)
def test_lifecycle_fields_are_required(
    stored_request,
    field,
):

    data = stored_request.model_dump()

    del data[field]

    with pytest.raises(ValidationError):

        StoredRequest.model_validate(data)


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "delivered"),
        (
            "earlyCorroborationRequestedAt",
            "2026-11-23T12:01:00Z",
        ),
    ],
)
def test_stored_snapshot_is_frozen(
    stored_request,
    field,
    value,
):

    with pytest.raises(ValidationError):

        setattr(stored_request, field, value)


# --------------------------------------------------
# 3. Database schema tests
# --------------------------------------------------

def test_request_table_exists(connection):

    row = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = 'requests'
        """
    ).fetchone()

    assert row is not None


def test_database_columns(connection):

    rows = connection.execute(
        "PRAGMA table_info(requests)"
    ).fetchall()

    names = tuple(row["name"] for row in rows)

    assert names == REQUEST_COLUMNS

    assert len(names) == 17


def test_immutable_column_count():

    assert len(IMMUTABLE_REQUEST_COLUMNS) == 15


def test_immutable_columns_exclude_lifecycle():

    assert set(REQUEST_COLUMNS) - set(
        IMMUTABLE_REQUEST_COLUMNS
    ) == {
        "status",
        "earlyCorroborationRequestedAt",
    }


def test_request_primary_key(connection):

    rows = connection.execute(
        "PRAGMA table_info(requests)"
    ).fetchall()

    primary_keys = [
        row["name"]
        for row in rows
        if row["pk"]
    ]

    assert primary_keys == ["requestId"]


def test_request_table_is_strict(connection):

    rows = connection.execute(
        "PRAGMA table_list"
    ).fetchall()

    table = next(
        row for row in rows
        if row["name"] == "requests"
    )

    assert table["strict"] == 1


def test_request_indexes_exist(connection):

    rows = connection.execute(
        "PRAGMA index_list(requests)"
    ).fetchall()

    indexes = {
        row["name"] for row in rows
    }

    assert {
        "idx_requests_requester",
        "idx_requests_expected_sender",
        "idx_requests_circle",
    }.issubset(indexes)


def test_protection_triggers_exist(connection):

    rows = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'trigger'
        AND tbl_name = 'requests'
        """
    ).fetchall()

    triggers = {
        row["name"] for row in rows
    }

    assert {
        "prevent_request_immutable_update",
        "prevent_request_delete",
        "prevent_request_replacement",
    }.issubset(triggers)


def test_repeated_initialization_is_safe(
    connection,
):

    initialize_request_tables(connection)

    initialize_request_tables(connection)

    rows = connection.execute(
        "PRAGMA table_info(requests)"
    ).fetchall()

    assert len(rows) == 17


# --------------------------------------------------
# 4. Request construction and insertion
# --------------------------------------------------

def test_insert_returns_stored_request(
    connection,
    locked_request,
):

    result = insert_request(
        locked_request,
        connection=connection,
    )

    assert isinstance(result, StoredRequest)


def test_insert_preserves_canonical_fields(
    connection,
    locked_request,
):

    stored = insert_request(
        locked_request,
        connection=connection,
    )

    for field in IMMUTABLE_REQUEST_COLUMNS:

        assert getattr(stored, field) == (
            getattr(locked_request, field)
        )


def test_insert_does_not_modify_original(
    connection,
    locked_request,
):

    original = locked_request.model_dump()

    insert_request(
        locked_request,
        connection=connection,
    )

    assert locked_request.model_dump() == original


def test_insert_non_money_request(
    connection,
    canonical_data,
):

    canonical_data.update(
        {
            "requestType": "other",
            "channel": "text",
            "description": "Please confirm this message.",
            "amountMinor": None,
            "currency": None,
            "recipientName": None,
            "destinationAccount": None,
        }
    )

    canonical = CanonicalRequest.model_validate(
        canonical_data
    )

    locked = lock_request(canonical)

    insert_request(
        locked,
        connection=connection,
    )

    retrieved = get_request(
        locked.requestId,
        connection=connection,
    )

    for field in (
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ):

        assert field in retrieved

        assert retrieved[field] is None


def test_insert_duplicate_request_rejected(
    connection,
    locked_request,
    persisted_request,
):

    with pytest.raises(sqlite3.IntegrityError):

        insert_request(
            locked_request,
            connection=connection,
        )

    count = connection.execute(
        "SELECT COUNT(*) FROM requests"
    ).fetchone()[0]

    assert count == 1


def test_insert_inconsistent_hash_rejected(
    connection,
    locked_request,
):

    modified = locked_request.model_copy(
        update={"amountMinor": 100}
    )

    with pytest.raises(RequestIntegrityError):

        insert_request(
            modified,
            connection=connection,
        )

    assert get_request(
        REQUEST_ID,
        connection=connection,
    ) is None


def test_insert_malformed_hash_rejected(
    connection,
    locked_request,
):

    modified = locked_request.model_copy(
        update={"requestHash": "invalid"}
    )

    with pytest.raises(ValidationError):

        insert_request(
            modified,
            connection=connection,
        )


def test_insert_invalid_canonical_value_rejected(
    connection,
    locked_request,
):

    modified = locked_request.model_copy(
        update={"amountMinor": -100}
    )

    with pytest.raises(ValidationError):

        insert_request(
            modified,
            connection=connection,
        )


def test_canonical_request_cannot_be_inserted(
    connection,
    canonical_request,
):

    with pytest.raises(TypeError):

        insert_request(
            canonical_request,
            connection=connection,
        )


def test_stored_request_cannot_be_reinserted(
    connection,
    stored_request,
):

    with pytest.raises(TypeError):

        insert_request(
            stored_request,
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_request",
    [None, {}, [], "request", 123],
)
def test_invalid_insert_input_type(
    connection,
    invalid_request,
):

    with pytest.raises(TypeError):

        insert_request(
            invalid_request,
            connection=connection,
        )


# --------------------------------------------------
# 5. Request retrieval tests
# --------------------------------------------------

def test_retrieve_complete_request(
    connection,
    persisted_request,
):

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert isinstance(result, dict)

    assert len(result) == 17

    assert result == (
        persisted_request.model_dump()
    )


def test_missing_request_returns_none(connection):

    assert get_request(
        "req_missing",
        connection=connection,
    ) is None


def test_retrieved_hash_matches_original(
    connection,
    persisted_request,
):

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert result["requestHash"] == EXPECTED_HASH


def test_retrieved_request_integrity(
    connection,
    persisted_request,
):

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    model = StoredRequest.model_validate(result)

    assert verify_request_integrity(model) is True


def test_retrieved_dictionary_is_independent(
    connection,
    persisted_request,
):

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    result["amountMinor"] = 100

    retrieved_again = get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert retrieved_again["amountMinor"] == 485000


def test_tuple_row_retrieval(
    connection,
    persisted_request,
):

    connection.row_factory = None

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert result == (
        persisted_request.model_dump()
    )


@pytest.mark.parametrize(
    "invalid_id",
    [None, "", " ", 123, True, []],
)
def test_invalid_request_id_rejected(
    connection,
    invalid_id,
):

    with pytest.raises(ValueError):

        get_request(
            invalid_id,
            connection=connection,
        )


def test_retrieval_database_failure_propagates():

    conn = sqlite3.connect(":memory:")

    try:

        with pytest.raises(sqlite3.OperationalError):

            get_request(
                REQUEST_ID,
                connection=conn,
            )

    finally:

        conn.close()


def test_closed_connection_failure_propagates():

    conn = sqlite3.connect(":memory:")

    conn.close()

    with pytest.raises(sqlite3.ProgrammingError):

        get_request(
            REQUEST_ID,
            connection=conn,
        )


def test_corrupted_stored_hash_detected(
    connection,
    persisted_request,
):

    # Controlled corruption of an isolated test DB.

    connection.execute(
        "DROP TRIGGER prevent_request_immutable_update"
    )

    connection.execute(
        """
        UPDATE requests
        SET amountMinor = ?
        WHERE requestId = ?
        """,
        (100, REQUEST_ID),
    )

    with pytest.raises(RequestIntegrityError):

        get_request(
            REQUEST_ID,
            connection=connection,
        )


def test_invalid_stored_timestamp_detected(
    connection,
    persisted_request,
):

    connection.execute(
        """
        UPDATE requests
        SET earlyCorroborationRequestedAt = ?
        WHERE requestId = ?
        """,
        ("invalid", REQUEST_ID),
    )

    with pytest.raises(ValidationError):

        get_request(
            REQUEST_ID,
            connection=connection,
        )


# --------------------------------------------------
# 6. Database immutability tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,new_value",
    [
        ("schemaVersion", "2.0"),
        (
            "requestId",
            "req_650e8400-e29b-41d4-a716-446655440000",
        ),
        ("circleId", "circle_other"),
        ("requesterId", "kamal"),
        ("expectedSenderId", "dilini"),
        ("channel", "voice"),
        ("requestType", "other"),
        ("amountMinor", 100),
        ("currency", "LKR"),
        ("recipientName", "Different Recipient"),
        ("destinationAccount", "different-account"),
        ("description", "Modified request"),
        ("policyVersion", 2),
        ("createdAt", "2026-11-23T12:01:00Z"),
        ("requestHash", "0" * 64),
    ],
)
def test_all_immutable_fields_protected(
    connection,
    persisted_request,
    field,
    new_value,
):

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Immutable request fields",
    ):

        connection.execute(
            f"""
            UPDATE requests
            SET "{field}" = ?
            WHERE requestId = ?
            """,
            (new_value, REQUEST_ID),
        )

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert result == (
        persisted_request.model_dump()
    )


@pytest.mark.parametrize(
    "field",
    [
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ],
)
def test_immutable_values_cannot_become_null(
    connection,
    persisted_request,
    field,
):

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            f"""
            UPDATE requests
            SET "{field}" = NULL
            WHERE requestId = ?
            """,
            (REQUEST_ID,),
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("amountMinor", 100),
        ("currency", "USD"),
        ("recipientName", "Recipient"),
        ("destinationAccount", "account"),
    ],
)
def test_immutable_null_cannot_become_value(
    connection,
    canonical_data,
    field,
    value,
):

    canonical_data.update(
        {
            "requestType": "other",
            "amountMinor": None,
            "currency": None,
            "recipientName": None,
            "destinationAccount": None,
        }
    )

    locked = lock_request(
        CanonicalRequest.model_validate(
            canonical_data
        )
    )

    insert_request(
        locked,
        connection=connection,
    )

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            f"""
            UPDATE requests
            SET "{field}" = ?
            WHERE requestId = ?
            """,
            (value, REQUEST_ID),
        )


def test_unchanged_immutable_value_allowed(
    connection,
    persisted_request,
):

    connection.execute(
        """
        UPDATE requests
        SET amountMinor = amountMinor
        WHERE requestId = ?
        """,
        (REQUEST_ID,),
    )

    assert get_request(
        REQUEST_ID,
        connection=connection,
    ) == persisted_request.model_dump()


def test_request_deletion_rejected(
    connection,
    persisted_request,
):

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            """
            DELETE FROM requests
            WHERE requestId = ?
            """,
            (REQUEST_ID,),
        )

    assert get_request(
        REQUEST_ID,
        connection=connection,
    ) is not None


def test_insert_or_replace_rejected(
    connection,
    persisted_request,
):

    data = persisted_request.model_dump()

    data["amountMinor"] = 100

    columns = ", ".join(REQUEST_COLUMNS)

    placeholders = ", ".join(
        "?" for _ in REQUEST_COLUMNS
    )

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            f"""
            INSERT OR REPLACE INTO requests
            ({columns})
            VALUES ({placeholders})
            """,
            tuple(
                data[column]
                for column in REQUEST_COLUMNS
            ),
        )

    assert get_request(
        REQUEST_ID,
        connection=connection,
    )["amountMinor"] == 485000


# --------------------------------------------------
# 7. Lifecycle field storage tests
# --------------------------------------------------

def test_status_can_be_updated(
    connection,
    persisted_request,
):

    connection.execute(
        """
        UPDATE requests
        SET status = 'delivered'
        WHERE requestId = ?
        """,
        (REQUEST_ID,),
    )

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert result["status"] == "delivered"

    assert result["requestHash"] == EXPECTED_HASH


def test_early_corroboration_timestamp_can_be_stored(
    connection,
    persisted_request,
):

    timestamp = "2026-11-23T12:01:00Z"

    connection.execute(
        """
        UPDATE requests
        SET earlyCorroborationRequestedAt = ?
        WHERE requestId = ?
        """,
        (timestamp, REQUEST_ID),
    )

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert (
        result["earlyCorroborationRequestedAt"]
        == timestamp
    )

    assert result["requestHash"] == EXPECTED_HASH


@pytest.mark.parametrize(
    "status",
    ["invalid", "", "CONFIRMED", None],
)
def test_invalid_database_status_rejected(
    connection,
    persisted_request,
    status,
):

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            """
            UPDATE requests
            SET status = ?
            WHERE requestId = ?
            """,
            (status, REQUEST_ID),
        )


def test_lifecycle_updates_preserve_integrity(
    connection,
    persisted_request,
):

    connection.execute(
        """
        UPDATE requests
        SET status = ?,
            earlyCorroborationRequestedAt = ?
        WHERE requestId = ?
        """,
        (
            "delivered",
            "2026-11-23T12:01:00Z",
            REQUEST_ID,
        ),
    )

    result = get_request(
        REQUEST_ID,
        connection=connection,
    )

    model = StoredRequest.model_validate(result)

    assert verify_request_integrity(model) is True


# --------------------------------------------------
# 8. Database constraint tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("schemaVersion", "2.0"),
        ("channel", "unsupported"),
        ("amountMinor", 0),
        ("amountMinor", -1),
        ("amountMinor", MAX_SAFE_INTEGER + 1),
        ("amountMinor", 1.5),
        ("amountMinor", "invalid"),
        ("description", ""),
        ("description", "a" * 281),
        ("policyVersion", 0),
        ("policyVersion", MAX_SAFE_INTEGER + 1),
        ("policyVersion", 1.5),
        ("requestHash", "a" * 63),
        ("requestHash", "a" * 65),
        ("requestHash", "A" * 64),
        ("requestHash", "g" * 64),
        ("status", "unsupported"),
        ("requestId", None),
        ("circleId", None),
        ("requesterId", None),
        ("expectedSenderId", None),
        ("createdAt", None),
    ],
)
def test_invalid_database_insert_rejected(
    connection,
    stored_request,
    field,
    value,
):

    data = stored_request.model_dump()

    data[field] = value

    columns = ", ".join(REQUEST_COLUMNS)

    placeholders = ", ".join(
        "?" for _ in REQUEST_COLUMNS
    )

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            f"""
            INSERT INTO requests ({columns})
            VALUES ({placeholders})
            """,
            tuple(
                data[column]
                for column in REQUEST_COLUMNS
            ),
        )


# --------------------------------------------------
# 9. Transaction ownership tests
# --------------------------------------------------

def test_insert_does_not_commit(
    connection,
    locked_request,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_request(
        locked_request,
        connection=connection,
    )

    assert connection.in_transaction is True

    connection.rollback()

    assert get_request(
        REQUEST_ID,
        connection=connection,
    ) is None


def test_insert_can_be_committed(
    connection,
    locked_request,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_request(
        locked_request,
        connection=connection,
    )

    connection.commit()

    assert get_request(
        REQUEST_ID,
        connection=connection,
    ) is not None


def test_retrieval_does_not_commit(
    connection,
    locked_request,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_request(
        locked_request,
        connection=connection,
    )

    get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert connection.in_transaction is True

    connection.rollback()

    assert get_request(
        REQUEST_ID,
        connection=connection,
    ) is None


def test_duplicate_error_does_not_rollback(
    connection,
    locked_request,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_request(
        locked_request,
        connection=connection,
    )

    with pytest.raises(sqlite3.IntegrityError):

        insert_request(
            locked_request,
            connection=connection,
        )

    assert connection.in_transaction is True

    assert get_request(
        REQUEST_ID,
        connection=connection,
    ) is not None

    connection.rollback()


def test_initialization_does_not_commit():

    conn = sqlite3.connect(":memory:")

    try:

        conn.execute("BEGIN IMMEDIATE")

        initialize_request_tables(conn)

        assert conn.in_transaction is True

        conn.rollback()

        row = conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE name = 'requests'
            """
        ).fetchone()

        assert row is None

    finally:

        conn.close()


def test_supplied_connection_remains_open(
    connection,
    persisted_request,
):

    get_request(
        REQUEST_ID,
        connection=connection,
    )

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1


# --------------------------------------------------
# 10. Standalone connection configuration
# --------------------------------------------------

def test_unconfigured_read_factory_rejected():

    with pytest.raises(
        RequestRepositoryConfigurationError
    ):

        get_request(REQUEST_ID)


@pytest.mark.parametrize(
    "invalid_factory",
    [None, 123, "factory", {}],
)
def test_invalid_connection_factory(
    invalid_factory,
):

    with pytest.raises(TypeError):

        configure_request_repository(
            invalid_factory
        )


def test_supplied_connection_bypasses_factory(
    connection,
    persisted_request,
):

    def unexpected_factory():

        raise AssertionError(
            "Factory must not be called."
        )

    configure_request_repository(
        unexpected_factory
    )

    assert get_request(
        REQUEST_ID,
        connection=connection,
    ) is not None


def test_standalone_retrieval_closes_connection(
    tmp_path,
    locked_request,
):

    db_path = tmp_path / "requests.sqlite3"

    conn = sqlite3.connect(db_path)

    try:

        initialize_request_tables(conn)

        insert_request(
            locked_request,
            connection=conn,
        )

        conn.commit()

    finally:

        conn.close()

    opened_connections = []

    def connection_factory():

        owned = sqlite3.connect(db_path)

        owned.row_factory = sqlite3.Row

        opened_connections.append(owned)

        return owned

    configure_request_repository(
        connection_factory
    )

    result = get_request(REQUEST_ID)

    assert result["requestHash"] == EXPECTED_HASH

    assert len(opened_connections) == 1

    with pytest.raises(sqlite3.ProgrammingError):

        opened_connections[0].execute("SELECT 1")


def test_owned_connection_closed_after_failure():

    opened_connections = []

    def connection_factory():

        conn = sqlite3.connect(":memory:")

        opened_connections.append(conn)

        return conn

    configure_request_repository(
        connection_factory
    )

    with pytest.raises(sqlite3.OperationalError):

        get_request(REQUEST_ID)

    with pytest.raises(sqlite3.ProgrammingError):

        opened_connections[0].execute("SELECT 1")


def test_connection_factory_failure_propagates():

    def connection_factory():

        raise sqlite3.OperationalError(
            "Database unavailable"
        )

    configure_request_repository(
        connection_factory
    )

    with pytest.raises(sqlite3.OperationalError):

        get_request(REQUEST_ID)
