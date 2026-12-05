"""
DeepProof - Request Cancellation Tests

Owner: Person 2

Tests cancellation metadata validation,
persistence and lifecycle behaviour.
"""

import pytest

from pydantic import ValidationError

from request_management.app.models.request import RequestCancellation

import sqlite3

from request_management.app.models.request import CanonicalRequest

from request_management.app.services.request_locking_service import (
    lock_request,
)

from request_management.app.repositories.request_repository import (
    CANCELLATION_COLUMNS,
    initialize_request_tables,
    insert_request,
    get_request,
)

from request_management.app.repositories.request_repository import (
    CancellationIntegrityError,
    RequestRepositoryConfigurationError,
    configure_request_repository,
    insert_request_cancellation,
    get_request_cancellation,
)

from request_management.app.repositories import request_repository

from request_management.app.repositories.request_repository import (
    _cancel_request,
)

from request_management.app.repositories.challenge_repository import (
    initialize_challenge_tables,
    insert_challenge,
    get_challenge_for_request,
    _cancel_challenge,
)

from request_management.app.services.challenge_service import (
    build_challenge,
)


from datetime import datetime, timezone

from request_management.app.repositories import cancellation_repository

from request_management.app.repositories.cancellation_repository import (
    CancellationPersistenceError,
    persist_request_cancellation,
)

# --------------------------------------------------
# 1. Fixtures
# --------------------------------------------------

@pytest.fixture
def cancellation_data():

    return {
        "requestId": (
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        "cancelledAt": "2026-11-23T12:03:00Z",
        "cancelledBy": "alex",
        "cancellationPolicyDecisionId": "policy_decision_001",
    }


# --------------------------------------------------
# 2. Valid cancellation metadata
# --------------------------------------------------

def test_valid_cancellation_metadata(cancellation_data):

    result = RequestCancellation.model_validate(
        cancellation_data
    )

    assert result.model_dump() == cancellation_data


def test_exact_cancellation_fields(cancellation_data):

    result = RequestCancellation.model_validate(
        cancellation_data
    )

    assert len(result.model_dump()) == 4

    assert set(result.model_dump()) == {
        "requestId",
        "cancelledAt",
        "cancelledBy",
        "cancellationPolicyDecisionId",
    }


# --------------------------------------------------
# 3. Required fields
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "requestId",
        "cancelledAt",
        "cancelledBy",
        "cancellationPolicyDecisionId",
    ],
)
def test_missing_cancellation_field(
    cancellation_data,
    field,
):

    del cancellation_data[field]

    with pytest.raises(ValidationError):

        RequestCancellation.model_validate(
            cancellation_data
        )


# --------------------------------------------------
# 4. Invalid field values
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", ""),
        ("requestId", "invalid"),
        ("requestId", None),
        (
            "requestId",
            "req_550E8400-e29b-41d4-a716-446655440000",
        ),
        ("cancelledAt", ""),
        ("cancelledAt", "invalid"),
        ("cancelledAt", None),
        ("cancelledAt", "2026-02-30T12:03:00Z"),
        ("cancelledAt", "2026-11-23T25:03:00Z"),
        ("cancelledAt", "2026-11-23T12:03:00+00:00"),
        ("cancelledAt", "2026-11-23T12:03:00.000Z"),
        ("cancelledBy", ""),
        ("cancelledBy", " "),
        ("cancelledBy", None),
        ("cancelledBy", 123),
        ("cancelledBy", True),
        ("cancellationPolicyDecisionId", ""),
        ("cancellationPolicyDecisionId", " "),
        ("cancellationPolicyDecisionId", None),
        ("cancellationPolicyDecisionId", 123),
        ("cancellationPolicyDecisionId", True),
    ],
)
def test_invalid_cancellation_field(
    cancellation_data,
    field,
    value,
):

    cancellation_data[field] = value

    with pytest.raises(ValidationError):

        RequestCancellation.model_validate(
            cancellation_data
        )


# --------------------------------------------------
# 5. Immutable metadata
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "requestId",
        "cancelledAt",
        "cancelledBy",
        "cancellationPolicyDecisionId",
    ],
)
def test_cancellation_metadata_is_frozen(
    cancellation_data,
    field,
):

    result = RequestCancellation.model_validate(
        cancellation_data
    )

    with pytest.raises(ValidationError):

        setattr(result, field, "modified")


# --------------------------------------------------
# 6. Unexpected field protection
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("requestHash", "a" * 64),
        ("status", "cancelled"),
        ("outcome", "UNVERIFIED"),
        ("isFinal", True),
        ("unexpectedField", "test"),
    ],
)
def test_unexpected_cancellation_field_rejected(
    cancellation_data,
    field,
    value,
):

    cancellation_data[field] = value

    with pytest.raises(ValidationError):

        RequestCancellation.model_validate(
            cancellation_data
        )
# --------------------------------------------------
# 7. Cancellation database fixtures
# --------------------------------------------------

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
def persisted_request(connection, cancellation_data):

    canonical = CanonicalRequest.model_validate({
        "schemaVersion": "1.1",
        "requestId": cancellation_data["requestId"],
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": "Please confirm this request.",
        "policyVersion": 1,
        "createdAt": "2026-11-23T12:00:00Z",
    })

    stored = insert_request(
        lock_request(canonical),
        connection=connection,
    )

    connection.commit()

    return stored


def raw_insert_cancellation(connection, data):

    columns = ", ".join(CANCELLATION_COLUMNS)

    placeholders = ", ".join(
        "?" for _ in CANCELLATION_COLUMNS
    )

    connection.execute(
        f"""
        INSERT INTO request_cancellations ({columns})
        VALUES ({placeholders})
        """,
        tuple(
            data[column]
            for column in CANCELLATION_COLUMNS
        ),
    )


@pytest.fixture
def persisted_cancellation(
    connection,
    persisted_request,
    cancellation_data,
):

    raw_insert_cancellation(
        connection,
        cancellation_data,
    )

    connection.commit()

    return cancellation_data

# --------------------------------------------------
# 8. Cancellation database schema
# --------------------------------------------------

def test_cancellation_database_columns(connection):

    rows = connection.execute(
        "PRAGMA table_info(request_cancellations)"
    ).fetchall()

    assert tuple(
        row["name"] for row in rows
    ) == CANCELLATION_COLUMNS


def test_cancellation_primary_key(connection):

    rows = connection.execute(
        "PRAGMA table_info(request_cancellations)"
    ).fetchall()

    assert [
        row["name"]
        for row in rows
        if row["pk"]
    ] == ["requestId"]


def test_cancellation_table_is_strict(connection):

    rows = connection.execute(
        "PRAGMA table_list"
    ).fetchall()

    table = next(
        row for row in rows
        if row["name"] == "request_cancellations"
    )

    assert table["strict"] == 1


