"""Authoritative password-based account authentication.

Account sessions do not establish device or circle trust.
The seeded demonstration authentication remains separate.
"""

import hashlib
import os
import re
import secrets
import sqlite3

from contextlib import closing
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import uuid4

from app import database

from app.password_security import (
    PasswordValidationError,
    hash_password,
    verify_password,
)


SESSION_TTL_SECONDS = 3600

_EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"
)

_dummy_hash = None
_dummy_lock = RLock()


class AccountError(RuntimeError):
    def __init__(self, code, message, status_code):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _require_account_mode():
    demo_path = (
        database.BASE_DIR / "local-test-data" / "demo.db"
    ).resolve()

    if (
        os.environ.get("DEEPPROOF_DEMO_AUTH") == "1"
        or database.DATABASE_PATH.resolve() == demo_path
    ):
        raise AccountError(
            "ACCOUNT_MODE_UNAVAILABLE",
            "Account authentication is unavailable in the demo environment.",
            503,
        )


def _now():
    return datetime.now(timezone.utc)


def _stamp(value):
    return value.isoformat(
        timespec="microseconds"
    ).replace("+00:00", "Z")


def normalize_email(email):
    if not isinstance(email, str):
        raise AccountError(
            "INVALID_EMAIL", "Invalid email address.", 422
        )

    email = email.strip().lower()

    if len(email) > 254 or not _EMAIL_PATTERN.fullmatch(email):
        raise AccountError(
            "INVALID_EMAIL", "Invalid email address.", 422
        )

    local, domain = email.rsplit("@", 1)

    if (
        len(local) > 64
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or any(
            part.startswith("-")
            or part.endswith("-")
            or len(part) > 63
            for part in domain.split(".")
        )
    ):
        raise AccountError(
            "INVALID_EMAIL", "Invalid email address.", 422
        )

    return email


def normalize_name(name):
    if not isinstance(name, str):
        raise AccountError(
            "INVALID_NAME", "Invalid full name.", 422
        )

    name = name.strip()

    if (
        not 1 <= len(name) <= 120
        or not name.isprintable()
    ):
        raise AccountError(
            "INVALID_NAME",
            "Full name must contain 1 to 120 printable characters.",
            422,
        )

    return name


def _account_record(row):
    return {
        "userId": row["user_id"],
        "fullName": row["name"],
        "email": row["email"],
        "emailVerified": bool(row["email_verified"]),
        "deviceId": None,
        "circleId": None,
        "simulated": False,
    }


def _find_account(connection, user_id):
    return connection.execute(
        """
        SELECT a.*, u.name
        FROM account_credentials AS a
        JOIN users AS u ON u.id = a.user_id
        WHERE a.user_id = ?
        """,
        (user_id,),
    ).fetchone()


