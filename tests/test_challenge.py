"""
DeepProof - Challenge Generation and Persistence Tests

Owner: Person 2
Reference: Integration Specification v5.4
"""

import hashlib
import sqlite3

from uuid import uuid4

import pytest
from pydantic import ValidationError

from request_management.app.models.request import CanonicalRequest
from request_management.app.models.challenge import Challenge

from request_management.app.services.request_locking_service import (
    lock_request,
)

from request_management.app.services import challenge_service

from request_management.app.services.challenge_service import (
    build_challenge,
    generate_challenge_id,
    calculate_challenge_commitment,
    generate_challenge_commitment,
)

from request_management.app.repositories.request_repository import (
    initialize_request_tables,
    insert_request,
)

from request_management.app.repositories import challenge_repository

from request_management.app.repositories.challenge_repository import (
    CHALLENGE_COLUMNS,
    IMMUTABLE_CHALLENGE_COLUMNS,
    ChallengeBindingError,
    ChallengeRepositoryConfigurationError,
    configure_challenge_repository,
    initialize_challenge_tables,
    insert_challenge,
    get_challenge,
    get_challenge_for_request,
    get_challenge_commitment,
)

from request_management.app.models.request import RequestCancellation

from request_management.app.repositories.request_repository import (
    get_request,
    insert_request_cancellation,
    get_request_cancellation,
)

from request_management.app.repositories.challenge_repository import (
    _cancel_challenge,
)

# --------------------------------------------------
# 1. Fixtures
# --------------------------------------------------

