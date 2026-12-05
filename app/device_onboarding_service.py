"""Account device registration and session association.

Registration alone does not establish circle-specific trust.
Signing keys remain server-side for the local prototype.
"""

import base64
import hashlib
import re
import secrets

from contextlib import closing
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PrivateFormat,
    PublicFormat,
    NoEncryption,
)

from app import database
from app import clock
from app import device_registry

from app import account_service as accounts


DEVICE_TYPES = frozenset({
    "mobile",
    "tablet",
    "desktop",
    "laptop",
    "other",
})


def _normalize_device_name(device_name):
    if not isinstance(device_name, str):
        raise accounts.AccountError(
            "INVALID_DEVICE_NAME",
            "Invalid device name.",
            422,
        )

    name = device_name.strip()

    if (
        not 1 <= len(name) <= 100
        or not name.isprintable()
    ):
        raise accounts.AccountError(
            "INVALID_DEVICE_NAME",
            "Device name must contain 1 to 100 printable characters.",
            422,
        )

    return name


def _normalize_device_type(device_type):
    if not isinstance(device_type, str):
        raise accounts.AccountError(
            "INVALID_DEVICE_TYPE",
            "Invalid device type.",
            422,
        )

    value = device_type.strip().lower()

    if value not in DEVICE_TYPES:
        raise accounts.AccountError(
            "INVALID_DEVICE_TYPE",
            "Unsupported device type.",
            422,
        )

    return value


def _device_credential_hash(credential):
    if (
        not isinstance(credential, str)
        or not re.fullmatch(
            r"[A-Za-z0-9_-]{43}",
            credential,
        )
    ):
        raise accounts.AccountError(
            "INVALID_DEVICE_CREDENTIAL",
            "Device recognition failed.",
            403,
        )

    return hashlib.sha256(
        credential.encode("ascii")
    ).hexdigest()


def _bound_device(connection, token):
    return connection.execute(
        """
        SELECT device_id
        FROM account_session_devices
        WHERE token_hash = ?
        """,
        (accounts._token_hash(token),),
    ).fetchone()


def _rotate_account_session(conn, token, account, device_id):
    """Rotate an account session and bind the replacement."""

    # Keep the original session expiry.
    old_token_hash = accounts._token_hash(token)

    previous_session = conn.execute(
        """
        SELECT expires_at
        FROM account_sessions
        WHERE token_hash = ?
        """,
        (old_token_hash,),
    ).fetchone()

    now = accounts._now()
    stamp = accounts._stamp(now)

    if previous_session["expires_at"] <= stamp:
        raise accounts.AccountError(
            "UNAUTHENTICATED",
            "Account session has expired.",
            401,
        )

    new_token = secrets.token_urlsafe(32)

    new_token_hash = accounts._token_hash(
        new_token
    )

    conn.execute(
        """
        UPDATE account_sessions
        SET revoked_at = ?
        WHERE token_hash = ?
          AND revoked_at IS NULL
        """,
        (stamp, old_token_hash),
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
            new_token_hash,
            account["user_id"],
            account["auth_version"],
            stamp,
            previous_session["expires_at"],
        ),
    )

    conn.execute(
        """
        INSERT INTO account_session_devices (
            token_hash,
            device_id,
            bound_at
        )
        VALUES (?, ?, ?)
        """,
        (
            new_token_hash,
            device_id,
            stamp,
        ),
    )

    return new_token, previous_session["expires_at"]