def _token_hash(token):
    if (
        not isinstance(token, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
    ):
        raise AccountError(
            "UNAUTHENTICATED",
            "Valid account session required.",
            401,
        )

    return hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()


def _invalid_credentials():
    return AccountError(
        "INVALID_CREDENTIALS",
        "Invalid email or password.",
        401,
    )


def _get_dummy_hash():
    global _dummy_hash

    with _dummy_lock:
        if _dummy_hash is None:
            _dummy_hash = hash_password(
                secrets.token_urlsafe(32)
            )

        return _dummy_hash


def register_account(
    *,
    full_name,
    email,
    password,
    confirm_password,
):
    _require_account_mode()

    name = normalize_name(full_name)
    email = normalize_email(email)

    if password != confirm_password:
        raise AccountError(
            "PASSWORD_MISMATCH",
            "Passwords do not match.",
            422,
        )

    try:
        password_hash = hash_password(password)
    except PasswordValidationError as exc:
        raise AccountError(
            "INVALID_PASSWORD", str(exc), 422
        ) from exc

    user_id = "usr_" + str(uuid4())
    stamp = _stamp(_now())

    with database.transaction() as conn:
        existing = conn.execute(
            """
            SELECT 1 FROM account_credentials
            WHERE email = ?
            """,
            (email,),
        ).fetchone()

        if existing is not None:
            raise AccountError(
                "EMAIL_ALREADY_REGISTERED",
                "An account with this email already exists.",
                409,
            )

        conn.execute(
            """
            INSERT INTO users (
                id, name, role, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (user_id, name, "member", stamp),
        )

        conn.execute(
            """
            INSERT INTO account_credentials (
                user_id,
                email,
                password_hash,
                email_verified,
                auth_version,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, 0, 1, ?, ?)
            """,
            (
                user_id,
                email,
                password_hash,
                stamp,
                stamp,
            ),
        )

        return _account_record(
            _find_account(conn, user_id)
        )


def login_account(*, email, password):
    _require_account_mode()

    try:
        email = normalize_email(email)
    except AccountError:
        raise _invalid_credentials() from None

    with closing(database.get_connection()) as conn:
        row = conn.execute(
            """
            SELECT a.*, u.name
            FROM account_credentials AS a
            JOIN users AS u ON u.id = a.user_id
            WHERE a.email = ?
            """,
            (email,),
        ).fetchone()

    if row is None:
        verify_password(
            password,
            _get_dummy_hash(),
        )
        raise _invalid_credentials()

    if not verify_password(
        password,
        row["password_hash"],
    ):
        raise _invalid_credentials()

    token = secrets.token_urlsafe(32)
    digest = _token_hash(token)

    with database.transaction() as conn:
        current = _find_account(
            conn, row["user_id"]
        )

        # Recheck after password verification to prevent
        # issuing a session against changed credentials.
        if (
            current is None
            or current["auth_version"] != row["auth_version"]
            or current["password_hash"] != row["password_hash"]
        ):
            raise _invalid_credentials()

        now = _now()
        created = _stamp(now)

        expiry = _stamp(
            now + timedelta(
                seconds=SESSION_TTL_SECONDS
            )
        )

        conn.execute(
            """
            INSERT INTO account_sessions (
                token_hash,
                user_id,
                auth_version,
                created_at,
                expires_at,
                revoked_at
            )
            VALUES (?, ?, ?, ?, ?, NULL)
            """,
            (
                digest,
                current["user_id"],
                current["auth_version"],
                created,
                expiry,
            ),
        )

        return {
            "accessToken": token,
            "tokenType": "Bearer",
            "expiresIn": SESSION_TTL_SECONDS,
            **_account_record(current),
        }


def _validate_session_device(connection, token_hash, user_id):
    """Reject unavailable or inconsistent bound devices."""

    binding = connection.execute(
        """
        SELECT
            b.device_id AS bound_device_id,
            a.device_id AS registered_device_id,
            d.id AS existing_device_id,
            d.owner_id,
            d.trust_status,
            d.compromised_at,
            c.device_id AS recognition_device_id,
            c.revoked_at

        FROM account_session_devices AS b

        LEFT JOIN account_devices AS a
            ON a.device_id = b.device_id

        LEFT JOIN devices AS d
            ON d.id = b.device_id

        LEFT JOIN account_device_credentials AS c
            ON c.device_id = b.device_id

        WHERE b.token_hash = ?
        """,
        (token_hash,),
    ).fetchone()

    if binding is None:
        return

    if (
        binding["registered_device_id"] is None
        or binding["existing_device_id"] is None
        or binding["owner_id"] != user_id
    ):
        raise AccountError(
            "DEVICE_BINDING_INVALID",
            "Invalid device association.",
            403,
        )

    if (
        binding["recognition_device_id"] is None
        or binding["revoked_at"] is not None
        or binding["trust_status"] not in (
            "active",
            "suspended",
        )
        or binding["compromised_at"] is not None
    ):
        raise AccountError(
            "DEVICE_UNAVAILABLE",
            "This device cannot be used.",
            403,
        )


def _session_account(connection, token):
    return _session_account_by_hash(
        connection,
        _token_hash(token),
    )


def _session_account_by_hash(connection, digest):
    """Internal lookup using a server-derived session reference.

    Never accept this reference as a public bearer credential.
    The caller owns the database connection and transaction.
    """

    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(c not in "0123456789abcdef" for c in digest)
    ):
        raise AccountError(
            "UNAUTHENTICATED",
            "Invalid internal session reference.",
            401,
        )

    row = connection.execute(
        """
        SELECT a.*, u.name
        FROM account_sessions AS s
        JOIN account_credentials AS a
            ON a.user_id = s.user_id
        JOIN users AS u
            ON u.id = a.user_id
        WHERE s.token_hash = ?
          AND s.revoked_at IS NULL
          AND s.expires_at > ?
          AND s.auth_version = a.auth_version
        """,
        (digest, _stamp(_now())),
    ).fetchone()

    if row is None:
        raise AccountError(
            "UNAUTHENTICATED",
            "Session missing, expired or revoked.",
            401,
        )

    _validate_session_device(
        connection,
        digest,
        row["user_id"],
    )

    return row



def _record_bound_device_activity(connection, token):
    """Record actual activity for an authenticated, bound device.

    The caller owns the write transaction. This operation does not
    establish trust or change historical trust evidence.
    """
    if not connection.in_transaction:
        raise RuntimeError("Active transaction required")

    account = _session_account(connection, token)
    observed_at = _stamp(_now())

    connection.execute(
        """
        UPDATE devices
        SET last_used = ?
        WHERE owner_id = ?
          AND compromised_at IS NULL
          AND trust_status IN ('active', 'suspended')
          AND id = (
              SELECT device_id
              FROM account_session_devices
              WHERE token_hash = ?
          )
          AND (
              last_used IS NULL
              OR julianday(last_used) < julianday(?)
          )
        """,
        (
            observed_at,
            account["user_id"],
            _token_hash(token),
            observed_at,
        ),
    )


def record_account_device_activity(token):
    """Record activity independently of read-only identity resolution."""
    _require_account_mode()

    with database.transaction() as connection:
        _record_bound_device_activity(connection, token)


def get_account_session(token):
    _require_account_mode()

    from app import account_identity_service

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        account = _session_account(conn, token)

        identity = account_identity_service.resolve_account_identity(
            token=token,
            connection=conn,
        )

        return {
            **_account_record(account),
            **identity,
        }


def logout_account(token):
    _require_account_mode()

    digest = _token_hash(token)

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE account_sessions
            SET revoked_at = ?
            WHERE token_hash = ?
              AND revoked_at IS NULL
            """,
            (_stamp(_now()), digest),
        )

    return {"signedOut": True}


def update_account_profile(*, token, full_name):
    """Edit only the authenticated account's basic profile."""
    _require_account_mode()

    name = normalize_name(full_name)

    with database.transaction() as conn:
        account = _session_account(conn, token)

        conn.execute(
            "UPDATE users SET name = ? WHERE id = ?",
            (name, account["user_id"]),
        )

        conn.execute(
            """
            UPDATE account_credentials
            SET updated_at = ?
            WHERE user_id = ?
            """,
            (_stamp(_now()), account["user_id"]),
        )

        return _account_record(
            _find_account(conn, account["user_id"])
        )


def change_account_password(
    *,
    token,
    current_password,
    new_password,
    confirm_password,
):
    """Change password and invalidate all existing sessions."""
    _require_account_mode()

    with closing(database.get_connection()) as conn:
        account = _session_account(conn, token)

    if not verify_password(
        current_password,
        account["password_hash"],
    ):
        raise AccountError(
            "INVALID_CURRENT_PASSWORD",
            "Current password is incorrect.",
            403,
        )

    if new_password != confirm_password:
        raise AccountError(
            "PASSWORD_MISMATCH",
            "Passwords do not match.",
            422,
        )

    if new_password == current_password:
        raise AccountError(
            "PASSWORD_UNCHANGED",
            "Choose a different password.",
            422,
        )

    try:
        new_hash = hash_password(new_password)
    except PasswordValidationError as exc:
        raise AccountError(
            "INVALID_PASSWORD", str(exc), 422
        ) from exc

    with database.transaction() as conn:
        current = _session_account(conn, token)

        if (
            current["user_id"] != account["user_id"]
            or current["auth_version"] != account["auth_version"]
            or current["password_hash"] != account["password_hash"]
        ):
            raise AccountError(
                "UNAUTHENTICATED",
                "Account credentials have changed.",
                401,
            )

        stamp = _stamp(_now())

        conn.execute(
            """
            UPDATE account_credentials
            SET password_hash = ?,
                auth_version = auth_version + 1,
                updated_at = ?
            WHERE user_id = ?
            """,
            (
                new_hash,
                stamp,
                current["user_id"],
            ),
        )

        conn.execute(
            """
            UPDATE account_sessions
            SET revoked_at = ?
            WHERE user_id = ?
              AND revoked_at IS NULL
            """,
            (stamp, current["user_id"]),
        )

    return {
        "passwordChanged": True,
        "signInRequired": True,
    }