@pytest.fixture
def canonical_data():

    return {
        "schemaVersion": "1.1",
        "requestId": (
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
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
def locked_request(canonical_data):

    return lock_request(
        CanonicalRequest.model_validate(
            canonical_data
        )
    )


@pytest.fixture
def challenge(locked_request):

    return build_challenge(locked_request)


@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("BEGIN IMMEDIATE")

    initialize_request_tables(conn)
    initialize_challenge_tables(conn)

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


@pytest.fixture
def persisted_challenge(
    connection,
    persisted_request,
    challenge,
):

    stored = insert_challenge(
        challenge,
        connection=connection,
    )

    connection.commit()

    return stored


@pytest.fixture(autouse=True)
def reset_repository_configuration(monkeypatch):

    monkeypatch.setattr(
        challenge_repository,
        "_read_connection_factory",
        None,
    )


# --------------------------------------------------
# 2. Challenge model tests
# --------------------------------------------------

def test_exact_challenge_fields(challenge):

    assert len(challenge.model_dump()) == 10

    assert set(challenge.model_dump()) == set(
        CHALLENGE_COLUMNS
    )


@pytest.mark.parametrize(
    "field",
    CHALLENGE_COLUMNS,
)
def test_all_challenge_fields_required(
    challenge,
    field,
):

    data = challenge.model_dump()

    del data[field]

    with pytest.raises(ValidationError):
        Challenge.model_validate(data)


@pytest.mark.parametrize(
    "field",
    CHALLENGE_COLUMNS,
)
def test_challenge_snapshot_is_frozen(
    challenge,
    field,
):

    with pytest.raises(ValidationError):
        setattr(challenge, field, None)


@pytest.mark.parametrize(
    "field,value",
    [
        ("schemaVersion", "2.0"),
        ("schemaVersion", 1),
        ("challengeId", "invalid"),
        ("challengeId", ""),
        ("requestId", "invalid"),
        ("requestHash", "A" * 64),
        ("requestHash", "a" * 63),
        ("requestHash", "g" * 64),
        ("requesterId", ""),
        ("requesterId", " "),
        ("expectedSenderId", ""),
        ("expectedSenderId", " "),
        ("expectedSenderId", "alex"),
        ("challengeCommitment", "A" * 64),
        ("challengeCommitment", "a" * 65),
        ("challengeCommitment", "g" * 64),
        ("state", "pending"),
        ("state", "ISSUED"),
        ("state", None),
        ("issuedAt", "invalid"),
        ("issuedAt", "2026-02-30T12:00:00Z"),
        ("issuedAt", "2026-11-23T12:00:00+00:00"),
        ("expiresAt", "2026-11-23T12:09:59Z"),
        ("expiresAt", "2026-11-23T12:10:01Z"),
        ("expiresAt", "2026-11-23T11:59:00Z"),
        ("expiresAt", "2026-11-23T12:00:00Z"),
        ("expiresAt", "2026-11-23T25:00:00Z"),
    ],
)
def test_invalid_challenge_fields(
    challenge,
    field,
    value,
):

    data = challenge.model_dump()

    data[field] = value

    with pytest.raises(ValidationError):
        Challenge.model_validate(data)


@pytest.mark.parametrize(
    "state",
    ["issued", "used", "expired", "cancelled"],
)
def test_valid_challenge_states(
    challenge,
    state,
):

    data = challenge.model_dump()

    data["state"] = state

    result = Challenge.model_validate(data)

    assert result.state == state


@pytest.mark.parametrize(
    "field,value",
    [
        ("challengeCode", "secret"),
        ("challengeCodeBytes", "secret"),
        ("policyVersion", 1),
        ("unexpectedField", True),
    ],
)
def test_extra_challenge_fields_rejected(
    challenge,
    field,
    value,
):

    data = challenge.model_dump()

    data[field] = value

    with pytest.raises(ValidationError):
        Challenge.model_validate(data)


# --------------------------------------------------
# 3. Challenge generation tests
# --------------------------------------------------

def test_generated_challenge_id_format():

    result = generate_challenge_id()

    assert result.startswith("ch_")
    assert len(result) == 39


def test_generated_challenge_ids_unique():

    ids = {
        generate_challenge_id()
        for _ in range(100)
    }

    assert len(ids) == 100


def test_challenge_initial_state(challenge):

    assert challenge.state == "issued"


def test_challenge_schema_version(challenge):

    assert challenge.schemaVersion == "1.0"


@pytest.mark.parametrize(
    "field",
    [
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
    ],
)
def test_challenge_request_binding(
    challenge,
    locked_request,
    field,
):

    assert getattr(challenge, field) == getattr(
        locked_request,
        field,
    )


def test_challenge_issuance_matches_request(
    challenge,
    locked_request,
):

    assert challenge.issuedAt == locked_request.createdAt


def test_challenge_expiry(challenge):

    assert challenge.expiresAt == (
        "2026-11-23T12:10:00Z"
    )


@pytest.mark.parametrize(
    "created_at,expected_expiry",
    [
        (
            "2026-11-23T12:55:00Z",
            "2026-11-23T13:05:00Z",
        ),
        (
            "2026-11-23T23:55:00Z",
            "2026-11-24T00:05:00Z",
        ),
        (
            "2026-11-30T23:55:00Z",
            "2026-12-01T00:05:00Z",
        ),
        (
            "2026-12-31T23:55:00Z",
            "2027-01-01T00:05:00Z",
        ),
        (
            "2028-02-28T23:55:00Z",
            "2028-02-29T00:05:00Z",
        ),
    ],
)
def test_expiry_calendar_boundaries(
    canonical_data,
    created_at,
    expected_expiry,
):

    canonical_data["createdAt"] = created_at

    locked = lock_request(
        CanonicalRequest.model_validate(
            canonical_data
        )
    )

    result = build_challenge(locked)

    assert result.expiresAt == expected_expiry


def test_generation_preserves_request(
    locked_request,
):

    original = locked_request.model_dump()

    build_challenge(locked_request)

    assert locked_request.model_dump() == original


def test_generation_rejects_inconsistent_hash(
    locked_request,
):

    modified = locked_request.model_copy(
        update={"amountMinor": 100}
    )

    with pytest.raises(ValueError):
        build_challenge(modified)


def test_generation_rejects_unlocked_request(
    canonical_data,
):

    canonical = CanonicalRequest.model_validate(
        canonical_data
    )

    with pytest.raises(TypeError):
        build_challenge(canonical)


@pytest.mark.parametrize(
    "invalid_request",
    [None, {}, [], 123, "request"],
)
def test_generation_rejects_invalid_type(
    invalid_request,
):

    with pytest.raises(TypeError):
        build_challenge(invalid_request)


# --------------------------------------------------
# 4. Commitment tests
# --------------------------------------------------

def test_commitment_reference_calculation():

    raw = bytes(range(16))

    expected = hashlib.sha256(
        b"DeepProof:challenge:v1:" + raw
    ).hexdigest()

    assert calculate_challenge_commitment(
        raw
    ) == expected


def test_commitment_uses_raw_bytes():

    raw = bytes(range(16))

    incorrect = hashlib.sha256(
        b"DeepProof:challenge:v1:"
        + raw.hex().encode("utf-8")
    ).hexdigest()

    assert calculate_challenge_commitment(
        raw
    ) != incorrect


def test_commitment_domain_separation():

    raw = bytes(range(16))

    assert calculate_challenge_commitment(
        raw
    ) != hashlib.sha256(raw).hexdigest()


def test_commitment_deterministic_for_same_input():

    raw = bytes(range(16))

    assert calculate_challenge_commitment(
        raw
    ) == calculate_challenge_commitment(raw)


@pytest.mark.parametrize(
    "length",
    [0, 1, 8, 15, 17, 32, 64],
)
def test_invalid_random_byte_length(length):

    with pytest.raises(ValueError):
        calculate_challenge_commitment(
            bytes(length)
        )


@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        "0123456789abcdef",
        123,
        [],
        bytearray(16),
    ],
)
def test_invalid_commitment_input_type(
    invalid_value,
):

    with pytest.raises(TypeError):
        calculate_challenge_commitment(
            invalid_value
        )


def test_secure_random_byte_count(monkeypatch):

    requested_lengths = []

    def fake_token_bytes(length):

        requested_lengths.append(length)

        return bytes(range(16))

    monkeypatch.setattr(
        challenge_service.secrets,
        "token_bytes",
        fake_token_bytes,
    )

    result = generate_challenge_commitment()

    assert requested_lengths == [16]

    assert result == calculate_challenge_commitment(
        bytes(range(16))
    )