def test_cancellation_foreign_key(connection):

    rows = connection.execute(
        "PRAGMA foreign_key_list(request_cancellations)"
    ).fetchall()

    assert any(
        row["table"] == "requests"
        and row["from"] == "requestId"
        and row["to"] == "requestId"
        for row in rows
    )


def test_cancellation_triggers(connection):

    rows = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'trigger'
          AND tbl_name = 'request_cancellations'
        """
    ).fetchall()

    names = {
        row["name"] for row in rows
    }

    assert {
        "prevent_cancellation_update",
        "prevent_cancellation_delete",
        "prevent_cancellation_replacement",
        "enforce_cancellation_request_binding",
    }.issubset(names)


def test_repeated_cancellation_initialization(
    connection,
):

    initialize_request_tables(connection)
    initialize_request_tables(connection)

    rows = connection.execute(
        "PRAGMA table_info(request_cancellations)"
    ).fetchall()

    assert len(rows) == 4

# --------------------------------------------------
# 9. Cancellation insertion and binding
# --------------------------------------------------

def test_valid_cancellation_database_insertion(
    connection,
    persisted_cancellation,
):

    row = connection.execute(
        """
        SELECT *
        FROM request_cancellations
        WHERE requestId = ?
        """,
        (persisted_cancellation["requestId"],),
    ).fetchone()

    assert dict(row) == persisted_cancellation


def test_cancellation_missing_request_rejected(
    connection,
    cancellation_data,
):

    with pytest.raises(sqlite3.IntegrityError):

        raw_insert_cancellation(
            connection,
            cancellation_data,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("cancelledBy", "mum"),
        ("cancelledBy", "unknown_user"),
        ("cancelledAt", "2026-11-23T11:59:59Z"),
    ],
)
def test_invalid_cancellation_binding(
    connection,
    persisted_request,
    cancellation_data,
    field,
    value,
):

    cancellation_data[field] = value

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Invalid cancellation request binding",
    ):

        raw_insert_cancellation(
            connection,
            cancellation_data,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("cancelledAt", ""),
        ("cancelledAt", "invalid"),
        ("cancelledAt", None),
        ("cancelledAt", "2026-11-23T12:03:00+00:00"),
        ("cancelledAt", "2026-11-23T12:03:00.000Z"),
        ("cancelledBy", ""),
        ("cancelledBy", " "),
        ("cancelledBy", None),
        ("cancellationPolicyDecisionId", ""),
        ("cancellationPolicyDecisionId", " "),
        ("cancellationPolicyDecisionId", None),
    ],
)
def test_invalid_cancellation_database_fields(
    connection,
    persisted_request,
    cancellation_data,
    field,
    value,
):

    cancellation_data[field] = value

    with pytest.raises(sqlite3.IntegrityError):

        raw_insert_cancellation(
            connection,
            cancellation_data,
        )


def test_duplicate_cancellation_rejected(
    connection,
    persisted_cancellation,
):

    with pytest.raises(sqlite3.IntegrityError):

        raw_insert_cancellation(
            connection,
            persisted_cancellation,
        )

# --------------------------------------------------
# 10. Cancellation metadata protection
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        (
            "requestId",
            "req_650e8400-e29b-41d4-a716-446655440000",
        ),
        ("cancelledAt", "2026-11-23T12:04:00Z"),
        ("cancelledBy", "mum"),
        (
            "cancellationPolicyDecisionId",
            "policy_decision_002",
        ),
    ],
)
def test_cancellation_metadata_update_rejected(
    connection,
    persisted_cancellation,
    field,
    value,
):

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Cancellation metadata cannot be modified",
    ):

        connection.execute(
            f"""
            UPDATE request_cancellations
            SET "{field}" = ?
            WHERE requestId = ?
            """,
            (
                value,
                persisted_cancellation["requestId"],
            ),
        )

    row = connection.execute(
        """
        SELECT *
        FROM request_cancellations
        WHERE requestId = ?
        """,
        (persisted_cancellation["requestId"],),
    ).fetchone()

    assert dict(row) == persisted_cancellation


def test_cancellation_deletion_rejected(
    connection,
    persisted_cancellation,
):

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Cancellation metadata cannot be deleted",
    ):

        connection.execute(
            """
            DELETE FROM request_cancellations
            WHERE requestId = ?
            """,
            (persisted_cancellation["requestId"],),
        )


def test_cancellation_replacement_rejected(
    connection,
    persisted_cancellation,
):

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Cancellation metadata already exists",
    ):

        connection.execute(
            """
            INSERT OR REPLACE INTO request_cancellations
            (
                requestId,
                cancelledAt,
                cancelledBy,
                cancellationPolicyDecisionId
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                persisted_cancellation["requestId"],
                "2026-11-23T12:04:00Z",
                persisted_cancellation["cancelledBy"],
                "policy_decision_002",
            ),
        )
# --------------------------------------------------
# 11. Transaction ownership and request integrity
# --------------------------------------------------

def test_cancellation_metadata_rollback(
    connection,
    persisted_request,
    cancellation_data,
):

    connection.execute("BEGIN IMMEDIATE")

    raw_insert_cancellation(
        connection,
        cancellation_data,
    )

    assert connection.in_transaction is True

    connection.rollback()

    count = connection.execute(
        "SELECT COUNT(*) FROM request_cancellations"
    ).fetchone()[0]

    assert count == 0


def test_cancellation_metadata_preserves_request(
    connection,
    persisted_request,
    persisted_cancellation,
):

    result = get_request(
        persisted_cancellation["requestId"],
        connection=connection,
    )

    assert result == persisted_request.model_dump()

    assert len(result) == 17


