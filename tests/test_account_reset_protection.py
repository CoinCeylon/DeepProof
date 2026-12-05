"""Regression coverage for registered-account reset protection."""

import sqlite3

from contextlib import closing

import pytest

from app import database
from app import demo_reset
from app import account_service


def test_demo_reset_refuses_registered_accounts(
    tmp_path,
    monkeypatch,
):
    demo_directory = tmp_path / "local-test-data"
    demo_directory.mkdir()

    database_path = demo_directory / "demo.db"

    monkeypatch.setattr(
        database,
        "BASE_DIR",
        tmp_path,
    )

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        database_path,
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    database.initialize_database()

    # Populate a synthetic account directly to simulate
    # an incorrectly configured demonstration database.
    password_hash = account_service.hash_password(
        "Synthetic-Reset-Test-Password"
    )

    stamp = "2026-12-03T10:00:00.000000Z"

    with database.transaction() as conn:
        conn.execute(
            """
            INSERT INTO users (
                id, name, role, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "usr_reset_test",
                "Synthetic Account",
                "member",
                stamp,
            ),
        )

        conn.execute(
            """
            INSERT INTO account_credentials (
                user_id,
                email,
                password_hash,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                "usr_reset_test",
                "reset-test@example.test",
                password_hash,
                stamp,
                stamp,
            ),
        )

    original_bytes = database_path.read_bytes()

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    with pytest.raises(
        demo_reset.DemoResetError,
        match="registered accounts exist",
    ):
        demo_reset.reset_demo_database(
            new_keys=True,
        )

    assert database_path.exists()

    assert database_path.read_bytes() == original_bytes

    with closing(
        sqlite3.connect(database_path)
    ) as conn:
        result = conn.execute(
            """
            SELECT email, password_hash
            FROM account_credentials
            WHERE user_id = ?
            """,
            ("usr_reset_test",),
        ).fetchone()

        assert result == (
            "reset-test@example.test",
            password_hash,
        )

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

    assert not (
        demo_directory / "demo-reset.lock"
    ).exists()

    assert not list(
        demo_directory.glob("prepared-*.db")
    )