def register_account_device(
    *,
    token,
    device_name,
    device_type,
):
    accounts._require_account_mode()

    name = _normalize_device_name(device_name)
    kind = _normalize_device_type(device_type)

    device_id = "dev_" + str(uuid4())

    device_credential = secrets.token_urlsafe(32)

    credential_hash = _device_credential_hash(
        device_credential
    )

    with database.transaction() as conn:
        account = accounts._session_account(
            conn,
            token,
        )

        if _bound_device(conn, token) is not None:
            raise accounts.AccountError(
                "SESSION_DEVICE_ALREADY_BOUND",
                "This session already has a registered device.",
                409,
            )

        owner_id = account["user_id"]

        stamp = clock.format_internal_timestamp(clock.now())

        private_key = Ed25519PrivateKey.generate()

        private_bytes = private_key.private_bytes(
            Encoding.Raw,
            PrivateFormat.Raw,
            NoEncryption(),
        )

        public_bytes = (
            private_key.public_key().public_bytes(
                Encoding.Raw,
                PublicFormat.Raw,
            )
        )

        public_key = base64.b64encode(
            public_bytes
        ).decode("ascii")

        device_registry.initialize_device_keys(conn)

        conn.execute(
            """
            INSERT INTO devices (
                id,
                owner_id,
                device_name,
                device_type,
                trust_status,
                created_at,
                last_used,
                compromised_at,
                public_key
            )
            VALUES (?, ?, ?, ?, 'suspended', ?, NULL, NULL, ?)
            """,
            (
                device_id,
                owner_id,
                name,
                kind,
                stamp,
                public_key,
            ),
        )

        conn.execute(
            """
            INSERT INTO simulated_device_keys (
                device_id,
                private_key,
                provisioned_at
            )
            VALUES (?, ?, ?)
            """,
            (
                device_id,
                private_bytes,
                stamp,
            ),
        )

        conn.execute(
            """
            INSERT INTO device_trust_history (
                device_id,
                previous_status,
                new_status,
                effective_at,
                reason
            )
            VALUES (?, NULL, 'SUSPENDED', ?, ?)
            """,
            (
                device_id,
                stamp,
                "Registered account device awaiting onboarding",
            ),
        )

        conn.execute(
            """
            INSERT INTO account_devices (
                device_id,
                registered_at
            )
            VALUES (?, ?)
            """,
            (device_id, stamp),
        )

        new_token, expires_at = _rotate_account_session(
            conn,
            token,
            account,
            device_id,
        )

        conn.execute(
            """
            INSERT INTO account_device_credentials (
                device_id,
                credential_hash,
                created_at,
                revoked_at
            )
            VALUES (?, ?, ?, NULL)
            """,
            (
                device_id,
                credential_hash,
                accounts._stamp(accounts._now()),
            ),
        )

        device = device_registry.get_device_by_id(
            device_id,
            conn,
        )

        return {
            **device,
            "publicKey": public_key,
            "registrationStatus": "REGISTERED",
            "accessToken": new_token,
            "tokenType": "Bearer",
            "expiresAt": expires_at,
            "verificationAccessGranted": False,
            "deviceRecognitionCredential": device_credential,
            "circleTrustStatus": "NOT_APPROVED",
        }


def get_registered_account_devices(*, token):
    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        account = accounts._session_account(
            conn,
            token,
        )

        rows = conn.execute(
            """
            SELECT d.id
            FROM devices AS d
            JOIN account_devices AS a
                ON a.device_id = d.id
            WHERE d.owner_id = ?
            ORDER BY d.created_at, d.id
            """,
            (account["user_id"],),
        ).fetchall()

        return [
            device_registry.get_device_by_id(
                row["id"],
                conn,
            )
            for row in rows
        ]


def get_bound_account_device(*, token):
    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        account = accounts._session_account(
            conn,
            token,
        )

        binding = _bound_device(conn, token)

        if binding is None:
            return None

        device = device_registry.get_device_by_id(
            binding["device_id"],
            conn,
        )

        if (
            device is None
            or device["ownerId"] != account["user_id"]
        ):
            raise accounts.AccountError(
                "DEVICE_BINDING_INVALID",
                "Registered device binding is invalid.",
                403,
            )

        credential = conn.execute(
            """
            SELECT revoked_at
            FROM account_device_credentials
            WHERE device_id = ?
            """,
            (device["deviceId"],),
        ).fetchone()

        if (
            credential is None
            or credential["revoked_at"] is not None
            or device["status"] not in ("ACTIVE", "SUSPENDED")
            or device["compromisedAt"] is not None
        ):
            raise accounts.AccountError(
                "DEVICE_UNAVAILABLE",
                "This device cannot be used.",
                403,
            )

        return device