def test_cancellation_initialization_does_not_commit():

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
            WHERE type = 'table'
              AND name = 'request_cancellations'
            """
        ).fetchone()

        assert row is None

    finally:

        conn.close()

# --------------------------------------------------
# 12. Cancellation repository configuration
# --------------------------------------------------

@pytest.fixture(autouse=True)
def reset_request_repository_configuration(monkeypatch):

    monkeypatch.setattr(
        request_repository,
        "_read_connection_factory",
        None,
    )

 # --------------------------------------------------
# 13. Cancellation repository insertion
# --------------------------------------------------

def test_insert_request_cancellation(
    connection,
    persisted_request,
    cancellation_data,
):

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    connection.execute("BEGIN IMMEDIATE")

    result = insert_request_cancellation(
        metadata,
        connection=connection,
    )

    assert result == metadata

    assert connection.in_transaction is True

    connection.commit()

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) == cancellation_data


def test_cancellation_requires_active_transaction(
    connection,
    persisted_request,
    cancellation_data,
):

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    assert connection.in_transaction is False

    with pytest.raises(
        RuntimeError,
        match="An active caller transaction is required",
    ):

        insert_request_cancellation(
            metadata,
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_value",
    [None, {}, [], 123, "cancelled", True],
)
def test_invalid_cancellation_insertion_type(
    connection,
    invalid_value,
):

    connection.execute("BEGIN IMMEDIATE")

    with pytest.raises(TypeError):

        insert_request_cancellation(
            invalid_value,
            connection=connection,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("cancelledAt", "invalid"),
        ("cancelledBy", " "),
        ("cancellationPolicyDecisionId", ""),
        ("requestId", "invalid"),
    ],
)
def test_cancellation_insertion_revalidates_model(
    connection,
    cancellation_data,
    field,
    value,
):

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    modified = metadata.model_copy(
        update={field: value}
    )

    connection.execute("BEGIN IMMEDIATE")

    with pytest.raises(ValidationError):

        insert_request_cancellation(
            modified,
            connection=connection,
        )


def test_repository_cancellation_missing_request(
    connection,
    cancellation_data,
):

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    connection.execute("BEGIN IMMEDIATE")

    with pytest.raises(
        CancellationIntegrityError,
        match="Associated request does not exist",
    ):

        insert_request_cancellation(
            metadata,
            connection=connection,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("cancelledBy", "mum"),
        ("cancelledBy", "unknown_user"),
        ("cancelledAt", "2026-11-23T11:59:59Z"),
    ],
)
def test_repository_invalid_cancellation_binding(
    connection,
    persisted_request,
    cancellation_data,
    field,
    value,
):

    cancellation_data[field] = value

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    connection.execute("BEGIN IMMEDIATE")

    with pytest.raises(CancellationIntegrityError):

        insert_request_cancellation(
            metadata,
            connection=connection,
        )


def test_repository_duplicate_cancellation(
    connection,
    persisted_cancellation,
):

    metadata = RequestCancellation.model_validate(
        persisted_cancellation
    )

    connection.execute("BEGIN IMMEDIATE")

    with pytest.raises(sqlite3.IntegrityError):

        insert_request_cancellation(
            metadata,
            connection=connection,
        )

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) == persisted_cancellation

# --------------------------------------------------
# 14. Cancellation repository retrieval
# --------------------------------------------------

def test_retrieve_request_cancellation(
    connection,
    persisted_cancellation,
):

    assert get_request_cancellation(
        persisted_cancellation["requestId"],
        connection=connection,
    ) == persisted_cancellation


def test_missing_cancellation_returns_none(
    connection,
    persisted_request,
):

    assert get_request_cancellation(
        persisted_request.requestId,
        connection=connection,
    ) is None


@pytest.mark.parametrize(
    "invalid_id",
    [None, "", " ", 123, True, []],
)
def test_invalid_cancellation_lookup_id(
    connection,
    invalid_id,
):

    with pytest.raises(ValueError):

        get_request_cancellation(
            invalid_id,
            connection=connection,
        )


def test_cancellation_tuple_row_retrieval(
    connection,
    persisted_cancellation,
):

    connection.row_factory = None

    assert get_request_cancellation(
        persisted_cancellation["requestId"],
        connection=connection,
    ) == persisted_cancellation


def test_retrieved_cancellation_is_independent(
    connection,
    persisted_cancellation,
):

    result = get_request_cancellation(
        persisted_cancellation["requestId"],
        connection=connection,
    )

    result["cancelledBy"] = "modified"

    assert get_request_cancellation(
        persisted_cancellation["requestId"],
        connection=connection,
    ) == persisted_cancellation


def test_cancellation_database_failure_propagates():

    conn = sqlite3.connect(":memory:")

    try:

        with pytest.raises(sqlite3.OperationalError):

            get_request_cancellation(
                "missing",
                connection=conn,
            )

    finally:

        conn.close()


def test_cancellation_closed_connection_failure():

    conn = sqlite3.connect(":memory:")

    conn.close()

    with pytest.raises(sqlite3.ProgrammingError):

        get_request_cancellation(
            "missing",
            connection=conn,
        )
 # --------------------------------------------------
# 15. Stored cancellation integrity
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("cancelledBy", "mum"),
        ("cancelledAt", "2026-11-23T11:59:59Z"),
    ],
)
def test_corrupted_cancellation_binding_detected(
    connection,
    persisted_cancellation,
    field,
    value,
):

    # Controlled corruption of isolated test storage.

    connection.execute(
        "DROP TRIGGER prevent_cancellation_update"
    )

    connection.execute(
        f"""
        UPDATE request_cancellations
        SET "{field}" = ?
        WHERE requestId = ?
        """,
        (
            value,
            persisted_cancellation["requestId"],
        ),
    )

    with pytest.raises(CancellationIntegrityError):

        get_request_cancellation(
            persisted_cancellation["requestId"],
            connection=connection,
        )


def test_corrupted_cancellation_timestamp_detected(
    connection,
    persisted_cancellation,
):

    connection.execute(
        "DROP TRIGGER prevent_cancellation_update"
    )

    connection.execute(
        """
        UPDATE request_cancellations
        SET cancelledAt = ?
        WHERE requestId = ?
        """,
        (
            "2026-02-30T12:03:00Z",
            persisted_cancellation["requestId"],
        ),
    )

    with pytest.raises(ValidationError):

        get_request_cancellation(
            persisted_cancellation["requestId"],
            connection=connection,
        )
  # --------------------------------------------------
# 16. Cancellation repository transaction ownership
# --------------------------------------------------

def test_repository_cancellation_rollback(
    connection,
    persisted_request,
    cancellation_data,
):

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    connection.execute("BEGIN IMMEDIATE")

    insert_request_cancellation(
        metadata,
        connection=connection,
    )

    assert connection.in_transaction is True

    connection.rollback()

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) is None


def test_cancellation_retrieval_does_not_commit(
    connection,
    persisted_request,
    cancellation_data,
):

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    connection.execute("BEGIN IMMEDIATE")

    insert_request_cancellation(
        metadata,
        connection=connection,
    )

    get_request_cancellation(
        metadata.requestId,
        connection=connection,
    )

    assert connection.in_transaction is True

    connection.rollback()

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) is None


def test_cancellation_supplied_connection_remains_open(
    connection,
    persisted_cancellation,
):

    get_request_cancellation(
        persisted_cancellation["requestId"],
        connection=connection,
    )

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

# --------------------------------------------------
# 17. Cancellation connection configuration
# --------------------------------------------------

def test_unconfigured_cancellation_read_factory():

    with pytest.raises(
        RequestRepositoryConfigurationError
    ):

        get_request_cancellation("missing")


def test_cancellation_supplied_connection_bypasses_factory(
    connection,
    persisted_cancellation,
):

    def unexpected_factory():

        raise AssertionError(
            "Factory must not be called."
        )

    configure_request_repository(
        unexpected_factory
    )

    assert get_request_cancellation(
        persisted_cancellation["requestId"],
        connection=connection,
    ) == persisted_cancellation


def test_cancellation_owned_connection_closed_after_failure():

    opened_connections = []

    def connection_factory():

        conn = sqlite3.connect(":memory:")

        opened_connections.append(conn)

        return conn

    configure_request_repository(
        connection_factory
    )

    with pytest.raises(sqlite3.OperationalError):

        get_request_cancellation("missing")

    with pytest.raises(sqlite3.ProgrammingError):

        opened_connections[0].execute("SELECT 1")


def test_cancellation_connection_factory_failure():

    def connection_factory():

        raise sqlite3.OperationalError(
            "Database unavailable"
        )

    configure_request_repository(
        connection_factory
    )

    with pytest.raises(sqlite3.OperationalError):

        get_request_cancellation("missing")

# --------------------------------------------------
# 18. Cancellation policy decision uniqueness
# --------------------------------------------------

def test_cancellation_policy_decision_cannot_be_reused(
    connection,
    persisted_request,
    persisted_cancellation,
):

    canonical = {
        field: getattr(persisted_request, field)
        for field in CanonicalRequest.model_fields
    }

    canonical["requestId"] = (
        "req_650e8400-e29b-41d4-a716-446655440000"
    )

    second_request = lock_request(
        CanonicalRequest.model_validate(canonical)
    )

    connection.execute("BEGIN IMMEDIATE")

    insert_request(
        second_request,
        connection=connection,
    )

    metadata = RequestCancellation.model_validate({
        **persisted_cancellation,
        "requestId": second_request.requestId,
    })

    with pytest.raises(sqlite3.IntegrityError):

        insert_request_cancellation(
            metadata,
            connection=connection,
        )

    assert get_request_cancellation(
        second_request.requestId,
        connection=connection,
    ) is None

    assert get_request_cancellation(
        persisted_request.requestId,
        connection=connection,
    ) == persisted_cancellation


# --------------------------------------------------
# 19. Standalone cancellation retrieval
# --------------------------------------------------

def test_cancellation_owned_connection_closed(
    tmp_path,
    persisted_request,
    cancellation_data,
):

    db_path = tmp_path / "cancellations.sqlite3"

    conn = sqlite3.connect(db_path)

    try:

        conn.execute("PRAGMA foreign_keys = ON")

        conn.execute("BEGIN IMMEDIATE")

        initialize_request_tables(conn)

        canonical = CanonicalRequest.model_validate({
            field: getattr(persisted_request, field)
            for field in CanonicalRequest.model_fields
        })

        insert_request(
            lock_request(canonical),
            connection=conn,
        )

        metadata = RequestCancellation.model_validate(
            cancellation_data
        )

        insert_request_cancellation(
            metadata,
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

    assert get_request_cancellation(
        metadata.requestId
    ) == cancellation_data

    assert len(opened_connections) == 1

    with pytest.raises(sqlite3.ProgrammingError):

        opened_connections[0].execute("SELECT 1")

# --------------------------------------------------
# 20. Request cancellation lifecycle fixtures
# --------------------------------------------------

@pytest.fixture
def delivered_request_with_challenge(
    connection,
    persisted_request,
):

    canonical = CanonicalRequest.model_validate({
        field: getattr(persisted_request, field)
        for field in CanonicalRequest.model_fields
    })

    locked = lock_request(canonical)

    challenge = build_challenge(locked)

    connection.execute("BEGIN IMMEDIATE")

    initialize_challenge_tables(connection)

    insert_challenge(
        challenge,
        connection=connection,
    )

    connection.execute(
        """
        UPDATE requests
        SET status = 'delivered'
        WHERE requestId = ?
        """,
        (persisted_request.requestId,),
    )

    connection.commit()

    return challenge


@pytest.fixture
def prepared_request_cancellation(
    connection,
    delivered_request_with_challenge,
    cancellation_data,
):

    connection.execute("BEGIN IMMEDIATE")

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    insert_request_cancellation(
        metadata,
        connection=connection,
    )

    assert _cancel_challenge(
        challenge_id=(
            delivered_request_with_challenge.challengeId
        ),
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is True

    return metadata

 # --------------------------------------------------
# 21. Successful request cancellation
# --------------------------------------------------

def test_cancel_delivered_request(
    connection,
    prepared_request_cancellation,
):

    metadata = prepared_request_cancellation

    original = get_request(
        metadata.requestId,
        connection=connection,
    )

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is True

    expected = {
        **original,
        "status": "cancelled",
    }

    assert get_request(
        metadata.requestId,
        connection=connection,
    ) == expected

    assert connection.in_transaction is True


def test_request_cancellation_preserves_challenge(
    connection,
    prepared_request_cancellation,
):

    metadata = prepared_request_cancellation

    original = get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    )

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is True

    assert get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    ) == original


def test_request_cancellation_preserves_metadata(
    connection,
    prepared_request_cancellation,
):

    metadata = prepared_request_cancellation

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is True

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) == metadata.model_dump()
# --------------------------------------------------
# 22. Invalid request cancellation lifecycle states
# --------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [
        "created",
        "confirmed",
        "rejected",
        "expired",
        "cancelled",
    ],
)
def test_request_cancellation_invalid_status(
    connection,
    prepared_request_cancellation,
    status,
):

    metadata = prepared_request_cancellation

    connection.execute(
        """
        UPDATE requests
        SET status = ?
        WHERE requestId = ?
        """,
        (status, metadata.requestId),
    )

    original = get_request(
        metadata.requestId,
        connection=connection,
    )

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is False

    assert get_request(
        metadata.requestId,
        connection=connection,
    ) == original


@pytest.mark.parametrize(
    "state",
    ["issued", "used", "expired"],
)
def test_request_cancellation_requires_cancelled_challenge(
    connection,
    delivered_request_with_challenge,
    cancellation_data,
    state,
):

    connection.execute("BEGIN IMMEDIATE")

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    insert_request_cancellation(
        metadata,
        connection=connection,
    )

    connection.execute(
        """
        UPDATE challenges
        SET state = ?
        WHERE challengeId = ?
        """,
        (
            state,
            delivered_request_with_challenge.challengeId,
        ),
    )

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is False

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == "delivered"


def test_cancel_missing_request(
    connection,
    prepared_request_cancellation,
):

    assert _cancel_request(
        request_id=(
            "req_650e8400-e29b-41d4-a716-446655440000"
        ),
        cancelled_at=(
            prepared_request_cancellation.cancelledAt
        ),
        connection=connection,
    ) is False


def test_request_cancellation_missing_challenge(
    connection,
    persisted_request,
    cancellation_data,
):

    connection.execute("BEGIN IMMEDIATE")

    initialize_challenge_tables(connection)

    connection.execute(
        """
        UPDATE requests
        SET status = 'delivered'
        WHERE requestId = ?
        """,
        (persisted_request.requestId,),
    )

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    insert_request_cancellation(
        metadata,
        connection=connection,
    )

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is False

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == "delivered"

# --------------------------------------------------
# 23. Request cancellation metadata requirements
# --------------------------------------------------

def test_request_cancellation_requires_metadata(
    connection,
    delivered_request_with_challenge,
):

    challenge = delivered_request_with_challenge

    connection.execute("BEGIN IMMEDIATE")

    connection.execute(
        """
        UPDATE challenges
        SET state = 'cancelled'
        WHERE challengeId = ?
        """,
        (challenge.challengeId,),
    )

    assert _cancel_request(
        request_id=challenge.requestId,
        cancelled_at="2026-11-23T12:03:00Z",
        connection=connection,
    ) is False

    assert get_request(
        challenge.requestId,
        connection=connection,
    )["status"] == "delivered"


@pytest.mark.parametrize(
    "cancelled_at",
    [
        "2026-11-23T12:02:59Z",
        "2026-11-23T12:03:01Z",
        "invalid",
        "",
        None,
        123,
    ],
)
def test_request_cancellation_timestamp_mismatch(
    connection,
    prepared_request_cancellation,
    cancelled_at,
):

    metadata = prepared_request_cancellation

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=cancelled_at,
        connection=connection,
    ) is False

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == "delivered"

# --------------------------------------------------
# 24. Request cancellation timing boundaries
# --------------------------------------------------

@pytest.mark.parametrize(
    "cancelled_at,expected",
    [
        ("2026-11-23T12:00:00Z", True),
        ("2026-11-23T12:00:01Z", True),
        ("2026-11-23T12:05:00Z", True),
        ("2026-11-23T12:09:59Z", True),
        ("2026-11-23T12:10:00Z", False),
        ("2026-11-23T12:10:01Z", False),
        ("2026-11-23T13:00:00Z", False),
    ],
)
def test_request_cancellation_timing_boundaries(
    connection,
    delivered_request_with_challenge,
    cancellation_data,
    cancelled_at,
    expected,
):

    challenge = delivered_request_with_challenge

    metadata = RequestCancellation.model_validate({
        **cancellation_data,
        "cancelledAt": cancelled_at,
    })

    connection.execute("BEGIN IMMEDIATE")

    insert_request_cancellation(
        metadata,
        connection=connection,
    )

    # Prepare the challenge state directly to test
    # the request repository's independent validation.

    connection.execute(
        """
        UPDATE challenges
        SET state = 'cancelled'
        WHERE challengeId = ?
        """,
        (challenge.challengeId,),
    )

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=cancelled_at,
        connection=connection,
    ) is expected

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == (
        "cancelled" if expected else "delivered"
    )

# --------------------------------------------------
# 25. Request cancellation transaction ownership
# --------------------------------------------------

def test_request_cancellation_requires_transaction(
    connection,
    delivered_request_with_challenge,
):

    assert connection.in_transaction is False

    with pytest.raises(
        RuntimeError,
        match="An active caller transaction is required",
    ):

        _cancel_request(
            request_id=(
                delivered_request_with_challenge.requestId
            ),
            cancelled_at="2026-11-23T12:03:00Z",
            connection=connection,
        )


def test_request_cancellation_complete_rollback(
    connection,
    prepared_request_cancellation,
):

    metadata = prepared_request_cancellation

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is True

    assert connection.in_transaction is True

    connection.rollback()

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == "delivered"

    assert get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    )["state"] == "issued"

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) is None


def test_request_cancellation_complete_commit(
    connection,
    prepared_request_cancellation,
):

    metadata = prepared_request_cancellation

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is True

    connection.commit()

    assert connection.in_transaction is False

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == "cancelled"

    assert get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    )["state"] == "cancelled"

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) == metadata.model_dump()


def test_repeated_request_cancellation_refused(
    connection,
    prepared_request_cancellation,
):

    metadata = prepared_request_cancellation

    arguments = {
        "request_id": metadata.requestId,
        "cancelled_at": metadata.cancelledAt,
        "connection": connection,
    }

    assert _cancel_request(**arguments) is True

    assert _cancel_request(**arguments) is False

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == "cancelled"


def test_request_cancellation_connection_remains_open(
    connection,
    prepared_request_cancellation,
):

    metadata = prepared_request_cancellation

    assert _cancel_request(
        request_id=metadata.requestId,
        cancelled_at=metadata.cancelledAt,
        connection=connection,
    ) is True

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

    assert connection.in_transaction is True

# --------------------------------------------------
# 26. Atomic cancellation fixtures
# --------------------------------------------------

@pytest.fixture
def atomic_cancellation_metadata(
    delivered_request_with_challenge,
    cancellation_data,
):

    return RequestCancellation.model_validate(
        cancellation_data
    )


@pytest.fixture
def atomic_cancellation_context(
    connection,
    atomic_cancellation_metadata,
):

    connection.execute("BEGIN IMMEDIATE")

    return atomic_cancellation_metadata

# --------------------------------------------------
# 27. Successful atomic cancellation persistence
# --------------------------------------------------

def test_atomic_cancellation_success(
    connection,
    atomic_cancellation_context,
):

    metadata = atomic_cancellation_context

    result = persist_request_cancellation(
        metadata,
        connection=connection,
    )

    assert isinstance(result, RequestCancellation)

    assert result == metadata

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == "cancelled"

    assert get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    )["state"] == "cancelled"

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) == metadata.model_dump()

    assert connection.in_transaction is True


def test_atomic_cancellation_preserves_request_fields(
    connection,
    atomic_cancellation_context,
):

    metadata = atomic_cancellation_context

    original = get_request(
        metadata.requestId,
        connection=connection,
    )

    persist_request_cancellation(
        metadata,
        connection=connection,
    )

    expected = {
        **original,
        "status": "cancelled",
    }

    assert get_request(
        metadata.requestId,
        connection=connection,
    ) == expected


def test_atomic_cancellation_preserves_challenge_fields(
    connection,
    atomic_cancellation_context,
):

    metadata = atomic_cancellation_context

    original = get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    )

    persist_request_cancellation(
        metadata,
        connection=connection,
    )

    expected = {
        **original,
        "state": "cancelled",
    }

    assert get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    ) == expected


def test_atomic_cancellation_preserves_metadata(
    connection,
    atomic_cancellation_context,
):

    metadata = atomic_cancellation_context

    original = metadata.model_dump()

    result = persist_request_cancellation(
        metadata,
        connection=connection,
    )

    assert metadata.model_dump() == original

    assert result.model_dump() == original

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) == original

# --------------------------------------------------
# 28. Atomic cancellation commit and rollback
# --------------------------------------------------

def test_atomic_cancellation_commit(
    connection,
    atomic_cancellation_context,
):

    metadata = atomic_cancellation_context

    persist_request_cancellation(
        metadata,
        connection=connection,
    )

    connection.commit()

    assert connection.in_transaction is False

    assert get_request(
        metadata.requestId,
        connection=connection,
    )["status"] == "cancelled"

    assert get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    )["state"] == "cancelled"

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) == metadata.model_dump()


def test_atomic_cancellation_rollback(
    connection,
    atomic_cancellation_context,
):

    metadata = atomic_cancellation_context

    original_request = get_request(
        metadata.requestId,
        connection=connection,
    )

    original_challenge = get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    )

    persist_request_cancellation(
        metadata,
        connection=connection,
    )

    connection.rollback()

    assert connection.in_transaction is False

    assert get_request(
        metadata.requestId,
        connection=connection,
    ) == original_request

    assert get_challenge_for_request(
        metadata.requestId,
        connection=connection,
    ) == original_challenge

    assert get_request_cancellation(
        metadata.requestId,
        connection=connection,
    ) is None

# --------------------------------------------------
# 29. Atomic cancellation clock consistency
# --------------------------------------------------

def test_atomic_cancellation_does_not_read_clock(
    connection, atomic_cancellation_context, monkeypatch,
):
    metadata = atomic_cancellation_context

    def unexpected_clock():
        pytest.fail("Persistence must not read the lifecycle clock.")

    monkeypatch.setattr(cancellation_repository, "lifecycle_now", unexpected_clock, raising=False)
    result = persist_request_cancellation(metadata, connection=connection)
    assert result == metadata
    assert get_request_cancellation(metadata.requestId, connection=connection) == metadata.model_dump()
    assert connection.in_transaction is True


def test_atomic_cancellation_connection_remains_open(
    connection,
    atomic_cancellation_context,
):

    persist_request_cancellation(
        atomic_cancellation_context,
        connection=connection,
    )

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

    assert connection.in_transaction is True

# --------------------------------------------------
# 30. Cancellation persistence snapshot helper
# --------------------------------------------------

def cancellation_persistence_snapshot(
    connection,
    request_id,
):

    return {
        "request": get_request(
            request_id,
            connection=connection,
        ),
        "challenge": get_challenge_for_request(
            request_id,
            connection=connection,
        ),
        "metadata": get_request_cancellation(
            request_id,
            connection=connection,
        ),
    }

# --------------------------------------------------
# 31. Atomic cancellation input validation
# --------------------------------------------------

def test_atomic_cancellation_requires_transaction(
    connection,
    atomic_cancellation_metadata,
):

    assert connection.in_transaction is False

    with pytest.raises(
        RuntimeError,
        match="An active caller transaction is required",
    ):

        persist_request_cancellation(
            atomic_cancellation_metadata,
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_metadata",
    [
        None,
        {},
        [],
        "",
        123,
        True,
    ],
)
def test_atomic_cancellation_invalid_model_type(
    connection,
    atomic_cancellation_context,
    invalid_metadata,
):

    request_id = atomic_cancellation_context.requestId

    original = cancellation_persistence_snapshot(
        connection,
        request_id,
    )

    with pytest.raises(
        TypeError,
        match="A RequestCancellation model is required",
    ):

        persist_request_cancellation(
            invalid_metadata,
            connection=connection,
        )

    assert cancellation_persistence_snapshot(
        connection,
        request_id,
    ) == original

# --------------------------------------------------
# 32. Missing lifecycle records
# --------------------------------------------------

def test_atomic_cancellation_missing_request(
    connection,
    atomic_cancellation_context,
):

    metadata = RequestCancellation.model_validate({
        **atomic_cancellation_context.model_dump(),
        "requestId": (
            "req_650e8400-e29b-41d4-a716-446655440000"
        ),
    })

    original = cancellation_persistence_snapshot(
        connection,
        atomic_cancellation_context.requestId,
    )

    with pytest.raises(
        CancellationPersistenceError,
        match="Associated request does not exist",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert cancellation_persistence_snapshot(
        connection,
        atomic_cancellation_context.requestId,
    ) == original


def test_atomic_cancellation_missing_challenge(
    connection,
    persisted_request,
    cancellation_data,
):

    connection.execute("BEGIN IMMEDIATE")

    initialize_challenge_tables(connection)

    connection.execute(
        """
        UPDATE requests
        SET status = 'delivered'
        WHERE requestId = ?
        """,
        (persisted_request.requestId,),
    )

    metadata = RequestCancellation.model_validate(
        cancellation_data
    )

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    with pytest.raises(
        CancellationPersistenceError,
        match="Associated challenge does not exist",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 33. Invalid atomic cancellation lifecycle states
# --------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [
        "created",
        "confirmed",
        "rejected",
        "expired",
        "cancelled",
    ],
)
def test_atomic_cancellation_invalid_request_status(
    connection,
    atomic_cancellation_context,
    status,
):

    metadata = atomic_cancellation_context

    connection.execute(
        """
        UPDATE requests
        SET status = ?
        WHERE requestId = ?
        """,
        (status, metadata.requestId),
    )

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    with pytest.raises(
        CancellationPersistenceError,
        match="Request must have delivered status",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original


@pytest.mark.parametrize(
    "state",
    [
        "used",
        "expired",
        "cancelled",
    ],
)
def test_atomic_cancellation_invalid_challenge_state(
    connection,
    atomic_cancellation_context,
    state,
):

    metadata = atomic_cancellation_context

    connection.execute(
        """
        UPDATE challenges
        SET state = ?
        WHERE requestId = ?
        """,
        (state, metadata.requestId),
    )

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    with pytest.raises(
        CancellationPersistenceError,
        match="Challenge must have issued state",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 34. Cancellation binding and duplicate protection
# --------------------------------------------------

@pytest.mark.parametrize(
    "cancelled_by",
    [
        "mum",
        "unknown_user",
    ],
)
def test_atomic_cancellation_requester_mismatch(
    connection,
    atomic_cancellation_context,
    cancelled_by,
):

    metadata = RequestCancellation.model_validate({
        **atomic_cancellation_context.model_dump(),
        "cancelledBy": cancelled_by,
    })

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    with pytest.raises(
        CancellationPersistenceError,
        match="Cancellation requester binding mismatch",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original


def test_atomic_cancellation_existing_metadata(
    connection,
    atomic_cancellation_context,
):

    metadata = atomic_cancellation_context

    insert_request_cancellation(
        metadata,
        connection=connection,
    )

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    with pytest.raises(
        CancellationPersistenceError,
        match="Cancellation metadata already exists",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 35. Authoritative cancellation timestamp preservation
# --------------------------------------------------

@pytest.mark.parametrize(
    "later_server_time",
    [
        "2026-11-23T12:03:01Z",
        "2026-11-23T12:05:00Z",
        "2026-11-23T12:09:59Z",
        "2026-11-23T12:10:00Z",
    ],
)
def test_atomic_cancellation_preserves_captured_timestamp(
    connection, atomic_cancellation_context, monkeypatch, later_server_time,
):
    metadata = atomic_cancellation_context
    clock_calls = []

    def later_clock():
        clock_calls.append(True)
        return later_server_time

    monkeypatch.setattr(cancellation_repository, "lifecycle_now", later_clock, raising=False)
    result = persist_request_cancellation(metadata, connection=connection)
    assert result == metadata
    assert result.cancelledAt == metadata.cancelledAt
    final = cancellation_persistence_snapshot(connection, metadata.requestId)
    assert final["request"]["status"] == "cancelled"
    assert final["challenge"]["state"] == "cancelled"
    assert final["metadata"] == metadata.model_dump()
    assert clock_calls == []
    assert connection.in_transaction is True

# --------------------------------------------------
# 36. Atomic cancellation timing boundaries
# --------------------------------------------------

@pytest.mark.parametrize(
    "server_time,expected",
    [
        ("2026-11-23T11:59:59Z", False),
        ("2026-11-23T12:00:00Z", True),
        ("2026-11-23T12:00:01Z", True),
        ("2026-11-23T12:05:00Z", True),
        ("2026-11-23T12:09:59Z", True),
        ("2026-11-23T12:10:00Z", False),
        ("2026-11-23T12:10:01Z", False),
        ("2026-11-23T13:00:00Z", False),
    ],
)
def test_atomic_cancellation_lifetime_boundaries(
    connection,
    atomic_cancellation_context,
    server_time,
    expected,
):

    metadata = RequestCancellation.model_validate({
        **atomic_cancellation_context.model_dump(),
        "cancelledAt": server_time,
    })

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    if expected:

        result = persist_request_cancellation(
            metadata,
            connection=connection,
        )

        assert result == metadata

        final = cancellation_persistence_snapshot(
            connection,
            metadata.requestId,
        )

        assert final["request"] == {
            **original["request"],
            "status": "cancelled",
        }

        assert final["challenge"] == {
            **original["challenge"],
            "state": "cancelled",
        }

        assert final["metadata"] == metadata.model_dump()

    else:

        with pytest.raises(
            CancellationPersistenceError,
            match="Cancellation is outside the valid",
        ):

            persist_request_cancellation(
                metadata,
                connection=connection,
            )

        assert cancellation_persistence_snapshot(
            connection,
            metadata.requestId,
        ) == original

# --------------------------------------------------
# 37. Atomic cancellation metadata insertion failure
# --------------------------------------------------

def test_atomic_cancellation_metadata_insertion_failure(
    connection,
    atomic_cancellation_context,
    monkeypatch,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    def failed_insert(*args, **kwargs):

        raise sqlite3.IntegrityError(
            "Simulated metadata insertion failure"
        )

    monkeypatch.setattr(
        cancellation_repository,
        "insert_request_cancellation",
        failed_insert,
    )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Simulated metadata insertion failure",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert connection.in_transaction is True

    connection.rollback()

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 38. Atomic cancellation challenge transition failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "failure_mode",
    ["false", "exception"],
)
def test_atomic_cancellation_challenge_failure(
    connection,
    atomic_cancellation_context,
    monkeypatch,
    failure_mode,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    def failed_challenge_transition(*args, **kwargs):

        assert get_request_cancellation(
            metadata.requestId,
            connection=connection,
        ) == metadata.model_dump()

        if failure_mode == "exception":

            raise sqlite3.OperationalError(
                "Simulated challenge transition failure"
            )

        return False

    monkeypatch.setattr(
        cancellation_repository,
        "_cancel_challenge",
        failed_challenge_transition,
    )

    expected_error = (
        sqlite3.OperationalError
        if failure_mode == "exception"
        else CancellationPersistenceError
    )

    with pytest.raises(expected_error):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    partial = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    assert partial["metadata"] == metadata.model_dump()

    assert partial["request"] == original["request"]

    assert partial["challenge"] == original["challenge"]

    assert connection.in_transaction is True

    connection.rollback()

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 39. Atomic cancellation request transition failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "failure_mode",
    ["false", "exception"],
)
def test_atomic_cancellation_request_failure(
    connection,
    atomic_cancellation_context,
    monkeypatch,
    failure_mode,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    def failed_request_transition(*args, **kwargs):

        assert get_request_cancellation(
            metadata.requestId,
            connection=connection,
        ) == metadata.model_dump()

        assert get_challenge_for_request(
            metadata.requestId,
            connection=connection,
        )["state"] == "cancelled"

        if failure_mode == "exception":

            raise sqlite3.OperationalError(
                "Simulated request transition failure"
            )

        return False

    monkeypatch.setattr(
        cancellation_repository,
        "_cancel_request",
        failed_request_transition,
    )

    expected_error = (
        sqlite3.OperationalError
        if failure_mode == "exception"
        else CancellationPersistenceError
    )

    with pytest.raises(expected_error):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    partial = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    assert partial["metadata"] == metadata.model_dump()

    assert partial["challenge"]["state"] == "cancelled"

    assert partial["request"] == original["request"]

    assert connection.in_transaction is True

    connection.rollback()

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 40. Failures after successful database mutations
# --------------------------------------------------

@pytest.mark.parametrize(
    "operation",
    [
        "insert_request_cancellation",
        "_cancel_challenge",
        "_cancel_request",
    ],
)
def test_atomic_cancellation_failure_after_mutation(
    connection,
    atomic_cancellation_context,
    monkeypatch,
    operation,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    original_operation = getattr(
        cancellation_repository,
        operation,
    )

    def mutate_then_fail(*args, **kwargs):

        result = original_operation(
            *args,
            **kwargs,
        )

        assert result is not False

        raise RuntimeError(
            "Simulated failure after database mutation"
        )

    monkeypatch.setattr(
        cancellation_repository,
        operation,
        mutate_then_fail,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated failure after database mutation",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    partial = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    assert partial != original

    assert connection.in_transaction is True

    connection.rollback()

    assert connection.in_transaction is False

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

# --------------------------------------------------
# 41. Cancellation retry after transaction rollback
# --------------------------------------------------

def test_atomic_cancellation_retry_after_rollback(
    connection,
    atomic_cancellation_context,
    monkeypatch,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    with monkeypatch.context() as patch:

        patch.setattr(
            cancellation_repository,
            "_cancel_request",
            lambda *args, **kwargs: False,
        )

        with pytest.raises(
            CancellationPersistenceError,
            match="Request cancellation transition failed",
        ):

            persist_request_cancellation(
                metadata,
                connection=connection,
            )

        connection.rollback()

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

    connection.execute("BEGIN IMMEDIATE")

    result = persist_request_cancellation(
        metadata,
        connection=connection,
    )

    assert result == metadata

    connection.commit()

    final = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    assert final["request"] == {
        **original["request"],
        "status": "cancelled",
    }

    assert final["challenge"] == {
        **original["challenge"],
        "state": "cancelled",
    }

    assert final["metadata"] == metadata.model_dump()

    count = connection.execute(
        """
        SELECT COUNT(*)
        FROM request_cancellations
        WHERE requestId = ?
        """,
        (metadata.requestId,),
    ).fetchone()[0]

    assert count == 1

# --------------------------------------------------
# 42. Final cancellation integrity verification
# --------------------------------------------------

@pytest.mark.parametrize(
    "lookup,field,invalid_value,error_message",
    [
        (
            "get_request",
            "status",
            "delivered",
            "Final request state is inconsistent",
        ),
        (
            "get_request",
            "requestHash",
            "0" * 64,
            "Final request state is inconsistent",
        ),
        (
            "get_challenge_for_request",
            "state",
            "issued",
            "Final challenge state is inconsistent",
        ),
        (
            "get_challenge_for_request",
            "challengeCommitment",
            "0" * 64,
            "Final challenge state is inconsistent",
        ),
        (
            "get_request_cancellation",
            "cancelledAt",
            "2026-11-23T12:04:00Z",
            "Final cancellation metadata is inconsistent",
        ),
        (
            "get_request_cancellation",
            "cancellationPolicyDecisionId",
            "incorrect_policy_decision",
            "Final cancellation metadata is inconsistent",
        ),
    ],
)
def test_atomic_cancellation_final_integrity_mismatch(
    connection,
    atomic_cancellation_context,
    monkeypatch,
    lookup,
    field,
    invalid_value,
    error_message,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    original_lookup = getattr(
        cancellation_repository,
        lookup,
    )

    lookup_calls = []

    def inconsistent_lookup(*args, **kwargs):

        result = original_lookup(
            *args,
            **kwargs,
        )

        lookup_calls.append(True)

        if len(lookup_calls) == 2:

            return {
                **result,
                field: invalid_value,
            }

        return result

    monkeypatch.setattr(
        cancellation_repository,
        lookup,
        inconsistent_lookup,
    )

    with pytest.raises(
        CancellationPersistenceError,
        match=error_message,
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert len(lookup_calls) == 2

    assert connection.in_transaction is True

    connection.rollback()

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 43. Missing final cancellation records
# --------------------------------------------------

@pytest.mark.parametrize(
    "lookup,error_message",
    [
        (
            "get_request",
            "Final request state is inconsistent",
        ),
        (
            "get_challenge_for_request",
            "Final challenge state is inconsistent",
        ),
        (
            "get_request_cancellation",
            "Final cancellation metadata is inconsistent",
        ),
    ],
)
def test_atomic_cancellation_missing_final_record(
    connection,
    atomic_cancellation_context,
    monkeypatch,
    lookup,
    error_message,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    original_lookup = getattr(
        cancellation_repository,
        lookup,
    )

    lookup_calls = []

    def missing_final_lookup(*args, **kwargs):

        lookup_calls.append(True)

        if len(lookup_calls) == 2:

            return None

        return original_lookup(
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        cancellation_repository,
        lookup,
        missing_final_lookup,
    )

    with pytest.raises(
        CancellationPersistenceError,
        match=error_message,
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert connection.in_transaction is True

    connection.rollback()

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 44. Cancellation database retrieval failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "lookup",
    [
        "get_request",
        "get_challenge_for_request",
        "get_request_cancellation",
    ],
)
@pytest.mark.parametrize(
    "failure_call",
    [1, 2],
)
def test_atomic_cancellation_lookup_failure(
    connection,
    atomic_cancellation_context,
    monkeypatch,
    lookup,
    failure_call,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    original_lookup = getattr(
        cancellation_repository,
        lookup,
    )

    lookup_calls = []

    def failed_lookup(*args, **kwargs):

        lookup_calls.append(True)

        if len(lookup_calls) == failure_call:

            raise sqlite3.OperationalError(
                "Simulated cancellation lookup failure"
            )

        return original_lookup(
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        cancellation_repository,
        lookup,
        failed_lookup,
    )

    with pytest.raises(
        sqlite3.OperationalError,
        match="Simulated cancellation lookup failure",
    ):

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

    assert connection.in_transaction is True

    connection.rollback()

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

# --------------------------------------------------
# 45. Cancellation model revalidation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,invalid_value",
    [
        ("requestId", "invalid_request_id"),
        ("cancelledAt", "2026-02-30T12:03:00Z"),
        ("cancelledBy", "   "),
        ("cancellationPolicyDecisionId", ""),
    ],
)
def test_atomic_cancellation_revalidates_model(
    connection,
    atomic_cancellation_context,
    field,
    invalid_value,
):

    metadata = atomic_cancellation_context

    original = cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    )

    corrupted = metadata.model_copy(
        update={
            field: invalid_value,
        }
    )

    with pytest.raises(ValidationError):

        persist_request_cancellation(
            corrupted,
            connection=connection,
        )

    assert cancellation_persistence_snapshot(
        connection,
        metadata.requestId,
    ) == original

    assert connection.in_transaction is True

# --------------------------------------------------
# 46. Persistence independence from lifecycle clock
# --------------------------------------------------

def test_atomic_cancellation_does_not_depend_on_clock(
    connection, atomic_cancellation_context, monkeypatch,
):
    metadata = atomic_cancellation_context

    def unavailable_clock():
        raise RuntimeError("Lifecycle clock unavailable")

    monkeypatch.setattr(cancellation_repository, "lifecycle_now", unavailable_clock, raising=False)
    result = persist_request_cancellation(metadata, connection=connection)
    assert result == metadata
    final = cancellation_persistence_snapshot(connection, metadata.requestId)
    assert final["request"]["status"] == "cancelled"
    assert final["challenge"]["state"] == "cancelled"
    assert final["metadata"] == metadata.model_dump()
    assert connection.in_transaction is True
