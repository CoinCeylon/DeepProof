"""Internal Phase 1 simulated signing.

Never expose as a generic HTTP endpoint.
"""

import base64
from contextlib import contextmanager
from hmac import compare_digest

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey
)

from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat
)

from app import database
from app import device_registry as registry
from app import membership_service as membership

from shared.canonical import canonical_serialize


class SigningUnavailable(RuntimeError):
    """Key material is absent or inconsistent."""


@contextmanager
def _transaction(connection):

    if connection is None:

        with database.transaction() as conn:
            yield conn

    else:

        if not connection.in_transaction:
            raise ValueError(
                "Active caller transaction required"
            )

        yield connection


def sign_as_device(
    *,
    authenticated_user_id: str,
    device_id: str,
    circle_id: str,
    payload: dict,
    connection=None
) -> str:

    """
    Create a simulated Ed25519 device signature.

    The caller must resolve the authenticated identity
    and circle_id from the authoritative request context.

    The caller must validate the request, action and policy.

    When supplying a connection, the caller must hold
    an active BEGIN IMMEDIATE transaction.

    This function does not independently commit,
    roll back or close a caller-owned connection.
    """

    # Validate authenticated identity.

    if (
        not isinstance(authenticated_user_id, str)
        or not authenticated_user_id.strip()
    ):
        raise PermissionError(
            "Authenticated user required"
        )

    # Validate the authoritative circle identifier.

    if (
        not isinstance(circle_id, str)
        or not circle_id.strip()
    ):
        raise ValueError(
            "Valid circle ID required"
        )

    # Ensure the payload references the signing device.

    if (
        not isinstance(payload, dict)
        or payload.get("deviceId") != device_id
    ):
        raise ValueError(
            "Payload device binding mismatch"
        )

    # Do not change the agreed signed evidence schema.
    # If circleId is already present, reject a mismatch.

    if "circleId" in payload:
        if payload["circleId"] != circle_id:
            raise ValueError(
                "Payload circle binding mismatch"
            )

    # Use the existing shared RFC 8785 implementation.

    message = canonical_serialize(payload)

    with _transaction(connection) as conn:

        # Validate device ownership.

        device = registry.get_device_by_id(
            device_id,
            conn
        )

        if (
            device is None
            or device["ownerId"] != authenticated_user_id
        ):
            raise PermissionError(
                "Device ownership mismatch"
            )

        # Validate membership in the actual request circle.

        if not membership.is_circle_member(
            circle_id,
            authenticated_user_id,
            conn
        ):
            raise PermissionError(
                "Active membership in the request circle required"
            )

        # Validate current device trust.

        if not registry.is_device_trusted_now(
            device_id,
            conn
        ):
            raise PermissionError(
                "Device is not currently trusted"
            )

        # Retrieve the existing simulated device key.

        row = conn.execute(
            """
            SELECT private_key
            FROM simulated_device_keys
            WHERE device_id = ?
            """,
            (device_id,)
        ).fetchone()

        if row is None:
            raise SigningUnavailable(
                "Simulated key not provisioned"
            )

        # Validate persistent key consistency.

        try:

            private = Ed25519PrivateKey.from_private_bytes(
                row[0]
            )

            public = registry.get_device_public_key(
                device_id,
                conn
            )

            if public is None or not compare_digest(
                private.public_key().public_bytes(
                    Encoding.Raw,
                    PublicFormat.Raw
                ),
                public.public_bytes(
                    Encoding.Raw,
                    PublicFormat.Raw
                )
            ):
                raise SigningUnavailable(
                    "Stored key mismatch"
                )

        except (
            ValueError,
            TypeError,
            registry.DeviceRegistryError
        ) as exc:

            raise SigningUnavailable(
                "Invalid stored key material"
            ) from exc

        # Return a standard Base64 Ed25519 signature.

        return base64.b64encode(
            private.sign(message)
        ).decode("ascii")