def test_commitment_format():

    commitment = generate_challenge_commitment()

    assert len(commitment) == 64

    assert all(
        character in "0123456789abcdef"
        for character in commitment
    )


def test_generated_commitments_unique():

    commitments = {
        generate_challenge_commitment()
        for _ in range(100)
    }

    assert len(commitments) == 100


# --------------------------------------------------
# 5. Database schema tests
# --------------------------------------------------

def test_challenge_database_columns(connection):

    rows = connection.execute(
        "PRAGMA table_info(challenges)"
    ).fetchall()

    assert tuple(
        row["name"] for row in rows
    ) == CHALLENGE_COLUMNS


def test_immutable_challenge_column_count():

    assert len(IMMUTABLE_CHALLENGE_COLUMNS) == 9

    assert set(CHALLENGE_COLUMNS) - set(
        IMMUTABLE_CHALLENGE_COLUMNS
    ) == {"state"}


def test_challenge_primary_key(connection):

    rows = connection.execute(
        "PRAGMA table_info(challenges)"
    ).fetchall()

    assert [
        row["name"]
        for row in rows
        if row["pk"]
    ] == ["challengeId"]


def test_challenge_table_is_strict(connection):

    rows = connection.execute(
        "PRAGMA table_list"
    ).fetchall()

    table = next(
        row for row in rows
        if row["name"] == "challenges"
    )

    assert table["strict"] == 1


def test_challenge_foreign_key(connection):

    rows = connection.execute(
        "PRAGMA foreign_key_list(challenges)"
    ).fetchall()

    assert any(
        row["table"] == "requests"
        and row["from"] == "requestId"
        and row["to"] == "requestId"
        for row in rows
    )


def test_challenge_indexes(connection):

    rows = connection.execute(
        "PRAGMA index_list(challenges)"
    ).fetchall()

    indexes = {
        row["name"] for row in rows
    }

    assert {
        "idx_challenges_inbox",
        "idx_challenges_expiry",
    }.issubset(indexes)


