import sqlite3

from decisions.membership_service import (
    MembershipService,
)

from decisions.identity_service import (
    IdentityService,
)


def verify_authenticated_device(
    *,
    membership_service: MembershipService,
    identity_service: IdentityService,
    authenticated_user_id: str,
    device_id: str,
    circle_id: str,
    connection: sqlite3.Connection,
) -> bool:
    """
    Verify authenticated device ownership and
    authoritative current device trust.

    Reuse the caller's active transaction.
    """

    if not connection.in_transaction:
        raise ValueError("DEPENDENCY_UNAVAILABLE")

    device = membership_service.get_device(
        device_id,
        connection=connection,
    )

    if device is None:
        raise ValueError("DEVICE_NOT_FOUND")

    if device.get("deviceId") != device_id:
        raise ValueError("ACCESS_DENIED")

    if device.get("ownerId") != authenticated_user_id:
        raise ValueError("ACCESS_DENIED")

    if device.get("status") != "ACTIVE":
        raise ValueError("DEVICE_NOT_TRUSTED")

    if not isinstance(circle_id, str) or not circle_id.strip():
        raise ValueError("ACCESS_DENIED")

    if identity_service.is_circle_device_trusted_now(
        device_id=device_id,
        circle_id=circle_id,
        connection=connection,
    ) is not True:
        raise ValueError("DEVICE_NOT_TRUSTED")

    return True