def bind_existing_account_device(
    *,
    token,
    device_id,
    device_credential,
):
    """Bind an owned device using its recognition credential.

    This establishes device association, not circle trust.
    """

    accounts._require_account_mode()

    credential_hash = _device_credential_hash(
        device_credential
    )

    if (
        not isinstance(device_id, str)
        or not re.fullmatch(
            r"dev_[0-9a-f-]{36}",
            device_id,
        )
    ):
        raise accounts.AccountError(
            "INVALID_DEVICE_CREDENTIAL",
            "Device recognition failed.",
            403,
        )

    with database.transaction() as conn:
        account = accounts._session_account(
            conn,
            token,
        )

        if _bound_device(conn, token) is not None:
            raise accounts.AccountError(
                "SESSION_DEVICE_ALREADY_BOUND",
                "This session already has a registered device.",
                409,
            )

        record = conn.execute(
            """
            SELECT
                d.id,
                d.owner_id,
                d.trust_status,
                d.compromised_at,
                c.credential_hash,
                c.revoked_at

            FROM devices AS d

            JOIN account_devices AS a
                ON a.device_id = d.id

            JOIN account_device_credentials AS c
                ON c.device_id = d.id

            WHERE d.id = ?
            """,
            (device_id,),
        ).fetchone()

        if (
            record is None
            or record["owner_id"] != account["user_id"]
            or record["revoked_at"] is not None
            or not secrets.compare_digest(
                record["credential_hash"],
                credential_hash,
            )
        ):
            raise accounts.AccountError(
                "INVALID_DEVICE_CREDENTIAL",
                "Device recognition failed.",
                403,
            )

        if (
            record["trust_status"].upper()
            not in ("ACTIVE", "SUSPENDED")
            or record["compromised_at"] is not None
        ):
            raise accounts.AccountError(
                "DEVICE_UNAVAILABLE",
                "This device cannot be used.",
                403,
            )

        new_token, expires_at = _rotate_account_session(
            conn,
            token,
            account,
            device_id,
        )

        return {
            "accessToken": new_token,
            "tokenType": "Bearer",
            "expiresAt": expires_at,
            "device": device_registry.get_device_by_id(
                device_id,
                conn,
            ),
            "verificationAccessGranted": False,
        }


def report_account_device_compromised(
    *,
    token,
    device_id,
):
    """Report an owned device and revoke its authentication access.

    Historical signing evidence and public keys remain intact.
    """

    accounts._require_account_mode()

    if (
        not isinstance(device_id, str)
        or not re.fullmatch(
            r"dev_[0-9a-f-]{36}",
            device_id,
        )
    ):
        raise accounts.AccountError(
            "DEVICE_NOT_FOUND",
            "Registered device was not found.",
            404,
        )

    with database.transaction() as conn:
        account = accounts._session_account(
            conn,
            token,
        )

        owned_device = conn.execute(
            """
            SELECT d.id
            FROM devices AS d

            JOIN account_devices AS a
                ON a.device_id = d.id

            WHERE d.id = ?
              AND d.owner_id = ?
            """,
            (
                device_id,
                account["user_id"],
            ),
        ).fetchone()

        if owned_device is None:
            raise accounts.AccountError(
                "DEVICE_NOT_FOUND",
                "Registered device was not found.",
                404,
            )

        device = device_registry.get_device_by_id(
            device_id,
            conn,
        )

        if device["status"] == "REVOKED":
            raise accounts.AccountError(
                "DEVICE_UNAVAILABLE",
                "This device has already been revoked.",
                409,
            )

        # Global registry owns trust event ordering.

        changed = device_registry.mark_device_compromised(
            device_id,
            account["user_id"],
            connection=conn,
        )

        stamp = accounts._stamp(
            accounts._now()
        )

        conn.execute(
            """
            UPDATE account_device_credentials
            SET revoked_at = ?
            WHERE device_id = ?
              AND revoked_at IS NULL
            """,
            (
                stamp,
                device_id,
            ),
        )

        revoked_sessions = conn.execute(
            """
            UPDATE account_sessions
            SET revoked_at = ?
            WHERE revoked_at IS NULL
              AND token_hash IN (
                  SELECT token_hash
                  FROM account_session_devices
                  WHERE device_id = ?
              )
            """,
            (
                stamp,
                device_id,
            ),
        ).rowcount

        current_binding = _bound_device(
            conn,
            token,
        )

        current_session_invalidated = (
            current_binding is not None
            and current_binding["device_id"] == device_id
        )

        return {
            "device": device_registry.get_device_by_id(
                device_id,
                conn,
            ),
            "changed": changed,
            "revokedSessions": revoked_sessions,
            "sessionInvalidated": current_session_invalidated,
        }
