
"""Connect Person 1's membership and device services to Person 5's policy layer."""

import sqlite3
import logging
from collections.abc import Mapping, Iterable

from app import device_registry, membership_service
from app.integration_adapters import (
    IdentityServiceAdapter,
    MembershipServiceAdapter,
)

from ..models.policy_models import (
    VALID_PERMISSIONS,
    VALID_ROLES,
    DependencyUnavailable,
    InconsistentRecord,
    MemberRecord,
)

logger = logging.getLogger(__name__)


def _to_member_record(record: object) -> MemberRecord:
    """Convert Person 1's membership dictionary into Person 5's typed record.

    Person 1 owns the original membership data, so we adapt its camelCase
    field names rather than changing the membership service itself.
    """

    if not isinstance(record, Mapping):
        raise InconsistentRecord("Membership service returned an invalid record")

    required_fields = (
        "memberId",
        "circleId",
        "userId",
        "status",
        "roles",
        "permissions",
    )

    if any(field not in record for field in required_fields):
        raise InconsistentRecord("Membership record is missing required fields")

    roles = record["roles"]
    permissions = record["permissions"]

    if not isinstance(roles, (list, tuple, set, frozenset)):
        raise InconsistentRecord("Membership roles have an invalid format")

    if not isinstance(permissions, (list, tuple, set, frozenset)):
        raise InconsistentRecord("Membership permissions have an invalid format")

    if not all(isinstance(value, str) for value in roles):
        raise InconsistentRecord("Membership contains an invalid role")

    if not all(isinstance(value, str) for value in permissions):
        raise InconsistentRecord("Membership contains an invalid permission")

    unknown_roles = set(roles) - VALID_ROLES
    unknown_permissions = set(permissions) - VALID_PERMISSIONS

    if unknown_roles or unknown_permissions:
        logger.warning(
            "Ignoring unknown membership values for %s: roles=%s permissions=%s",
            record["memberId"],
            sorted(unknown_roles),
            sorted(unknown_permissions),
        )

    try:
        return MemberRecord(
            member_id=record["memberId"],
            circle_id=record["circleId"],
            user_id=record["userId"],
            status=record["status"],
            roles=frozenset(roles) & VALID_ROLES,
            permissions=frozenset(permissions) & VALID_PERMISSIONS,
        )
    except (TypeError, ValueError) as exc:
        raise InconsistentRecord(
            "Membership record failed Person 5 model validation"
        ) from exc


def _device_identifier(device: object) -> str:
    """Read the device ID from Person 1's device record.

    Person 1 currently returns dictionaries with a deviceId field.
    Supporting device_id as well keeps this adapter compatible with
    the snake_case record format used by Person 5's interfaces.
    """

    if isinstance(device, Mapping):
        value = device.get("deviceId", device.get("device_id"))
    else:
        value = getattr(device, "device_id", None)

    if not isinstance(value, str) or not value.strip():
        raise InconsistentRecord("Device record has no valid device ID")

    return value


def _raise_device_dependency_error(exc: device_registry.DeviceRegistryError):
    """Translate device-service failures into Person 5's policy exceptions.

    SQLite errors are deliberately not caught here. They must reach the
    transaction owner unchanged so the caller can roll back correctly.
    """

    if isinstance(exc, device_registry.UnknownDeviceError):
        raise InconsistentRecord(
            "Device registry returned a device that no longer exists"
        ) from exc

    raise DependencyUnavailable(
        "Device trust information could not be retrieved"
    ) from exc