def test_challenge_triggers(connection):

    rows = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'trigger'
          AND tbl_name = 'challenges'
        """
    ).fetchall()

    names = {
        row["name"] for row in rows
    }

    assert {
        "prevent_challenge_immutable_update",
        "prevent_challenge_delete",
        "prevent_challenge_replacement",
        "prevent_invalid_challenge_state_transition",
        "enforce_initial_challenge_state",
        "enforce_challenge_request_binding",
    }.issubset(names)


def test_repeated_initialization(connection):

    initialize_challenge_tables(connection)
    initialize_challenge_tables(connection)

    rows = connection.execute(
        "PRAGMA table_info(challenges)"
    ).fetchall()

    assert len(rows) == 10


def test_request_table_required():

    conn = sqlite3.connect(":memory:")

    try:

        with pytest.raises(sqlite3.OperationalError):
            initialize_challenge_tables(conn)

    finally:
        conn.close()


# --------------------------------------------------
# 6. Challenge insertion tests
# --------------------------------------------------

def test_insert_challenge(
    connection,
    persisted_request,
    challenge,
):

    result = insert_challenge(
        challenge,
        connection=connection,
    )

    assert result == challenge


def test_missing_request_rejected(
    connection,
    challenge,
):

    with pytest.raises(ChallengeBindingError):
        insert_challenge(
            challenge,
            connection=connection,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestHash", "0" * 64),
        ("requesterId", "kamal"),
        ("expectedSenderId", "dilini"),
        (
            "requestId",
            "req_650e8400-e29b-41d4-a716-446655440000",
        ),
    ],
)
def test_invalid_request_binding(
    connection,
    persisted_request,
    challenge,
    field,
    value,
):

    modified = challenge.model_copy(
        update={field: value}
    )

    with pytest.raises(ChallengeBindingError):
        insert_challenge(
            modified,
            connection=connection,
        )


def test_invalid_issuance_binding(
    connection,
    persisted_request,
    challenge,
):

    modified = challenge.model_copy(
        update={
            "issuedAt": "2026-11-23T12:01:00Z",
            "expiresAt": "2026-11-23T12:11:00Z",
        }
    )

    with pytest.raises(ChallengeBindingError):
        insert_challenge(
            modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "state",
    ["used", "expired", "cancelled"],
)
def test_new_challenge_must_be_issued(
    connection,
    persisted_request,
    challenge,
    state,
):

    modified = challenge.model_copy(
        update={"state": state}
    )

    with pytest.raises(ValueError):
        insert_challenge(
            modified,
            connection=connection,
        )


def test_duplicate_challenge_rejected(
    connection,
    persisted_challenge,
):

    with pytest.raises(sqlite3.IntegrityError):
        insert_challenge(
            persisted_challenge,
            connection=connection,
        )


def test_one_challenge_per_request(
    connection,
    persisted_challenge,
    locked_request,
):

    second = build_challenge(locked_request)

    with pytest.raises(sqlite3.IntegrityError):
        insert_challenge(
            second,
            connection=connection,
        )


@pytest.mark.parametrize(
    "duplicate_field",
    ["challengeId", "challengeCommitment"],
)
def test_unique_challenge_identifiers(
    connection,
    persisted_challenge,
    canonical_data,
    duplicate_field,
):

    canonical_data["requestId"] = (
        f"req_{uuid4()}"
    )

    second_request = lock_request(
        CanonicalRequest.model_validate(
            canonical_data
        )
    )

    insert_request(
        second_request,
        connection=connection,
    )

    second = build_challenge(second_request)

    modified = second.model_copy(
        update={
            duplicate_field: getattr(
                persisted_challenge,
                duplicate_field,
            )
        }
    )

    with pytest.raises(sqlite3.IntegrityError):
        insert_challenge(
            modified,
            connection=connection,
        )


@pytest.mark.parametrize(
    "invalid_challenge",
    [None, {}, [], 123, "challenge"],
)
def test_invalid_insertion_type(
    connection,
    invalid_challenge,
):

    with pytest.raises(TypeError):
        insert_challenge(
            invalid_challenge,
            connection=connection,
        )


def test_insert_revalidates_challenge(
    connection,
    persisted_request,
    challenge,
):

    modified = challenge.model_copy(
        update={"challengeCommitment": "invalid"}
    )

    with pytest.raises(ValidationError):
        insert_challenge(
            modified,
            connection=connection,
        )


# --------------------------------------------------
# 7. Challenge retrieval tests
# --------------------------------------------------

def test_retrieve_by_challenge_id(
    connection,
    persisted_challenge,
):

    result = get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    )

    assert result == (
        persisted_challenge.model_dump()
    )


def test_retrieve_by_request_id(
    connection,
    persisted_challenge,
):

    result = get_challenge_for_request(
        persisted_challenge.requestId,
        connection=connection,
    )

    assert result == (
        persisted_challenge.model_dump()
    )


def test_retrieve_commitment(
    connection,
    persisted_challenge,
):

    assert get_challenge_commitment(
        persisted_challenge.challengeId,
        connection=connection,
    ) == persisted_challenge.challengeCommitment


@pytest.mark.parametrize(
    "lookup",
    [
        get_challenge,
        get_challenge_for_request,
        get_challenge_commitment,
    ],
)
def test_missing_challenge_returns_none(
    connection,
    lookup,
):

    assert lookup(
        "missing",
        connection=connection,
    ) is None


@pytest.mark.parametrize(
    "lookup",
    [
        get_challenge,
        get_challenge_for_request,
        get_challenge_commitment,
    ],
)
@pytest.mark.parametrize(
    "invalid_id",
    [None, "", " ", 123, True, []],
)
def test_invalid_lookup_id(
    connection,
    lookup,
    invalid_id,
):

    with pytest.raises(ValueError):
        lookup(
            invalid_id,
            connection=connection,
        )


def test_tuple_row_retrieval(
    connection,
    persisted_challenge,
):

    connection.row_factory = None

    assert get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    ) == persisted_challenge.model_dump()


def test_retrieved_dictionary_is_independent(
    connection,
    persisted_challenge,
):

    result = get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    )

    result["state"] = "used"

    retrieved_again = get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    )

    assert retrieved_again["state"] == "issued"


def test_database_failure_propagates():

    conn = sqlite3.connect(":memory:")

    try:

        with pytest.raises(sqlite3.OperationalError):
            get_challenge(
                "ch_missing",
                connection=conn,
            )

    finally:
        conn.close()


def test_closed_connection_failure_propagates():

    conn = sqlite3.connect(":memory:")

    conn.close()

    with pytest.raises(sqlite3.ProgrammingError):
        get_challenge(
            "ch_missing",
            connection=conn,
        )


def test_corrupted_binding_detected(
    connection,
    persisted_challenge,
):

    # Controlled corruption of isolated test storage.

    connection.execute(
        """
        DROP TRIGGER
        prevent_challenge_immutable_update
        """
    )

    connection.execute(
        """
        UPDATE challenges
        SET requestHash = ?
        WHERE challengeId = ?
        """,
        (
            "0" * 64,
            persisted_challenge.challengeId,
        ),
    )

    with pytest.raises(ChallengeBindingError):
        get_challenge(
            persisted_challenge.challengeId,
            connection=connection,
        )


def test_corrupted_expiry_detected(
    connection,
    persisted_challenge,
):

    connection.execute(
        """
        DROP TRIGGER
        prevent_challenge_immutable_update
        """
    )

    connection.execute(
        """
        UPDATE challenges
        SET expiresAt = ?
        WHERE challengeId = ?
        """,
        (
            "2026-11-23T12:20:00Z",
            persisted_challenge.challengeId,
        ),
    )

    with pytest.raises(ValidationError):
        get_challenge(
            persisted_challenge.challengeId,
            connection=connection,
        )


# --------------------------------------------------
# 8. Immutable database fields
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("schemaVersion", "2.0"),
        (
            "challengeId",
            "ch_650e8400-e29b-41d4-a716-446655440000",
        ),
        (
            "requestId",
            "req_650e8400-e29b-41d4-a716-446655440000",
        ),
        ("requestHash", "0" * 64),
        ("requesterId", "kamal"),
        ("expectedSenderId", "dilini"),
        ("challengeCommitment", "0" * 64),
        ("issuedAt", "2026-11-23T12:01:00Z"),
        ("expiresAt", "2026-11-23T12:20:00Z"),
    ],
)
def test_immutable_challenge_fields(
    connection,
    persisted_challenge,
    field,
    value,
):

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Immutable challenge fields",
    ):

        connection.execute(
            f"""
            UPDATE challenges
            SET "{field}" = ?
            WHERE challengeId = ?
            """,
            (
                value,
                persisted_challenge.challengeId,
            ),
        )

    assert get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    ) == persisted_challenge.model_dump()


def test_challenge_deletion_rejected(
    connection,
    persisted_challenge,
):

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            """
            DELETE FROM challenges
            WHERE challengeId = ?
            """,
            (persisted_challenge.challengeId,),
        )


def test_unchanged_immutable_value_allowed(
    connection,
    persisted_challenge,
):

    connection.execute(
        """
        UPDATE challenges
        SET requestHash = requestHash
        WHERE challengeId = ?
        """,
        (persisted_challenge.challengeId,),
    )

    assert get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    ) == persisted_challenge.model_dump()


def test_challenge_replacement_rejected(
    connection,
    persisted_challenge,
):

    data = persisted_challenge.model_dump()

    data["challengeCommitment"] = "0" * 64

    columns = ", ".join(CHALLENGE_COLUMNS)

    placeholders = ", ".join(
        "?" for _ in CHALLENGE_COLUMNS
    )

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            f"""
            INSERT OR REPLACE INTO challenges
            ({columns})
            VALUES ({placeholders})
            """,
            tuple(
                data[column]
                for column in CHALLENGE_COLUMNS
            ),
        )


# --------------------------------------------------
# 9. Challenge state protection
# --------------------------------------------------

@pytest.mark.parametrize(
    "terminal_state",
    ["used", "expired", "cancelled"],
)
def test_valid_state_transition(
    connection,
    persisted_challenge,
    terminal_state,
):

    connection.execute(
        """
        UPDATE challenges
        SET state = ?
        WHERE challengeId = ?
        """,
        (
            terminal_state,
            persisted_challenge.challengeId,
        ),
    )

    result = get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    )

    expected = persisted_challenge.model_dump()

    expected["state"] = terminal_state

    assert result == expected


@pytest.mark.parametrize(
    "initial_state,new_state",
    [
        ("used", "issued"),
        ("used", "expired"),
        ("used", "cancelled"),
        ("expired", "issued"),
        ("expired", "used"),
        ("expired", "cancelled"),
        ("cancelled", "issued"),
        ("cancelled", "used"),
        ("cancelled", "expired"),
    ],
)
def test_terminal_state_cannot_change(
    connection,
    persisted_challenge,
    initial_state,
    new_state,
):

    connection.execute(
        """
        UPDATE challenges
        SET state = ?
        WHERE challengeId = ?
        """,
        (
            initial_state,
            persisted_challenge.challengeId,
        ),
    )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Invalid challenge state transition",
    ):

        connection.execute(
            """
            UPDATE challenges
            SET state = ?
            WHERE challengeId = ?
            """,
            (
                new_state,
                persisted_challenge.challengeId,
            ),
        )

    expected = persisted_challenge.model_dump()

    expected["state"] = initial_state

    assert get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    ) == expected


@pytest.mark.parametrize(
    "state",
    ["invalid", "", None, "ISSUED"],
)
def test_invalid_database_state(
    connection,
    persisted_challenge,
    state,
):

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
            """
            UPDATE challenges
            SET state = ?
            WHERE challengeId = ?
            """,
            (
                state,
                persisted_challenge.challengeId,
            ),
        )


# --------------------------------------------------
# 10. Direct SQL binding constraints
# --------------------------------------------------

def raw_insert(connection, data):

    columns = ", ".join(CHALLENGE_COLUMNS)

    placeholders = ", ".join(
        "?" for _ in CHALLENGE_COLUMNS
    )

    connection.execute(
        f"""
        INSERT INTO challenges ({columns})
        VALUES ({placeholders})
        """,
        tuple(
            data[column]
            for column in CHALLENGE_COLUMNS
        ),
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestHash", "0" * 64),
        ("requesterId", "kamal"),
        ("expectedSenderId", "dilini"),
        ("issuedAt", "2026-11-23T12:01:00Z"),
        ("schemaVersion", "2.0"),
        ("challengeCommitment", "A" * 64),
        ("challengeCommitment", "a" * 63),
        ("challengeCommitment", "g" * 64),
        ("state", "used"),
        ("state", "expired"),
        ("state", "cancelled"),
        ("state", "invalid"),
        ("expiresAt", "2026-11-23T11:00:00Z"),
        ("challengeId", None),
        ("requestId", None),
        ("issuedAt", None),
        ("expiresAt", None),
    ],
)
def test_invalid_direct_sql_insertion(
    connection,
    persisted_request,
    challenge,
    field,
    value,
):

    data = challenge.model_dump()

    data[field] = value

    with pytest.raises(sqlite3.IntegrityError):
        raw_insert(connection, data)


def test_direct_sql_missing_request_rejected(
    connection,
    challenge,
):

    with pytest.raises(sqlite3.IntegrityError):
        raw_insert(
            connection,
            challenge.model_dump(),
        )


# --------------------------------------------------
# 11. Transaction ownership
# --------------------------------------------------

def test_challenge_insertion_does_not_commit(
    connection,
    persisted_request,
    challenge,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_challenge(
        challenge,
        connection=connection,
    )

    assert connection.in_transaction is True

    connection.rollback()

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    ) is None


def test_request_and_challenge_atomic_rollback(
    connection,
    locked_request,
    challenge,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_request(
        locked_request,
        connection=connection,
    )

    insert_challenge(
        challenge,
        connection=connection,
    )

    connection.rollback()

    assert connection.execute(
        "SELECT COUNT(*) FROM requests"
    ).fetchone()[0] == 0

    assert connection.execute(
        "SELECT COUNT(*) FROM challenges"
    ).fetchone()[0] == 0


def test_request_and_challenge_atomic_commit(
    connection,
    locked_request,
    challenge,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_request(
        locked_request,
        connection=connection,
    )

    insert_challenge(
        challenge,
        connection=connection,
    )

    connection.commit()

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    ) is not None


def test_retrieval_does_not_commit(
    connection,
    persisted_request,
    challenge,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_challenge(
        challenge,
        connection=connection,
    )

    get_challenge(
        challenge.challengeId,
        connection=connection,
    )

    assert connection.in_transaction is True

    connection.rollback()

    assert get_challenge(
        challenge.challengeId,
        connection=connection,
    ) is None


def test_supplied_connection_remains_open(
    connection,
    persisted_challenge,
):

    get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    )

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1


def test_initialization_does_not_commit():

    conn = sqlite3.connect(":memory:")

    try:

        conn.execute("BEGIN IMMEDIATE")

        initialize_request_tables(conn)
        initialize_challenge_tables(conn)

        assert conn.in_transaction is True

        conn.rollback()

        tables = conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name IN ('requests', 'challenges')
            """
        ).fetchall()

        assert len(tables) == 0

    finally:
        conn.close()


