import sqlite3

from datetime import datetime
from typing import Protocol

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PublicKey,
)


class IdentityService(Protocol):
    """
    Person 3's interface to Person 1's authoritative
    identity, device trust and signing services.

    This interface does not implement authentication,
    device registration or private key management.
    """

    def get_device_public_key(
            self,
            device_id: str,
            connection: sqlite3.Connection | None = None,
    ) -> Ed25519PublicKey | None:
        """
        Retrieve the authoritative device public key.

        Return None when the device does not exist.
        Registry and infrastructure failures must propagate.
        """
        ...

    def is_device_trusted_at(
        self,
        device_id: str,
        checked_at: datetime,
        connection: sqlite3.Connection | None = None,
    ) -> bool:
        """Check historical device trust."""
        ...

    def is_device_trusted_now(
        self,
        device_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> bool:
        """Check current authoritative device trust."""
        ...

    def is_circle_device_trusted_now(
        self,
        *,
        device_id: str,
        circle_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> bool:
        """Check current trust in the authoritative request circle."""
        ...

    def is_circle_device_trusted_at(
        self,
        *,
        device_id: str,
        circle_id: str,
        checked_at: datetime,
        connection: sqlite3.Connection | None = None,
    ) -> bool:
        """Check historical trust in the authoritative request circle."""
        ...

    def capture_historical_trust_reference(
        self,
        *,
        user_id: str,
        member_id: str,
        circle_id: str,
        device_id: str,
        connection: sqlite3.Connection,
    ) -> dict:
        """Capture authoritative trust inside the protected transaction."""
        ...

    def sign_as_device(
        self,
        *,
        authenticated_user_id: str,
        device_id: str,
        circle_id: str,
        payload: dict,
        connection: sqlite3.Connection | None = None,
    ) -> str:
        """
        Return a Base64-encoded Ed25519 signature.

        Person 1's implementation must enforce
        authenticated ownership, active circle membership and device trust.
        """
        ...
