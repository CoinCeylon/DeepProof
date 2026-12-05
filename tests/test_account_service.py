import hashlib

from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from app import account_service as accounts
from app import database


PASSWORD = "DeepProof-Example-Test-Password"
EMAIL = "account@example.test"


@pytest.fixture
def account_db(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "accounts.db",
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    database.initialize_database()


def register(email=EMAIL, **overrides):
    values = {
        "full_name": "Example User",
        "email": email,
        "password": PASSWORD,
        "confirm_password": PASSWORD,
    }

    values.update(overrides)

    return accounts.register_account(**values)


def login(email=EMAIL, password=PASSWORD):
    return accounts.login_account(
        email=email,
        password=password,
    )


def test_register_account(account_db):
    result = register()

    assert result["userId"].startswith("usr_")
    assert result["fullName"] == "Example User"
    assert result["email"] == EMAIL
    assert result["emailVerified"] is False
    assert result["simulated"] is False
    assert result["deviceId"] is None
    assert result["circleId"] is None
    assert "password" not in result
    assert "password_hash" not in result


def test_password_stored_as_hash(account_db):
    result = register()

    with closing(database.get_connection()) as conn:
        row = conn.execute(
            """
            SELECT password_hash
            FROM account_credentials
            WHERE user_id = ?
            """,
            (result["userId"],),
        ).fetchone()

    assert row[0].startswith("$argon2id$")
    assert row[0] != PASSWORD


def test_duplicate_normalized_email(account_db):
    register()

    with pytest.raises(accounts.AccountError) as exc:
        register(email=" ACCOUNT@EXAMPLE.TEST ")

    assert exc.value.code == "EMAIL_ALREADY_REGISTERED"

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0] == 1


@pytest.mark.parametrize(
    "email",
    [
        "",
        "not-an-email",
        "a@b",
        "a..b@example.test",
        "a@-example.test",
    ],
)
def test_invalid_email(account_db, email):
    with pytest.raises(accounts.AccountError) as exc:
        register(email=email)

    assert exc.value.code == "INVALID_EMAIL"


def test_password_mismatch(account_db):
    with pytest.raises(accounts.AccountError) as exc:
        register(confirm_password="different-password")

    assert exc.value.code == "PASSWORD_MISMATCH"


def test_short_password(account_db):
    with pytest.raises(accounts.AccountError) as exc:
        register(
            password="short",
            confirm_password="short",
        )

    assert exc.value.code == "INVALID_PASSWORD"


def test_invalid_name(account_db):
    with pytest.raises(accounts.AccountError) as exc:
        register(full_name="   ")

    assert exc.value.code == "INVALID_NAME"


def test_login_and_session(account_db):
    account = register()
    session = login(email=EMAIL.upper())

    assert session["userId"] == account["userId"]
    assert session["tokenType"] == "Bearer"
    assert session["expiresIn"] == 3600

    identity = accounts.get_account_session(
        session["accessToken"]
    )

    expected_identity = {
        **account,
        "memberId": None,
        "membershipStatus": None,
        "deviceStatus": None,
        "circleTrustStatus": None,
        "verificationAccessGranted": False,
    }

    assert identity == expected_identity
    assert "accessToken" not in identity


def test_wrong_password_refused(account_db):
    register()

    with pytest.raises(accounts.AccountError) as exc:
        login(password="wrong-password")

    assert exc.value.code == "INVALID_CREDENTIALS"


def test_unknown_email_refused(account_db):
    with pytest.raises(accounts.AccountError) as exc:
        login(email="unknown@example.test")

    assert exc.value.code == "INVALID_CREDENTIALS"


def test_session_token_stored_as_hash(account_db):
    register()
    token = login()["accessToken"]

    with closing(database.get_connection()) as conn:
        digest = conn.execute(
            "SELECT token_hash FROM account_sessions"
        ).fetchone()[0]

    assert digest != token

    assert digest == hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()


def test_logout_revokes_session(account_db):
    register()
    token = login()["accessToken"]

    assert accounts.logout_account(token) == {
        "signedOut": True
    }

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(token)

    assert exc.value.code == "UNAUTHENTICATED"


def test_logout_is_idempotent(account_db):
    register()
    token = login()["accessToken"]

    accounts.logout_account(token)

    assert accounts.logout_account(token) == {
        "signedOut": True
    }


def test_expired_session(account_db, monkeypatch):
    register()

    initial = datetime.now(timezone.utc)

    monkeypatch.setattr(
        accounts, "_now", lambda: initial
    )

    token = login()["accessToken"]

    monkeypatch.setattr(
        accounts,
        "_now",
        lambda: initial + timedelta(hours=1),
    )

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(token)

    assert exc.value.code == "UNAUTHENTICATED"


def test_auth_version_invalidates_session(account_db):
    result = register()
    token = login()["accessToken"]

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE account_credentials
            SET auth_version = auth_version + 1
            WHERE user_id = ?
            """,
            (result["userId"],),
        )

    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session(token)

    assert exc.value.code == "UNAUTHENTICATED"


def test_invalid_token(account_db):
    with pytest.raises(accounts.AccountError) as exc:
        accounts.get_account_session("invalid-token")

    assert exc.value.code == "UNAUTHENTICATED"


def test_demo_mode_refuses_registration(
    account_db, monkeypatch
):
    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    with pytest.raises(accounts.AccountError) as exc:
        register()

    assert exc.value.code == "ACCOUNT_MODE_UNAVAILABLE"


def test_registration_does_not_grant_trust(account_db):
    register()

    with closing(database.get_connection()) as conn:
        for table in ("devices", "circle_members"):
            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0


def test_reinitialization_preserves_account(account_db):
    account = register()

    database.initialize_database()

    assert login()["userId"] == account["userId"]


def test_concurrent_registration(account_db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    barrier = Barrier(2)

    def attempt():
        barrier.wait(timeout=10)

        try:
            register()
            return "CREATED"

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
        "CREATED",
        "EMAIL_ALREADY_REGISTERED",
    ]

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0] == 1

        assert conn.execute(
            "SELECT COUNT(*) FROM account_credentials"
        ).fetchone()[0] == 1


def test_concurrent_password_changes(account_db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    register()

    tokens = [
        login()["accessToken"],
        login()["accessToken"],
    ]

    passwords = [
        "Concurrent-Replacement-Password-One",
        "Concurrent-Replacement-Password-Two",
    ]

    barrier = Barrier(2)

    def attempt(index):
        barrier.wait(timeout=10)

        try:
            accounts.change_account_password(
                token=tokens[index],
                current_password=PASSWORD,
                new_password=passwords[index],
                confirm_password=passwords[index],
            )

            return "CHANGED"

        except accounts.AccountError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(attempt, range(2))
        )

    assert results.count("CHANGED") == 1

    winner = results.index("CHANGED")
    loser = 1 - winner

    assert results[loser] in (
        "UNAUTHENTICATED",
        "INVALID_CURRENT_PASSWORD",
    )

    assert login(
        password=passwords[winner]
    )["accessToken"]

    with pytest.raises(accounts.AccountError):
        login(password=passwords[loser])

    for token in tokens:
        with pytest.raises(accounts.AccountError):
            accounts.get_account_session(token)