# --------------------------------------------------
# 12. Standalone retrieval configuration
# --------------------------------------------------

@pytest.mark.parametrize(
    "lookup",
    [
        get_challenge,
        get_challenge_for_request,
        get_challenge_commitment,
    ],
)
def test_unconfigured_read_factory(lookup):

    with pytest.raises(
        ChallengeRepositoryConfigurationError
    ):
        lookup("missing")


@pytest.mark.parametrize(
    "invalid_factory",
    [None, 123, "factory", {}],
)
def test_invalid_connection_factory(
    invalid_factory,
):

    with pytest.raises(TypeError):
        configure_challenge_repository(
            invalid_factory
        )


def test_supplied_connection_bypasses_factory(
    connection,
    persisted_challenge,
):

    def unexpected_factory():

        raise AssertionError(
            "Factory must not be called."
        )

    configure_challenge_repository(
        unexpected_factory
    )

    assert get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    ) is not None


def test_owned_connection_closed(
    tmp_path,
    locked_request,
    challenge,
):

    db_path = tmp_path / "challenges.sqlite3"

    conn = sqlite3.connect(db_path)

    try:

        conn.execute("PRAGMA foreign_keys = ON")

        initialize_request_tables(conn)
        initialize_challenge_tables(conn)

        insert_request(
            locked_request,
            connection=conn,
        )

        insert_challenge(
            challenge,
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

    configure_challenge_repository(
        connection_factory
    )

    assert get_challenge(
        challenge.challengeId
    ) == challenge.model_dump()

    assert get_challenge_for_request(
        challenge.requestId
    ) == challenge.model_dump()

    assert get_challenge_commitment(
        challenge.challengeId
    ) == challenge.challengeCommitment

    assert len(opened_connections) == 3

    for owned in opened_connections:

        with pytest.raises(sqlite3.ProgrammingError):
            owned.execute("SELECT 1")


def test_owned_connection_closed_after_failure():

    opened_connections = []

    def connection_factory():

        conn = sqlite3.connect(":memory:")

        opened_connections.append(conn)

        return conn

    configure_challenge_repository(
        connection_factory
    )

    with pytest.raises(sqlite3.OperationalError):
        get_challenge("missing")

    with pytest.raises(sqlite3.ProgrammingError):
        opened_connections[0].execute("SELECT 1")


def test_connection_factory_failure_propagates():

    def connection_factory():

        raise sqlite3.OperationalError(
            "Database unavailable"
        )

    configure_challenge_repository(
        connection_factory
    )

    with pytest.raises(sqlite3.OperationalError):
        get_challenge("missing")


# --------------------------------------------------
# 13. Cancellation database persistence
# --------------------------------------------------

def test_cancelled_challenge_commit(
    connection,
    persisted_challenge,
):

    connection.execute("BEGIN IMMEDIATE")

    connection.execute(
        """
        UPDATE challenges
        SET state = 'cancelled'
        WHERE challengeId = ?
        """,
        (persisted_challenge.challengeId,),
    )

    connection.commit()

    expected = persisted_challenge.model_dump()

    expected["state"] = "cancelled"

    assert get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    ) == expected

    assert get_challenge_for_request(
        persisted_challenge.requestId,
        connection=connection,
    ) == expected

    assert get_challenge_commitment(
        persisted_challenge.challengeId,
        connection=connection,
    ) == persisted_challenge.challengeCommitment


