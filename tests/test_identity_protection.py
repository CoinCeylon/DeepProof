"""Isolated authoritative identity protection tests."""

import sqlite3

import pytest

from app.identity_protection import (
    install_identity_protection,
    verify_identity_protection,
    expected_identity_triggers,
)


@pytest.fixture
def identity_db():
    conn = sqlite3.connect(":memory:")

    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("""
        CREATE TABLE devices (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            public_key TEXT,
            trust_status TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE circle_members (
            member_id TEXT PRIMARY KEY,
            circle_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            joined_at TEXT,
            status TEXT NOT NULL,
            UNIQUE(circle_id, user_id)
        )
    """)

    conn.execute("""
        CREATE TABLE circle_device_trust (
            circle_id TEXT NOT NULL,
            device_id TEXT NOT NULL,
            member_id TEXT NOT NULL,
            status TEXT NOT NULL,
            PRIMARY KEY(circle_id, device_id)
        )
    """)

    conn.execute("""
        CREATE TABLE account_devices (
            device_id TEXT PRIMARY KEY,
            registered_at TEXT NOT NULL
        )
    """)

    conn.execute("""
        INSERT INTO devices
        VALUES (
            'device1',
            'user1',
            'original',
            'public_key_1',
            'active'
        )
    """)

    conn.execute("""
        INSERT INTO devices
        VALUES (
            'demo_device',
            'demo_user',
            'original',
            'demo_public_key',
            'active'
        )
    """)

    conn.execute("""
        INSERT INTO circle_members
        VALUES (
            'member1',
            'circle1',
            'user1',
            'original',
            'ACTIVE'
        )
    """)

    conn.execute("""
        INSERT INTO circle_device_trust
        VALUES (
            'circle1',
            'device1',
            'member1',
            'TRUSTED'
        )
    """)

    conn.execute("""
        INSERT INTO account_devices
        VALUES ('device1', 'original')
    """)

    conn.commit()
    conn.execute("BEGIN IMMEDIATE")

    install_identity_protection(conn)

    try:
        yield conn

    finally:
        if conn.in_transaction:
            conn.rollback()

        conn.close()


def test_identity_triggers_installed(identity_db):
    verify_identity_protection(identity_db)

    assert len(expected_identity_triggers()) == 13


@pytest.mark.parametrize(
    "table, field",
    [
        ("devices", "id"),
        ("devices", "owner_id"),
        ("devices", "created_at"),
        ("circle_members", "member_id"),
        ("circle_members", "circle_id"),
        ("circle_members", "user_id"),
        ("circle_members", "joined_at"),
        ("circle_device_trust", "circle_id"),
        ("circle_device_trust", "device_id"),
        ("circle_device_trust", "member_id"),
        ("account_devices", "device_id"),
        ("account_devices", "registered_at"),
    ],
)
def test_identity_fields_cannot_change(
    identity_db,
    table,
    field,
):
    with pytest.raises(
        sqlite3.IntegrityError,
        match="Authoritative identity is immutable",
    ):
        identity_db.execute(
            f"UPDATE {table} SET {field} = 'changed'"
        )


@pytest.mark.parametrize(
    "table",
    [
        "devices",
        "circle_members",
        "circle_device_trust",
        "account_devices",
    ],
)
def test_identity_cannot_be_deleted(
    identity_db,
    table,
):
    with pytest.raises(sqlite3.IntegrityError):
        identity_db.execute(
            f"DELETE FROM {table}"
        )


def test_account_public_key_cannot_change(identity_db):
    with pytest.raises(
        sqlite3.IntegrityError,
        match="Account device public key is immutable",
    ):
        identity_db.execute("""
            UPDATE devices
            SET public_key = 'replacement'
            WHERE id = 'device1'
        """)


def test_account_public_key_cannot_be_cleared(identity_db):
    with pytest.raises(sqlite3.IntegrityError):
        identity_db.execute("""
            UPDATE devices
            SET public_key = NULL
            WHERE id = 'device1'
        """)


def test_demo_key_preparation_remains_compatible(
    identity_db,
):
    identity_db.execute("""
        UPDATE devices
        SET public_key = 'preserved_demo_key'
        WHERE id = 'demo_device'
    """)

    assert identity_db.execute("""
        SELECT public_key
        FROM devices
        WHERE id = 'demo_device'
    """).fetchone()[0] == "preserved_demo_key"


def test_identity_device_replacement_preserves_original(
    identity_db,
):
    with pytest.raises(
        sqlite3.IntegrityError,
        match="Authoritative identity already exists",
    ):
        identity_db.execute("""
            INSERT OR REPLACE INTO devices
            VALUES (
                'device1',
                'different_owner',
                'changed',
                'changed_key',
                'active'
            )
        """)

    assert identity_db.execute("""
        SELECT owner_id, public_key
        FROM devices
        WHERE id = 'device1'
    """).fetchone() == (
        "user1",
        "public_key_1",
    )


def test_identity_unique_membership_replacement_preserved(
    identity_db,
):
    with pytest.raises(
        sqlite3.IntegrityError,
        match="Authoritative identity already exists",
    ):
        identity_db.execute("""
            INSERT OR REPLACE INTO circle_members
            VALUES (
                'different_member',
                'circle1',
                'user1',
                'changed',
                'ACTIVE'
            )
        """)

    assert identity_db.execute("""
        SELECT member_id
        FROM circle_members
        WHERE circle_id = 'circle1'
          AND user_id = 'user1'
    """).fetchone()[0] == "member1"


def test_identity_lifecycle_updates_remain_available(
    identity_db,
):
    identity_db.execute("""
        UPDATE devices
        SET trust_status = 'compromised'
        WHERE id = 'device1'
    """)

    identity_db.execute("""
        UPDATE circle_members
        SET status = 'SUSPENDED'
        WHERE member_id = 'member1'
    """)

    identity_db.execute("""
        UPDATE circle_device_trust
        SET status = 'REVOKED'
        WHERE device_id = 'device1'
    """)

    assert identity_db.execute("""
        SELECT trust_status
        FROM devices
        WHERE id = 'device1'
    """).fetchone()[0] == "compromised"

    assert identity_db.execute("""
        SELECT status
        FROM circle_members
        WHERE member_id = 'member1'
    """).fetchone()[0] == "SUSPENDED"

    assert identity_db.execute("""
        SELECT status
        FROM circle_device_trust
        WHERE device_id = 'device1'
    """).fetchone()[0] == "REVOKED"
