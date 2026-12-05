
"""Regression tests for accepted corroboration storage."""

import sqlite3

import pytest

from app import database
from app.corroboration_store import (
    DuplicateCorroborationError,
    initialize_corroboration_storage,
    save_accepted_corroboration,
    has_accepted_corroboration,
    get_verified_corroborations,
    get_accepted_corroborator_ids,
)


CREATED_AT = "2026-11-26T10:00:00Z"
SIGNED_AT = "2026-11-26T10:05:00Z"
RECEIVED_AT = "2026-11-26T10:05:01Z"
ACCEPTED_AT = "2026-11-26T10:05:02Z"
EXPIRES_AT = "2026-11-26T10:10:00Z"

REQUEST_ID = "req_550e8400-e29b-41d4-a716-446655440000"

DILINI = "member_perera_dilini"
KAMAL = "member_perera_kamal"


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    """Use a temporary database without touching deepproof.db."""

    test_db = tmp_path / "corroboration-test.db"

    monkeypatch.setattr(database, "DATABASE_PATH", test_db)

    database.initialize_database()

    with database.transaction() as conn:

        # Minimal request dependency for storage tests only.
        conn.execute("""
            CREATE TABLE requests (
                requestId TEXT PRIMARY KEY NOT NULL
            )
        """)

        conn.execute(
            "INSERT INTO requests (requestId) VALUES (?)",
            (REQUEST_ID,),
        )

        conn.executemany("""
            INSERT INTO users (id, name, role, created_at)
            VALUES (?, ?, ?, ?)
        """, [
            ("alex", "Alex", "MEMBER", CREATED_AT),
            ("dilini", "Dilini", "MEMBER", CREATED_AT),
            ("kamal", "Kamal", "MEMBER", CREATED_AT),
        ])

        conn.execute("""
            INSERT INTO circles (
                id, name, created_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            "circle_perera",
            "Perera Circle",
            "alex",
            CREATED_AT,
        ))

        conn.executemany("""
            INSERT INTO circle_members (
                member_id, circle_id, user_id,
                status, joined_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, [
            (
                DILINI, "circle_perera", "dilini",
                "ACTIVE", CREATED_AT, CREATED_AT,
            ),
            (
                KAMAL, "circle_perera", "kamal",
                "ACTIVE", CREATED_AT, CREATED_AT,
            ),
        ])

        conn.executemany("""
            INSERT INTO devices (
                id, owner_id, device_name,
                device_type, created_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, [
            (
                "device_dilini_01", "dilini",
                "Dilini Phone", "mobile", CREATED_AT,
            ),
            (
                "device_dilini_02", "dilini",
                "Dilini Laptop", "laptop", CREATED_AT,
            ),
            (
                "device_kamal_01", "kamal",
                "Kamal Phone", "mobile", CREATED_AT,
            ),
        ])

    initialize_corroboration_storage()

    yield test_db


def make_payload(
    member_id=DILINI,
    device_id="device_dilini_01",
    response="SUPPORTS_REQUEST",
):
    """Construct a storage test payload."""

    return {
        "version": 1,
        "requestId": REQUEST_ID,
        "requestHash": "a" * 64,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "corroboratorId": member_id,
        "deviceId": device_id,
        "decision": "CORROBORATED",
        "response": response,
        "challengeId":
            "ch_550e8400-e29b-41d4-a716-446655440002",
        "challengeCommitment": "b" * 64,
        "policyVersion": 1,
        "expiresAt": EXPIRES_AT,
        "signedAt": SIGNED_AT,
    }


def save_evidence(
    connection,
    member_id=DILINI,
    device_id="device_dilini_01",
    response="SUPPORTS_REQUEST",
    policy_decision_id="policy_decision_01",
    payload=None,
    received_at=RECEIVED_AT,
    accepted_at=ACCEPTED_AT,
):
    """Insert test evidence through the storage interface."""

    if payload is None:
        payload = make_payload(
            member_id,
            device_id,
            response,
        )

    save_accepted_corroboration(
        corroborator_member_id=member_id,
        signed_payload=payload,
        signature="storage-test-signature",
        received_at=received_at,
        accepted_at=accepted_at,
        policy_decision_id=policy_decision_id,
        connection=connection,
    )


def test_empty_evidence(isolated_database):
    assert get_verified_corroborations(REQUEST_ID) == []

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset()

    assert not has_accepted_corroboration(
        REQUEST_ID, DILINI
    )


def test_save_and_retrieve(isolated_database):
    payload = make_payload()

    with database.transaction() as conn:
        save_evidence(conn, payload=payload)

    assert get_verified_corroborations(REQUEST_ID) == [
        {
            "signedPayload": payload,
            "signature": "storage-test-signature",
            "verified": True,
            "eligible": True,
            "receivedAt": RECEIVED_AT,
            "acceptedAt": ACCEPTED_AT,
            "policyDecisionId": "policy_decision_01",
        }
    ]

    assert has_accepted_corroboration(
        REQUEST_ID, DILINI
    )


def test_duplicate_same_device(isolated_database):
    with database.transaction() as conn:
        save_evidence(conn)

    with pytest.raises(DuplicateCorroborationError):
        with database.transaction() as conn:
            save_evidence(
                conn,
                policy_decision_id="policy_decision_02",
            )

    assert len(
        get_verified_corroborations(REQUEST_ID)
    ) == 1


def test_duplicate_different_device(isolated_database):
    with database.transaction() as conn:
        save_evidence(conn)

    with pytest.raises(DuplicateCorroborationError):
        with database.transaction() as conn:
            save_evidence(
                conn,
                device_id="device_dilini_02",
                policy_decision_id="policy_decision_02",
            )

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset({DILINI})


def test_distinct_members_and_order(isolated_database):
    with database.transaction() as conn:

        # Insert Kamal first to verify deterministic ordering.
        save_evidence(
            conn,
            member_id=KAMAL,
            device_id="device_kamal_01",
            response="RAISES_CONCERN",
            policy_decision_id="policy_decision_02",
        )

        save_evidence(conn)

    evidence = get_verified_corroborations(REQUEST_ID)

    assert len(evidence) == 2

    assert [
        item["signedPayload"]["corroboratorId"]
        for item in evidence
    ] == [DILINI, KAMAL]

    assert evidence[0]["signedPayload"]["response"] == (
        "SUPPORTS_REQUEST"
    )

    assert evidence[1]["signedPayload"]["response"] == (
        "RAISES_CONCERN"
    )

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset({DILINI, KAMAL})


def test_unknown_request_rejected(isolated_database):
    payload = make_payload()
    payload["requestId"] = "unknown_request"

    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as conn:
            save_evidence(conn, payload=payload)


def test_unknown_member_rejected(isolated_database):
    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as conn:
            save_evidence(
                conn,
                member_id="unknown_member",
            )


def test_unknown_device_rejected(isolated_database):
    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as conn:
            save_evidence(
                conn,
                device_id="unknown_device",
            )


def test_identity_mismatch_rejected(isolated_database):
    payload = make_payload()
    payload["corroboratorId"] = KAMAL

    with pytest.raises(ValueError):
        with database.transaction() as conn:
            save_evidence(conn, payload=payload)


@pytest.mark.parametrize("field,value", [
    ("decision", "CONFIRMED"),
    ("response", "INVALID_RESPONSE"),
])
def test_invalid_payload_values(
    isolated_database, field, value
):
    payload = make_payload()
    payload[field] = value

    with pytest.raises(ValueError):
        with database.transaction() as conn:
            save_evidence(conn, payload=payload)


@pytest.mark.parametrize("received_at,accepted_at", [
    ("2026-11-26T10:04:59Z", ACCEPTED_AT),
    (RECEIVED_AT, "2026-11-26T10:05:00Z"),
    (RECEIVED_AT, EXPIRES_AT),
    (RECEIVED_AT, "2026-11-26T10:10:01Z"),
])
def test_invalid_timestamp_order(
    isolated_database, received_at, accepted_at
):
    with pytest.raises(ValueError):
        with database.transaction() as conn:
            save_evidence(
                conn,
                received_at=received_at,
                accepted_at=accepted_at,
            )


def test_policy_decision_reference_unique(
    isolated_database
):
    with database.transaction() as conn:
        save_evidence(conn)

    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as conn:
            save_evidence(
                conn,
                member_id=KAMAL,
                device_id="device_kamal_01",
                policy_decision_id="policy_decision_01",
            )


def test_transaction_rollback(isolated_database):
    with pytest.raises(RuntimeError):
        with database.transaction() as conn:
            save_evidence(conn)

            assert has_accepted_corroboration(
                REQUEST_ID, DILINI, connection=conn
            )

            raise RuntimeError("Simulated transaction failure")

    assert get_verified_corroborations(REQUEST_ID) == []


def test_requires_active_transaction(isolated_database):
    conn = database.get_connection()

    try:
        with pytest.raises(RuntimeError):
            save_evidence(conn)
    finally:
        conn.close()


def test_caller_owned_connection(isolated_database):
    with database.transaction() as conn:
        save_evidence(conn)

        evidence = get_verified_corroborations(
            REQUEST_ID, connection=conn
        )

        assert len(evidence) == 1

        assert get_accepted_corroborator_ids(
            REQUEST_ID, connection=conn
        ) == frozenset({DILINI})

        assert conn.in_transaction

        assert conn.execute(
            "SELECT 1"
        ).fetchone()[0] == 1


def test_historical_evidence_preserved(
    isolated_database
):
    with database.transaction() as conn:
        save_evidence(conn)

    with database.transaction() as conn:
        conn.execute("""
            UPDATE circle_members
            SET status = 'SUSPENDED'
            WHERE member_id = ?
        """, (DILINI,))

        conn.execute("""
            UPDATE devices
            SET trust_status = 'compromised'
            WHERE id = ?
        """, ("device_dilini_01",))

    evidence = get_verified_corroborations(REQUEST_ID)

    assert len(evidence) == 1
    assert evidence[0]["verified"] is True
    assert evidence[0]["eligible"] is True

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset({DILINI})


def test_initialization_is_idempotent(
    isolated_database
):
    with database.transaction() as conn:
        save_evidence(conn)

    initialize_corroboration_storage()
    initialize_corroboration_storage()

    assert len(
        get_verified_corroborations(REQUEST_ID)
    ) == 1