def test_cancelled_challenge_rollback(
    connection,
    persisted_challenge,
):

    connection.execute("BEGIN IMMEDIATE")

    connection.execute(
        """
        UPDATE challenges
        SET state = 'cancelled'
        WHERE challengeId = ?
        """,
        (persisted_challenge.challengeId,),
    )

    assert get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    )["state"] == "cancelled"

    assert connection.in_transaction is True

    connection.rollback()

    assert get_challenge(
        persisted_challenge.challengeId,
        connection=connection,
    ) == persisted_challenge.model_dump()

# --------------------------------------------------
# 14. Challenge cancellation fixtures
# --------------------------------------------------

@pytest.fixture
def delivered_challenge(
    connection,
    persisted_challenge,
):

    connection.execute(
        """
        UPDATE requests
        SET status = 'delivered'
        WHERE requestId = ?
        """,
        (persisted_challenge.requestId,),
    )

    connection.commit()

    return persisted_challenge


@pytest.fixture
def challenge_cancellation_metadata(
    delivered_challenge,
):

    return RequestCancellation(
        requestId=delivered_challenge.requestId,
        cancelledAt="2026-11-23T12:03:00Z",
        cancelledBy=delivered_challenge.requesterId,
        cancellationPolicyDecisionId="policy_cancel_001",
    )


