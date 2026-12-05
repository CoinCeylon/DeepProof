"""Regression tests for centralized account session device validation."""

from datetime import timedelta

import pytest

from app import database, clock
from app import account_service as accounts
from app import device_onboarding_service as onboarding


EMAIL = "session-security@example.test"
PASSWORD = "Synthetic-Session-Security-Password"
NEW_PASSWORD = "Synthetic-Replacement-Password"


@pytest.fixture
def account_env(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "session-security.db",
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    database.initialize_database()

    accounts.register_account(
        full_name="Synthetic Security User",
        email=EMAIL,
        password=PASSWORD,
        confirm_password=PASSWORD,
    )

    session = accounts.login_account(
        email=EMAIL,
        password=PASSWORD,
    )

    device = onboarding.register_account_device(
        token=session["accessToken"],
        device_name="Synthetic Security Device",
        device_type="mobile",
    )

    return device


def login_again():
    return accounts.login_account(
        email=EMAIL,
        password=PASSWORD,
    )


def revoke_recognition(device):
    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE account_device_credentials
            SET revoked_at = ?
            WHERE device_id = ?
            """,
            (
                accounts._stamp(accounts._now()),
                device["deviceId"],
            ),
        )


def make_device_unavailable(device, status):
    from app import device_registry

    if status == "compromised":
        device_registry.mark_device_compromised(
            device["deviceId"],
            device["ownerId"],
        )

    else:
        with database.transaction() as conn:
            conn.execute(
                """
                UPDATE devices
                SET trust_status = 'revoked'
                WHERE id = ?
                """,
                (device["deviceId"],),
            )


@pytest.mark.parametrize(
    "condition",
    [
        "compromised",
        "revoked",
        "credential_revoked",
    ],
)
def test_unavailable_bound_device_refused(
    account_env,
    monkeypatch,
    condition,
):
    device = account_env

    later = clock.now() + timedelta(seconds=10)

    monkeypatch.setattr(
        clock,
        "now",
        lambda: later,
    )

    if condition == "credential_revoked":
        revoke_recognition(device)

    else:
        make_device_unavailable(
            device,
            condition,
        )

    token = device["accessToken"]

    operations = [
        lambda: accounts.get_account_session(token),

        lambda: accounts.update_account_profile(
            token=token,
            full_name="Unauthorized Name",
        ),

        lambda: accounts.change_account_password(
            token=token,
            current_password=PASSWORD,
            new_password=NEW_PASSWORD,
            confirm_password=NEW_PASSWORD,
        ),

        lambda: onboarding.get_registered_account_devices(
            token=token,
        ),
    ]

    for operation in operations:
        with pytest.raises(accounts.AccountError) as exc:
            operation()

        assert exc.value.code == "DEVICE_UNAVAILABLE"
        assert exc.value.status_code == 403

    recovered = login_again()

    current = accounts.get_account_session(
        recovered["accessToken"]
    )

    assert current["fullName"] == "Synthetic Security User"
    assert current["deviceId"] is None
    assert current["verificationAccessGranted"] is False


def test_suspended_device_retains_account_access(account_env):
    device = account_env

    current = accounts.get_account_session(
        device["accessToken"]
    )

    assert current["deviceId"] == device["deviceId"]

    assert current["deviceStatus"] == "SUSPENDED"

    assert current["verificationAccessGranted"] is False


def test_account_only_recovery_remains_available(account_env):
    revoke_recognition(account_env)

    session = login_again()

    result = accounts.get_account_session(
        session["accessToken"]
    )

    assert result["deviceId"] is None

    assert result["verificationAccessGranted"] is False

    replacement = onboarding.register_account_device(
        token=session["accessToken"],
        device_name="Replacement Test Device",
        device_type="mobile",
    )

    assert replacement["deviceId"] != account_env["deviceId"]

    current = accounts.get_account_session(
        replacement["accessToken"]
    )

    assert current["deviceId"] == replacement["deviceId"]

    assert current["verificationAccessGranted"] is False


def test_missing_recognition_credential_refused(account_env):
    with database.transaction() as conn:
        conn.execute(
            """
            DELETE FROM account_device_credentials
            WHERE device_id = ?
            """,
            (account_env["deviceId"],),
        )

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(
            account_env["accessToken"]
        )

    assert exc.value.code == "DEVICE_UNAVAILABLE"


def test_inconsistent_device_owner_refused(account_env):
    second_email = "second-security@example.test"

    second = accounts.register_account(
        full_name="Second Synthetic User",
        email=second_email,
        password=PASSWORD,
        confirm_password=PASSWORD,
    )

    with database.transaction() as conn:
        _mutate_test_identity(conn,
            """
            UPDATE devices
            SET owner_id = ?
            WHERE id = ?
            """,
            (
                second["userId"],
                account_env["deviceId"],
            ),
        )

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(
            account_env["accessToken"]
        )

    assert exc.value.code == "DEVICE_BINDING_INVALID"
    assert exc.value.status_code == 403


def test_unavailable_device_logout_remains_idempotent(account_env):
    revoke_recognition(account_env)

    token = account_env["accessToken"]

    assert accounts.logout_account(token) == {
        "signedOut": True,
    }

    assert accounts.logout_account(token) == {
        "signedOut": True,
    }

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(token)

    assert exc.value.code == "UNAUTHENTICATED"



def _mutate_test_identity(connection, sql, parameters=()):
    """Prepare inconsistent identity data in a temporary test DB."""
    import re
    import tempfile
    from pathlib import Path

    assert connection.in_transaction

    database_file = connection.execute(
        "PRAGMA database_list"
    ).fetchone()[2]

    assert database_file

    database_path = Path(database_file).resolve()
    temporary_root = Path(tempfile.gettempdir()).resolve()

    assert database_path.is_relative_to(temporary_root)
    assert any(
        part.startswith("pytest-")
        for part in database_path.parts
    ), "Identity corruption fixtures require a pytest database."

    match = re.match(
        r"^\s*(UPDATE|DELETE\s+FROM)\s+"
        r"(devices|circle_members|circle_device_trust)\b",
        sql,
        re.IGNORECASE,
    )

    assert match is not None

    operation = (
        "delete"
        if match.group(1).upper().startswith("DELETE")
        else "update"
    )

    table = match.group(2).lower()

    trigger_name = (
        f"{table}_identity_immutable_{operation}"
    )

    row = connection.execute(
        """
        SELECT sql
        FROM sqlite_master
        WHERE type = 'trigger'
          AND name = ?
          AND tbl_name = ?
        """,
        (trigger_name, table),
    ).fetchone()

    assert row is not None, (
        "Expected identity protection must be installed."
    )

    trigger_sql = row[0]

    connection.execute(
        f"DROP TRIGGER {trigger_name}"
    )

    try:
        return connection.execute(sql, parameters)

    finally:
        connection.execute(trigger_sql)
