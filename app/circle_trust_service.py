"""Shared circle-specific device trust interfaces.

These interfaces do not replace the global device registry.

Trust establishes foundation-level prerequisites only.
It does not establish request-specific authorization,
signature validity or credential readiness.
"""

from contextlib import closing, contextmanager
from datetime import datetime

from app import clock
from app import database
from app import device_registry
from app import membership_service
from app import circle_device_trust as trust


@contextmanager
def _read(connection=None):
    if connection is not None:
        if not connection.in_transaction:
            raise ValueError(
                "Active caller-owned transaction required."
            )

        yield connection
        return

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")
        yield conn


def _require_id(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Valid {field} required.")

    return value


def _require_time(checked_at):
    if (
        not isinstance(checked_at, datetime)
        or checked_at.utcoffset() is None
    ):
        raise ValueError(
            "Timezone-aware datetime required."
        )

    if checked_at > clock.now():
        raise ValueError(
            "Future trust queries are not supported."
        )

    return checked_at


def _resolve_binding(conn, device_id, circle_id):
    device = device_registry.get_device_by_id(
        device_id,
        connection=conn,
    )

    if device is None:
        return None

    member = membership_service.get_membership(
        circle_id=circle_id,
        user_id=device["ownerId"],
        connection=conn,
    )

    if member is None:
        return None

    if (
        member["circleId"] != circle_id
        or member["userId"] != device["ownerId"]
    ):
        raise trust.CircleDeviceTrustError(
            "Inconsistent membership binding."
        )

    return device, member


def is_device_trusted_now(
    *,
    device_id,
    circle_id,
    connection=None,
) -> bool:
    """Check current combined circle-specific trust."""

    _require_id(device_id, "device ID")
    _require_id(circle_id, "circle ID")

    with _read(connection) as conn:
        binding = _resolve_binding(
            conn,
            device_id,
            circle_id,
        )

        if binding is None:
            return False

        device, member = binding

        return trust.is_circle_device_trusted_now(
            circle_id=circle_id,
            member_id=member["memberId"],
            user_id=device["ownerId"],
            device_id=device_id,
            connection=conn,
        )


def is_device_trusted_at(
    *,
    device_id,
    circle_id,
    checked_at,
    connection=None,
) -> bool:
    """Check historical combined circle-specific trust."""

    _require_id(device_id, "device ID")
    _require_id(circle_id, "circle ID")
    _require_time(checked_at)

    with _read(connection) as conn:
        binding = _resolve_binding(
            conn,
            device_id,
            circle_id,
        )

        if binding is None:
            return False

        device, member = binding

        return trust.is_circle_device_trusted_at(
            circle_id=circle_id,
            member_id=member["memberId"],
            user_id=device["ownerId"],
            device_id=device_id,
            checked_at=checked_at,
            connection=conn,
        )


def _member_devices(conn, member_id, circle_id):
    member = membership_service.get_member_by_id(
        member_id,
        connection=conn,
    )

    if member is None:
        return []

    if member["circleId"] != circle_id:
        return []

    devices = device_registry.get_user_devices(
        member["userId"],
        connection=conn,
    )

    for device in devices:
        if device["ownerId"] != member["userId"]:
            raise trust.CircleDeviceTrustError(
                "Inconsistent device ownership."
            )

    return devices


def has_trusted_device(
    *,
    member_id,
    circle_id,
    connection=None,
) -> bool:
    """Check whether a member has a currently trusted device."""

    _require_id(member_id, "membership ID")
    _require_id(circle_id, "circle ID")

    with _read(connection) as conn:
        devices = _member_devices(
            conn,
            member_id,
            circle_id,
        )

        found = False

        for device in devices:
            trusted = is_device_trusted_now(
                device_id=device["deviceId"],
                circle_id=circle_id,
                connection=conn,
            )

            if trusted:
                found = True

        return found


def has_trusted_device_at(
    *,
    member_id,
    circle_id,
    checked_at,
    connection=None,
) -> bool:
    """Check historical trusted-device availability."""

    _require_id(member_id, "membership ID")
    _require_id(circle_id, "circle ID")
    _require_time(checked_at)

    with _read(connection) as conn:
        devices = _member_devices(
            conn,
            member_id,
            circle_id,
        )

        found = False

        for device in devices:
            trusted = is_device_trusted_at(
                device_id=device["deviceId"],
                circle_id=circle_id,
                checked_at=checked_at,
                connection=conn,
            )

            if trusted:
                found = True

        return found