@pytest.fixture
def prepared_cancellation(
    connection,
    challenge_cancellation_metadata,
):

    connection.execute("BEGIN IMMEDIATE")

    insert_request_cancellation(
        challenge_cancellation_metadata,
        connection=connection,
    )

    return challenge_cancellation_metadata

# --------------------------------------------------
# 15. Successful challenge cancellation
# --------------------------------------------------

def test_cancel_issued_challenge(
    connection,
    delivered_challenge,
    prepared_cancellation,
):

    result = _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=prepared_cancellation.cancelledAt,
        connection=connection,
    )

    assert result is True

    expected = delivered_challenge.model_dump()

    expected["state"] = "cancelled"

    assert get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    ) == expected

    assert connection.in_transaction is True


def test_challenge_cancellation_preserves_request(
    connection,
    delivered_challenge,
    prepared_cancellation,
):

    original = get_request(
        delivered_challenge.requestId,
        connection=connection,
    )

    assert _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=prepared_cancellation.cancelledAt,
        connection=connection,
    ) is True

    assert get_request(
        delivered_challenge.requestId,
        connection=connection,
    ) == original


def test_challenge_cancellation_preserves_metadata(
    connection,
    delivered_challenge,
    prepared_cancellation,
):

    assert _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=prepared_cancellation.cancelledAt,
        connection=connection,
    ) is True

    assert get_request_cancellation(
        delivered_challenge.requestId,
        connection=connection,
    ) == prepared_cancellation.model_dump()

# --------------------------------------------------
# 16. Invalid cancellation lifecycle states
# --------------------------------------------------

@pytest.mark.parametrize(
    "state",
    ["used", "expired", "cancelled"],
)
def test_terminal_challenge_cannot_be_cancelled(
    connection,
    delivered_challenge,
    prepared_cancellation,
    state,
):

    connection.execute(
        """
        UPDATE challenges
        SET state = ?
        WHERE challengeId = ?
        """,
        (state, delivered_challenge.challengeId),
    )

    original = get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    )

    assert _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=prepared_cancellation.cancelledAt,
        connection=connection,
    ) is False

    assert get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    ) == original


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
def test_invalid_request_status_blocks_cancellation(
    connection,
    delivered_challenge,
    prepared_cancellation,
    status,
):

    connection.execute(
        """
        UPDATE requests
        SET status = ?
        WHERE requestId = ?
        """,
        (status, delivered_challenge.requestId),
    )

    assert _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=prepared_cancellation.cancelledAt,
        connection=connection,
    ) is False

    assert get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    ) == delivered_challenge.model_dump()


def test_missing_challenge_cancellation(
    connection,
    prepared_cancellation,
):

    assert _cancel_challenge(
        challenge_id=(
            "ch_650e8400-e29b-41d4-a716-446655440000"
        ),
        cancelled_at=prepared_cancellation.cancelledAt,
        connection=connection,
    ) is False

# --------------------------------------------------
# 17. Cancellation metadata requirements
# --------------------------------------------------

