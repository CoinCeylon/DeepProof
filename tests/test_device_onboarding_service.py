"""Regression tests for account device registration."""

import base64

from contextlib import closing

import pytest

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)

from app import database
from app import account_service as accounts
from app import device_onboarding_service as onboarding
from app import device_registry


PASSWORD = "Device-Onboarding-Test-Password"


@pytest.fixture
def account_db(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "device-onboarding.db",
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    database.initialize_database()


def create_account(email="device@example.test"):
    accounts.register_account(
        full_name="Example User",
        email=email,
        password=PASSWORD,
        confirm_password=PASSWORD,
    )

    return accounts.login_account(
        email=email,
        password=PASSWORD,
    )


def register_device(token, **overrides):
    values = {
        "token": token,
        "device_name": "Example Phone",
        "device_type": "mobile",
    }

    values.update(overrides)

    return onboarding.register_account_device(
        **values
    )


def test_device_onboarding_schema(account_db):
    database.initialize_database()

    with closing(database.get_connection()) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        assert {
            "account_devices",
            "account_session_devices",
            "circle_device_trust",
            "circle_device_trust_history",
        }.issubset(tables)

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_register_device(account_db):
    session = create_account()

    result = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = result["accessToken"]

    assert result["deviceId"].startswith("dev_")
    assert result["ownerId"] == session["userId"]
    assert result["deviceName"] == "Example Phone"
    assert result["deviceType"] == "mobile"
    assert result["registrationStatus"] == "REGISTERED"
    assert result["circleTrustStatus"] == "NOT_APPROVED"
    assert result["status"] == "SUSPENDED"

    assert "privateKey" not in result
    assert "private_key" not in result


def test_registered_device_key_pair(account_db):
    session = create_account()

    result = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = result["accessToken"]

    with closing(database.get_connection()) as conn:
        private_bytes = conn.execute(
            """
            SELECT private_key
            FROM simulated_device_keys
            WHERE device_id = ?
            """,
            (result["deviceId"],),
        ).fetchone()[0]

    assert len(private_bytes) == 32

    private = Ed25519PrivateKey.from_private_bytes(
        private_bytes
    )

    public = private.public_key().public_bytes(
        Encoding.Raw,
        PublicFormat.Raw,
    )

    assert base64.b64encode(public).decode("ascii") == (
        result["publicKey"]
    )


def test_registration_does_not_grant_trust(account_db):
    session = create_account()

    result = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = result["accessToken"]

    assert not device_registry.is_device_trusted_now(
        result["deviceId"]
    )

    with closing(database.get_connection()) as conn:
        for table in (
            "circle_members",
            "circle_device_trust",
        ):
            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0


def test_session_device_binding(account_db):
    session = create_account()
    token = session["accessToken"]

    assert onboarding.get_bound_account_device(
        token=token
    ) is None

    result = register_device(token)
    # Registration returns a rotated session.
    token = result["accessToken"]

    bound = onboarding.get_bound_account_device(
        token=token
    )

    assert bound["deviceId"] == result["deviceId"]
    assert bound["ownerId"] == session["userId"]


def test_duplicate_session_binding_refused(account_db):
    session = create_account()
    token = session["accessToken"]

    registered = register_device(token)
    token = registered["accessToken"]

    with pytest.raises(accounts.AccountError) as exc:
        register_device(token)

    assert exc.value.code == (
        "SESSION_DEVICE_ALREADY_BOUND"
    )

    assert len(
        onboarding.get_registered_account_devices(
            token=token
        )
    ) == 1


def test_invalid_session_refused(account_db):
    with pytest.raises(accounts.AccountError) as exc:
        register_device("invalid-token")

    assert exc.value.code == "UNAUTHENTICATED"


@pytest.mark.parametrize(
    "name",
    ["", "   ", "x" * 101],
)
def test_invalid_device_name(account_db, name):
    session = create_account()

    with pytest.raises(accounts.AccountError) as exc:
        register_device(
            session["accessToken"],
            device_name=name,
        )

    assert exc.value.code == "INVALID_DEVICE_NAME"


def test_invalid_device_type(account_db):
    session = create_account()

    with pytest.raises(accounts.AccountError) as exc:
        register_device(
            session["accessToken"],
            device_type="invalid",
        )

    assert exc.value.code == "INVALID_DEVICE_TYPE"


def test_devices_are_account_specific(account_db):
    first = create_account("first@example.test")
    second = create_account("second@example.test")

    device_one = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device_one["accessToken"]

    device_two = register_device(
        second["accessToken"]
    )
    # Registration returns a rotated session.
    second["accessToken"] = device_two["accessToken"]

    first_devices = (
        onboarding.get_registered_account_devices(
            token=first["accessToken"]
        )
    )

    second_devices = (
        onboarding.get_registered_account_devices(
            token=second["accessToken"]
        )
    )

    assert [d["deviceId"] for d in first_devices] == [
        device_one["deviceId"]
    ]

    assert [d["deviceId"] for d in second_devices] == [
        device_two["deviceId"]
    ]


def test_logout_invalidates_device_access(account_db):
    session = create_account()
    token = session["accessToken"]

    register_device(token)

    accounts.logout_account(token)

    with pytest.raises(accounts.AccountError) as exc:
        onboarding.get_bound_account_device(
            token=token
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_new_login_has_no_device_binding(account_db):
    session = create_account()

    register_device(session["accessToken"])

    new_session = accounts.login_account(
        email="device@example.test",
        password=PASSWORD,
    )

    assert onboarding.get_bound_account_device(
        token=new_session["accessToken"]
    ) is None


def test_demo_mode_refuses_device_registration(
    account_db,
    monkeypatch,
):
    session = create_account()

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    with pytest.raises(accounts.AccountError) as exc:
        register_device(session["accessToken"])

    assert exc.value.code == "ACCOUNT_MODE_UNAVAILABLE"


def test_reinitialization_preserves_devices(account_db):
    session = create_account()
    token = session["accessToken"]

    result = register_device(token)
    # Registration returns a rotated session.
    token = result["accessToken"]

    database.initialize_database()

    device = onboarding.get_bound_account_device(
        token=token
    )

    assert device["deviceId"] == result["deviceId"]


def test_password_change_invalidates_bound_session(account_db):
    session = create_account()
    token = session["accessToken"]

    registered = register_device(token)
    token = registered["accessToken"]

    assert onboarding.get_bound_account_device(
        token=token
    )["deviceId"] == registered["deviceId"]

    accounts.change_account_password(
        token=token,
        current_password=PASSWORD,
        new_password="Replacement-Device-Test-Password",
        confirm_password="Replacement-Device-Test-Password",
    )

    with pytest.raises(accounts.AccountError) as exc:
        onboarding.get_bound_account_device(
            token=token
        )

    assert exc.value.code == "UNAUTHENTICATED"


def login_again(email="device@example.test"):
    return accounts.login_account(
        email=email,
        password=PASSWORD,
    )["accessToken"]


def bind_existing(token, device, **overrides):
    values = {
        "token": token,
        "device_id": device["deviceId"],
        "device_credential": device["deviceRecognitionCredential"],
    }

    values.update(overrides)

    return onboarding.bind_existing_account_device(
        **values
    )


def test_device_credential_is_hashed(account_db):
    import hashlib

    session = create_account()

    device = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = device["accessToken"]

    credential = device["deviceRecognitionCredential"]

    assert len(credential) == 43

    with closing(database.get_connection()) as conn:
        stored = conn.execute(
            """
            SELECT credential_hash
            FROM account_device_credentials
            WHERE device_id = ?
            """,
            (device["deviceId"],),
        ).fetchone()[0]

    assert stored != credential

    assert stored == hashlib.sha256(
        credential.encode("ascii")
    ).hexdigest()


def test_device_credentials_are_independent(account_db):
    first = create_account()

    device_one = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device_one["accessToken"]

    device_two = register_device(
        login_again()
    )

    assert (
        device_one["deviceRecognitionCredential"]
        != device_two["deviceRecognitionCredential"]
    )


def test_returning_device_binding(account_db):
    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    accounts.logout_account(
        first["accessToken"]
    )

    token = login_again()

    result = bind_existing(token, device)

    new_token = result["accessToken"]

    assert new_token != token

    assert result["device"]["deviceId"] == (
        device["deviceId"]
    )

    assert result["verificationAccessGranted"] is False

    bound = onboarding.get_bound_account_device(
        token=new_token
    )

    assert bound["deviceId"] == device["deviceId"]


def test_binding_revokes_previous_session(account_db):
    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    token = login_again()

    bind_existing(token, device)

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(token)

    assert exc.value.code == "UNAUTHENTICATED"


def test_binding_preserves_session_expiry(account_db):
    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    token = login_again()

    with closing(database.get_connection()) as conn:
        expiry = conn.execute(
            """
            SELECT expires_at
            FROM account_sessions
            WHERE token_hash = ?
            """,
            (accounts._token_hash(token),),
        ).fetchone()[0]

    result = bind_existing(token, device)

    assert result["expiresAt"] == expiry

    with closing(database.get_connection()) as conn:
        new_expiry = conn.execute(
            """
            SELECT expires_at
            FROM account_sessions
            WHERE token_hash = ?
            """,
            (
                accounts._token_hash(
                    result["accessToken"]
                ),
            ),
        ).fetchone()[0]

    assert new_expiry == expiry


def test_incorrect_device_credential_refused(account_db):
    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    token = login_again()

    with pytest.raises(accounts.AccountError) as exc:
        bind_existing(
            token,
            device,
            device_credential="A" * 43,
        )

    assert exc.value.code == "INVALID_DEVICE_CREDENTIAL"

    assert onboarding.get_bound_account_device(
        token=token
    ) is None


def test_other_account_device_binding_refused(account_db):
    first = create_account("first@example.test")

    second = create_account("second@example.test")

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    with pytest.raises(accounts.AccountError) as exc:
        bind_existing(
            second["accessToken"],
            device,
        )

    assert exc.value.code == "INVALID_DEVICE_CREDENTIAL"


def test_revoked_device_credential_refused(account_db):
    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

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

    with pytest.raises(accounts.AccountError) as exc:
        bind_existing(login_again(), device)

    assert exc.value.code == "INVALID_DEVICE_CREDENTIAL"


def test_compromised_device_cannot_be_rebound(account_db):
    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    # Simulate an authoritative compromise state in
    # this isolated database to test the binding guard.
    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE devices
            SET trust_status = 'compromised',
                compromised_at = created_at
            WHERE id = ?
            """,
            (device["deviceId"],),
        )

    with pytest.raises(accounts.AccountError) as exc:
        bind_existing(login_again(), device)

    assert exc.value.code == "DEVICE_UNAVAILABLE"


def test_device_listing_does_not_expose_credential(account_db):
    first = create_account()

    token = first["accessToken"]

    device = register_device(token)
    # Registration returns a rotated session.
    token = device["accessToken"]

    listed = onboarding.get_registered_account_devices(
        token=token
    )

    bound = onboarding.get_bound_account_device(
        token=token
    )

    for record in [*listed, bound]:
        assert "deviceRecognitionCredential" not in record
        assert "credential_hash" not in record
        assert "private_key" not in record

        assert device["deviceRecognitionCredential"] not in str(
            record
        )


def test_bound_session_cannot_switch_devices(account_db):
    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    with pytest.raises(accounts.AccountError) as exc:
        bind_existing(
            first["accessToken"],
            device,
        )

    assert exc.value.code == "SESSION_DEVICE_ALREADY_BOUND"


def test_returning_binding_does_not_grant_trust(account_db):
    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    result = bind_existing(
        login_again(),
        device,
    )

    assert result["verificationAccessGranted"] is False

    assert not device_registry.is_device_trusted_now(
        device["deviceId"]
    )

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM circle_device_trust"
        ).fetchone()[0] == 0


def test_concurrent_returning_device_binding(account_db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    first = create_account()

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    token = login_again()

    barrier = Barrier(2)

    def attempt():
        barrier.wait(timeout=10)

        try:
            bind_existing(token, device)
            return "BOUND"

        except accounts.AccountError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda _: attempt(),
                range(2),
            )
        )

    assert sorted(results) == [
        "BOUND",
        "UNAUTHENTICATED",
    ]


@pytest.fixture
def compromise_db(account_db, monkeypatch):
    from datetime import timedelta
    from app import clock

    current_time = [clock.now()]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current_time[0],
    )

    def advance():
        current_time[0] += timedelta(seconds=10)

    return advance


def report_compromise(token, device):
    return onboarding.report_account_device_compromised(
        token=token,
        device_id=device["deviceId"],
    )


def test_account_device_compromise(compromise_db):
    session = create_account()

    device = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = device["accessToken"]

    compromise_db()

    result = report_compromise(
        login_again(),
        device,
    )

    assert result["changed"] is True
    assert result["device"]["status"] == "COMPROMISED"
    assert result["device"]["compromisedAt"] is not None
    assert result["sessionInvalidated"] is False


def test_compromise_revokes_device_credential(compromise_db):
    session = create_account()

    device = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = device["accessToken"]

    compromise_db()

    report_compromise(
        login_again(),
        device,
    )

    with closing(database.get_connection()) as conn:
        credential = conn.execute(
            """
            SELECT revoked_at
            FROM account_device_credentials
            WHERE device_id = ?
            """,
            (device["deviceId"],),
        ).fetchone()

        assert credential["revoked_at"] is not None

    with pytest.raises(accounts.AccountError) as exc:
        bind_existing(
            login_again(),
            device,
        )

    assert exc.value.code == "INVALID_DEVICE_CREDENTIAL"


def test_compromise_revokes_all_bound_sessions(compromise_db):
    session = create_account()

    original_token = session["accessToken"]

    device = register_device(
        original_token
    )
    # Registration returns a rotated session.
    original_token = device["accessToken"]

    rebound = bind_existing(
        login_again(),
        device,
    )

    second_token = rebound["accessToken"]

    compromise_db()

    result = report_compromise(
        login_again(),
        device,
    )

    assert result["revokedSessions"] == 2

    for token in (original_token, second_token):
        with pytest.raises(accounts.AccountError) as exc:
            accounts.get_account_session(token)

        assert exc.value.code == "UNAUTHENTICATED"


def test_self_compromise_revokes_current_session(compromise_db):
    session = create_account()

    token = session["accessToken"]

    device = register_device(token)
    # Registration returns a rotated session.
    token = device["accessToken"]

    compromise_db()

    result = report_compromise(
        token,
        device,
    )

    assert result["sessionInvalidated"] is True

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(token)

    assert exc.value.code == "UNAUTHENTICATED"


def test_compromise_preserves_other_device_sessions(compromise_db):
    session = create_account()

    first_token = session["accessToken"]

    first_device = register_device(
        first_token
    )
    # Registration returns a rotated session.
    first_token = first_device["accessToken"]

    second_token = login_again()

    second_device = register_device(
        second_token
    )
    # Registration returns a rotated session.
    second_token = second_device["accessToken"]

    compromise_db()

    report_compromise(
        second_token,
        first_device,
    )

    assert accounts.get_account_session(
        second_token
    )

    assert onboarding.get_bound_account_device(
        token=second_token
    )["deviceId"] == second_device["deviceId"]

    with pytest.raises(accounts.AccountError):
        accounts.get_account_session(
            first_token
        )


def test_other_account_compromise_refused(compromise_db):
    first = create_account("first@example.test")

    second = create_account("second@example.test")

    device = register_device(
        first["accessToken"]
    )
    # Registration returns a rotated session.
    first["accessToken"] = device["accessToken"]

    compromise_db()

    with pytest.raises(accounts.AccountError) as exc:
        report_compromise(
            second["accessToken"],
            device,
        )

    assert exc.value.code == "DEVICE_NOT_FOUND"

    assert device_registry.get_device_by_id(
        device["deviceId"]
    )["status"] == "SUSPENDED"


def test_compromise_is_idempotent(compromise_db):
    session = create_account()

    device = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = device["accessToken"]

    token = login_again()

    compromise_db()

    first = report_compromise(token, device)

    second = report_compromise(token, device)

    assert first["changed"] is True
    assert second["changed"] is False

    assert first["device"]["compromisedAt"] == (
        second["device"]["compromisedAt"]
    )

    assert second["revokedSessions"] == 0


def test_compromise_preserves_public_key_and_history(compromise_db):
    session = create_account()

    device = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = device["accessToken"]

    device_id = device["deviceId"]

    original_public = device_registry.get_device_public_key(
        device_id
    ).public_bytes(
        Encoding.Raw,
        PublicFormat.Raw,
    )

    original_history = (
        device_registry.get_device_trust_history(
            device_id
        )
    )

    compromise_db()

    report_compromise(
        login_again(),
        device,
    )

    current_public = device_registry.get_device_public_key(
        device_id
    ).public_bytes(
        Encoding.Raw,
        PublicFormat.Raw,
    )

    history = device_registry.get_device_trust_history(
        device_id
    )

    assert current_public == original_public
    assert history[:-1] == original_history
    assert history[-1]["new_status"] == "COMPROMISED"


def test_compromise_requires_authentication(compromise_db):
    session = create_account()

    device = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = device["accessToken"]

    compromise_db()

    with pytest.raises(accounts.AccountError) as exc:
        report_compromise(
            "invalid-token",
            device,
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_bound_device_guard_after_external_compromise(compromise_db):
    session = create_account()

    token = session["accessToken"]

    device = register_device(token)
    # Registration returns a rotated session.
    token = device["accessToken"]

    compromise_db()

    device_registry.mark_device_compromised(
        device["deviceId"],
        session["userId"],
    )

    with pytest.raises(accounts.AccountError) as exc:
        onboarding.get_bound_account_device(
            token=token
        )

    assert exc.value.code == "DEVICE_UNAVAILABLE"


def test_bound_device_guard_after_credential_revocation(compromise_db):
    session = create_account()

    token = session["accessToken"]

    device = register_device(token)
    # Registration returns a rotated session.
    token = device["accessToken"]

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

    with pytest.raises(accounts.AccountError) as exc:
        onboarding.get_bound_account_device(
            token=token
        )

    assert exc.value.code == "DEVICE_UNAVAILABLE"


def test_compromise_transaction_rolls_back(compromise_db):
    session = create_account()

    device = register_device(
        session["accessToken"]
    )
    # Registration returns a rotated session.
    session["accessToken"] = device["accessToken"]

    compromise_db()

    # Inject a database failure inside the isolated test database.
    with database.transaction() as conn:
        conn.execute(
            """
            CREATE TRIGGER test_refuse_credential_revocation
            BEFORE UPDATE ON account_device_credentials
            BEGIN
                SELECT RAISE(ABORT, 'Synthetic rollback test');
            END
            """
        )

    import sqlite3

    with pytest.raises(sqlite3.IntegrityError):
        report_compromise(
            login_again(),
            device,
        )

    current = device_registry.get_device_by_id(
        device["deviceId"]
    )

    assert current["status"] == "SUSPENDED"
    assert current["compromisedAt"] is None

    assert accounts.get_account_session(
        session["accessToken"]
    )

    with closing(database.get_connection()) as conn:
        credential = conn.execute(
            """
            SELECT revoked_at
            FROM account_device_credentials
            WHERE device_id = ?
            """,
            (device["deviceId"],),
        ).fetchone()

        assert credential["revoked_at"] is None


def test_initial_registration_rotates_session(account_db):
    session = create_account()

    original_token = session["accessToken"]

    device = register_device(original_token)

    replacement = device["accessToken"]

    assert original_token != replacement

    assert device["tokenType"] == "Bearer"
    assert device["verificationAccessGranted"] is False

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(original_token)

    assert exc.value.code == "UNAUTHENTICATED"

    bound = onboarding.get_bound_account_device(
        token=replacement
    )

    assert bound["deviceId"] == device["deviceId"]


def test_initial_rotation_preserves_expiry(account_db):
    session = create_account()

    original_token = session["accessToken"]

    with closing(database.get_connection()) as conn:
        original_expiry = conn.execute(
            """
            SELECT expires_at
            FROM account_sessions
            WHERE token_hash = ?
            """,
            (accounts._token_hash(original_token),),
        ).fetchone()[0]

    device = register_device(original_token)

    assert device["expiresAt"] == original_expiry

    with closing(database.get_connection()) as conn:
        replacement_expiry = conn.execute(
            """
            SELECT expires_at
            FROM account_sessions
            WHERE token_hash = ?
            """,
            (
                accounts._token_hash(
                    device["accessToken"]
                ),
            ),
        ).fetchone()[0]

    assert replacement_expiry == original_expiry


def test_original_token_cannot_register_again(account_db):
    session = create_account()

    original_token = session["accessToken"]

    device = register_device(original_token)

    with pytest.raises(accounts.AccountError) as exc:
        register_device(original_token)

    assert exc.value.code == "UNAUTHENTICATED"

    registered = onboarding.get_registered_account_devices(
        token=device["accessToken"]
    )

    assert len(registered) == 1


def test_original_token_cannot_inherit_device_binding(account_db):
    session = create_account()

    original_token = session["accessToken"]

    register_device(original_token)

    with pytest.raises(accounts.AccountError) as exc:
        onboarding.get_bound_account_device(
            token=original_token
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_concurrent_initial_registration(account_db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    session = create_account()

    token = session["accessToken"]

    barrier = Barrier(2)

    def attempt():
        barrier.wait(timeout=10)

        try:
            return register_device(token)

        except accounts.AccountError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda _: attempt(),
                range(2),
            )
        )

    successful = [
        result
        for result in results
        if isinstance(result, dict)
    ]

    refused = [
        result
        for result in results
        if isinstance(result, str)
    ]

    assert len(successful) == 1
    assert refused == ["UNAUTHENTICATED"]

    devices = onboarding.get_registered_account_devices(
        token=successful[0]["accessToken"]
    )

    assert len(devices) == 1


def test_registration_rotation_failure_rolls_back(account_db):
    import sqlite3

    session = create_account()

    token = session["accessToken"]

    with database.transaction() as conn:
        conn.execute(
            """
            CREATE TRIGGER test_refuse_session_rotation
            BEFORE INSERT ON account_sessions
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Synthetic session rotation failure'
                );
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        register_device(token)

    assert accounts.get_account_session(token)

    assert onboarding.get_bound_account_device(
        token=token
    ) is None

    assert onboarding.get_registered_account_devices(
        token=token
    ) == []

    with closing(database.get_connection()) as conn:
        for table in (
            "devices",
            "account_devices",
            "account_device_credentials",
            "account_session_devices",
            "device_trust_history",
        ):
            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0

        key_table = conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'simulated_device_keys'
            """
        ).fetchone()

        # The table is created inside registration.
        # A failed transaction must not leave it behind.
        assert key_table is None

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"


def test_identity_account_only(account_db):
    from app import account_identity_service as identity

    session = create_account()

    result = identity.resolve_account_identity(
        token=session["accessToken"],
    )

    assert result["userId"] == session["userId"]
    assert result["deviceId"] is None
    assert result["circleId"] is None
    assert result["memberId"] is None
    assert result["verificationAccessGranted"] is False
    assert result["simulated"] is False


def test_identity_registered_device_without_circle(account_db):
    from app import account_identity_service as identity

    session = create_account()

    device = register_device(
        session["accessToken"]
    )

    result = identity.resolve_account_identity(
        token=device["accessToken"],
    )

    assert result["userId"] == session["userId"]
    assert result["deviceId"] == device["deviceId"]
    assert result["deviceStatus"] == "SUSPENDED"
    assert result["circleId"] is None
    assert result["verificationAccessGranted"] is False


def test_identity_refuses_original_login_token(account_db):
    from app import account_identity_service as identity

    session = create_account()

    register_device(
        session["accessToken"]
    )

    with pytest.raises(accounts.AccountError) as exc:
        identity.resolve_account_identity(
            token=session["accessToken"],
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_identity_requires_bound_device(account_db):
    from app import account_identity_service as identity

    session = create_account()

    with pytest.raises(accounts.AccountError) as exc:
        identity.require_verification_identity(
            token=session["accessToken"],
            circle_id="circle_test",
        )

    assert exc.value.code == "DEVICE_REQUIRED"


def test_identity_requires_circle_membership(account_db):
    from app import account_identity_service as identity

    session = create_account()

    device = register_device(
        session["accessToken"]
    )

    with pytest.raises(accounts.AccountError) as exc:
        identity.require_verification_identity(
            token=device["accessToken"],
            circle_id="circle_test",
        )

    assert exc.value.code == "ACTIVE_MEMBERSHIP_REQUIRED"


def test_identity_does_not_expose_secrets(account_db):
    from app import account_identity_service as identity

    session = create_account()

    device = register_device(
        session["accessToken"]
    )

    result = identity.resolve_account_identity(
        token=device["accessToken"],
    )

    for field in (
        "accessToken",
        "deviceRecognitionCredential",
        "privateKey",
        "password",
        "password_hash",
        "credential_hash",
    ):
        assert field not in result

    assert device["accessToken"] not in str(result)

    assert device["deviceRecognitionCredential"] not in str(
        result
    )


def test_identity_refuses_compromised_session(compromise_db):
    from app import account_identity_service as identity

    session = create_account()

    device = register_device(
        session["accessToken"]
    )

    compromise_db()

    report_compromise(
        login_again(),
        device,
    )

    with pytest.raises(accounts.AccountError) as exc:
        identity.resolve_account_identity(
            token=device["accessToken"],
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_identity_refuses_demo_mode(account_db, monkeypatch):
    from app import account_identity_service as identity

    session = create_account()

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    with pytest.raises(accounts.AccountError) as exc:
        identity.resolve_account_identity(
            token=session["accessToken"],
        )

    assert exc.value.code == "ACCOUNT_MODE_UNAVAILABLE"


# Device activity regression coverage.

def _activity_timestamp(device_id):
    with closing(database.get_connection()) as conn:
        row = conn.execute(
            "SELECT last_used FROM devices WHERE id = ?",
            (device_id,),
        ).fetchone()
        assert row is not None
        return row["last_used"]


def _activity_reset_for_test(device_id):
    with database.transaction() as conn:
        conn.execute(
            "UPDATE devices SET last_used = NULL WHERE id = ?",
            (device_id,),
        )


def test_activity_registration_timestamp(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    value = _activity_timestamp(device["deviceId"])

    assert value is not None
    assert value.endswith("Z")
    assert device["status"] == "SUSPENDED"


def test_activity_returning_device_timestamp(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    _activity_reset_for_test(device["deviceId"])

    accounts.logout_account(device["accessToken"])
    token = login_again()
    bind_existing(token, device)

    assert _activity_timestamp(device["deviceId"]) is not None


def test_activity_explicit_session_recording(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    _activity_reset_for_test(device["deviceId"])

    accounts.record_account_device_activity(
        device["accessToken"]
    )

    assert _activity_timestamp(device["deviceId"]) is not None


def test_activity_read_only_session_validation(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    _activity_reset_for_test(device["deviceId"])

    with closing(database.get_connection()) as conn:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        accounts._session_account(
            conn, device["accessToken"]
        )

    assert _activity_timestamp(device["deviceId"]) is None


def test_activity_revoked_session_cannot_update(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    _activity_reset_for_test(device["deviceId"])
    accounts.logout_account(device["accessToken"])

    with pytest.raises(accounts.AccountError):
        accounts.record_account_device_activity(
            device["accessToken"]
        )

    assert _activity_timestamp(device["deviceId"]) is None


def test_activity_unbound_session_does_not_update_device(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    _activity_reset_for_test(device["deviceId"])

    token = login_again()
    accounts.record_account_device_activity(token)

    assert _activity_timestamp(device["deviceId"]) is None


def test_activity_compromised_device_cannot_update(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    _activity_reset_for_test(device["deviceId"])

    onboarding.report_account_device_compromised(
        token=device["accessToken"],
        device_id=device["deviceId"],
    )

    with pytest.raises(accounts.AccountError):
        accounts.record_account_device_activity(
            device["accessToken"]
        )

    assert _activity_timestamp(device["deviceId"]) is None


def test_activity_timestamp_cannot_move_backwards(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    future = "2099-01-01T00:00:00.000000Z"

    with database.transaction() as conn:
        conn.execute(
            "UPDATE devices SET last_used = ? WHERE id = ?",
            (future, device["deviceId"]),
        )

    accounts.record_account_device_activity(
        device["accessToken"]
    )

    assert _activity_timestamp(device["deviceId"]) == future


def test_activity_wrong_recognition_cannot_update(account_db):
    session = create_account()
    device = register_device(session["accessToken"])

    _activity_reset_for_test(device["deviceId"])

    token = login_again()

    with pytest.raises(accounts.AccountError):
        onboarding.bind_existing_account_device(
            token=token,
            device_id=device["deviceId"],
            device_credential="A" * 43,
        )

    assert _activity_timestamp(device["deviceId"]) is None