class FoundationPolicyAdapter(IdentityServiceAdapter, MembershipServiceAdapter):
    """Provide Person 5 with the membership and device interfaces it needs.

    The existing Person 3 adapters are reused for their shared identity
    operations. The methods below add the membership conversion and device
    handling required by Person 5.
    """

    def get_member_by_id(self, member_id, connection=None):
        """Return one membership as a Person 5 MemberRecord, or None."""

        record = membership_service.get_member_by_id(
            member_id,
            connection=connection,
        )

        if record is None:
            return None

        member = _to_member_record(record)

        if member.member_id != member_id:
            raise InconsistentRecord(
                "Membership ID does not match the requested ID"
            )

        return member

    def get_membership(self, circle_id, user_id, connection=None):
        """Return the user's membership in a circle as a MemberRecord, or None."""

        record = membership_service.get_membership(
            circle_id=circle_id,
            user_id=user_id,
            connection=connection,
        )

        if record is None:
            return None

        member = _to_member_record(record)

        if member.circle_id != circle_id or member.user_id != user_id:
            raise InconsistentRecord(
                "Membership does not match the requested circle and user"
            )

        return member



    def get_circle_members(self, circle_id, connection=None):
        """Return all memberships in a circle without filtering their statuses."""

        records = membership_service.get_circle_members(
            circle_id,
            connection=connection,
        )

        if not isinstance(records, list):
            raise InconsistentRecord(
                "Membership service returned an invalid member list"
            )

        members = []

        for record in records:
            member = _to_member_record(record)

            if member.circle_id != circle_id:
                raise InconsistentRecord(
                    "Membership belongs to a different circle"
                )

            members.append(member)

        return members


    def get_user_devices(
    self,
    user_id: str,
    connection: sqlite3.Connection | None = None,
) -> Iterable[object]:
        """Return a validated list of the user's registered devices."""

        try:
            records = device_registry.get_user_devices(
                user_id,
                connection=connection,
            )
        except sqlite3.Error:
            raise
        except device_registry.DeviceRegistryError as exc:
            _raise_device_dependency_error(exc)

        if not isinstance(records, list):
            raise InconsistentRecord(
                "Device registry returned an invalid device collection"
            )

        return records

    def device_belongs_to_user(
        self,
        device_id: str,
        user_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> bool:
        """Check ownership using the authoritative device registry."""

        try:
            result = device_registry.device_belongs_to_user(
                device_id,
                user_id,
                connection=connection,
            )
        except sqlite3.Error:
            raise
        except device_registry.DeviceRegistryError as exc:
            _raise_device_dependency_error(exc)

        if type(result) is not bool:
            raise DependencyUnavailable(
                "Device ownership check returned an invalid result"
            )

        return result

    def is_device_trusted_now(
        self,
        device_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> bool:
        """Check current trust, including compromise and revocation."""

        try:
            result = device_registry.is_device_trusted_now(
                device_id,
                connection=connection,
            )
        except sqlite3.Error:
            raise
        except device_registry.DeviceRegistryError as exc:
            _raise_device_dependency_error(exc)

        if type(result) is not bool:
            raise DependencyUnavailable(
                "Device trust check returned an invalid result"
            )

        return result


    def has_trusted_device(self, user_id, checked_at, connection=None):
        """Check whether at least one of the user's devices was trusted at a time.

        A confirmed trusted device is sufficient, even if another device's
        historical trust information is unavailable.

        If no device is confirmed trusted and at least one device's history
        cannot be checked, the result is unavailable rather than False.
        """

        try:
            devices = device_registry.get_user_devices(
                user_id,
                connection=connection,
            )
        except sqlite3.Error:
            raise
        except device_registry.DeviceRegistryError as exc:
            _raise_device_dependency_error(exc)

        if devices is None or isinstance(devices, (str, bytes)):
            raise InconsistentRecord(
                "Device registry returned an invalid device collection"
            )

        try:
            devices = list(devices)
        except TypeError as exc:
            raise InconsistentRecord(
                "Device registry returned an invalid device collection"
            ) from exc

        history_unavailable = False

        for device in devices:
            device_id = _device_identifier(device)

            # Confirm ownership rather than trusting the contents of a
            # returned device record on their own.
            try:
                belongs_to_user = device_registry.device_belongs_to_user(
                    device_id,
                    user_id,
                    connection=connection,
                )
            except sqlite3.Error:
                raise
            except device_registry.DeviceRegistryError as exc:
                _raise_device_dependency_error(exc)

            if type(belongs_to_user) is not bool:
                raise DependencyUnavailable(
                    "Device ownership check returned an invalid result"
                )

            if not belongs_to_user:
                raise InconsistentRecord(
                    "Device registry returned a device belonging to another user"
                )

            try:
                trusted = device_registry.is_device_trusted_at(
                    device_id,
                    checked_at,
                    connection=connection,
                )
            except sqlite3.Error:
                raise
            except device_registry.TrustHistoryUnavailable:
                # Another device may still provide enough evidence.
                history_unavailable = True
                continue
            except device_registry.UnknownDeviceError as exc:
                raise InconsistentRecord(
                    "A listed device disappeared during historical trust checking"
                ) from exc
            except device_registry.DeviceRegistryError as exc:
                _raise_device_dependency_error(exc)

            if type(trusted) is not bool:
                raise DependencyUnavailable(
                    "Historical device trust check returned an invalid result"
                )

            if trusted:
                return True

        if history_unavailable:
            raise DependencyUnavailable(
                "No trusted device was confirmed because some trust history was unavailable"
            )

        return False


    def is_circle_device_trusted_now(
        self,
        *,
        device_id,
        circle_id,
        connection=None,
    ):
        """Check authoritative trust in the requested circle."""

        from app import circle_trust_service

        try:
            result = circle_trust_service.is_device_trusted_now(
                device_id=device_id,
                circle_id=circle_id,
                connection=connection,
            )
        except sqlite3.Error:
            raise
        except Exception as exc:
            raise DependencyUnavailable(
                "Circle-specific device trust unavailable"
            ) from exc

        if type(result) is not bool:
            raise DependencyUnavailable(
                "Invalid circle-specific device trust result"
            )

        return result

# Backward-compatible integration alias.
Person1PolicyAdapter = FoundationPolicyAdapter