def test_challenge_cancellation_requires_metadata(
    connection,
    delivered_challenge,
):

    connection.execute("BEGIN IMMEDIATE")

    assert _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at="2026-11-23T12:03:00Z",
        connection=connection,
    ) is False

    assert get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    ) == delivered_challenge.model_dump()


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
def test_cancellation_timestamp_must_match_metadata(
    connection,
    delivered_challenge,
    prepared_cancellation,
    cancelled_at,
):

    assert _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=cancelled_at,
        connection=connection,
    ) is False

    assert get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    ) == delivered_challenge.model_dump()

# --------------------------------------------------
# 18. Cancellation timing boundaries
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
def test_challenge_cancellation_time_boundaries(
    connection,
    delivered_challenge,
    challenge_cancellation_metadata,
    cancelled_at,
    expected,
):

    metadata = RequestCancellation.model_validate({
        **challenge_cancellation_metadata.model_dump(),
        "cancelledAt": cancelled_at,
    })

    connection.execute("BEGIN IMMEDIATE")

    insert_request_cancellation(
        metadata,
        connection=connection,
    )

    result = _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=cancelled_at,
        connection=connection,
    )

    assert result is expected

    challenge = get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    )

    assert challenge["state"] == (
        "cancelled" if expected else "issued"
    )

# --------------------------------------------------
# 19. Cancellation transaction ownership
# --------------------------------------------------

def test_challenge_cancellation_requires_transaction(
    connection,
    delivered_challenge,
):

    assert connection.in_transaction is False

    with pytest.raises(
        RuntimeError,
        match="An active caller transaction is required",
    ):

        _cancel_challenge(
            challenge_id=delivered_challenge.challengeId,
            cancelled_at="2026-11-23T12:03:00Z",
            connection=connection,
        )


def test_challenge_cancellation_transaction_rollback(
    connection,
    delivered_challenge,
    prepared_cancellation,
):

    assert _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=prepared_cancellation.cancelledAt,
        connection=connection,
    ) is True

    assert connection.in_transaction is True

    connection.rollback()

    assert get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    ) == delivered_challenge.model_dump()

    assert get_request_cancellation(
        delivered_challenge.requestId,
        connection=connection,
    ) is None

    assert get_request(
        delivered_challenge.requestId,
        connection=connection,
    )["status"] == "delivered"


def test_repeated_challenge_cancellation_refused(
    connection,
    delivered_challenge,
    prepared_cancellation,
):

    arguments = {
        "challenge_id": delivered_challenge.challengeId,
        "cancelled_at": prepared_cancellation.cancelledAt,
        "connection": connection,
    }

    assert _cancel_challenge(**arguments) is True

    assert _cancel_challenge(**arguments) is False

    assert get_challenge(
        delivered_challenge.challengeId,
        connection=connection,
    )["state"] == "cancelled"


def test_challenge_cancellation_connection_remains_open(
    connection,
    delivered_challenge,
    prepared_cancellation,
):

    assert _cancel_challenge(
        challenge_id=delivered_challenge.challengeId,
        cancelled_at=prepared_cancellation.cancelledAt,
        connection=connection,
    ) is True

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

    assert connection.in_transaction is True

# Person 2 authoritative context contract regression tests.
from request_management.app.services.request_context_service import AuthoritativeRequestContextService


def test_authoritative_context_exact_contract(connection, persisted_request, persisted_challenge):
    connection.execute("BEGIN")
    request = get_request(persisted_challenge.requestId, connection=connection)
    context = AuthoritativeRequestContextService().get_request_context(persisted_challenge.requestId, connection)
    assert context == {
        **{key: request[key] for key in ("circleId", "requestId", "requestHash", "requesterId", "expectedSenderId", "policyVersion", "createdAt", "earlyCorroborationRequestedAt")},
        **{key: getattr(persisted_challenge, key) for key in ("challengeId", "challengeCommitment", "expiresAt")},
    }
    assert connection.in_transaction
    connection.rollback()


def test_authoritative_context_missing_request(connection):
    connection.execute("BEGIN")
    assert AuthoritativeRequestContextService().get_request_context("missing", connection) is None
    assert connection.in_transaction


def test_authoritative_context_missing_challenge(connection, persisted_request):
    from request_management.app.repositories.request_repository import RequestIntegrityError
    connection.execute("BEGIN")
    with pytest.raises(RequestIntegrityError, match="CHALLENGE_NOT_FOUND"):
        AuthoritativeRequestContextService().get_request_context(persisted_request.requestId, connection)
    assert connection.in_transaction


def test_authoritative_context_requires_transaction(connection):
    with pytest.raises(ValueError, match="active caller transaction"):
        AuthoritativeRequestContextService().get_request_context("missing", connection)


def test_authoritative_context_propagates_database_error(connection):
    connection.execute("BEGIN")
    connection.set_authorizer(lambda *args: sqlite3.SQLITE_DENY)
    try:
        with pytest.raises(sqlite3.DatabaseError):
            AuthoritativeRequestContextService().get_request_context("missing", connection)
    finally:
        connection.set_authorizer(None)
    assert connection.in_transaction
