"""Backend-only authoritative historical trust references.

References must be captured inside the protected transaction
and persisted atomically alongside the corresponding evidence.

A reference is not a bearer credential or a substitute for
signature verification, authentication or policy evaluation.
"""

from app import clock
from app import device_registry
from app import membership_service
from app import circle_device_trust


REFERENCE_SCHEMA_VERSION = 1


class HistoricalTrustError(RuntimeError):
    """Authoritative historical trust cannot be established."""


class HistoricalTrustNotGranted(HistoricalTrustError):
    """The requested identity does not currently have trust."""


class HistoricalTrustUnavailable(HistoricalTrustError):
    """Required authoritative records are inconsistent or absent."""


def _require_identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Non-empty identifier required.")


def _require_transaction(connection):
    if connection is None or not connection.in_transaction:
        raise ValueError(
            "Active caller-owned transaction required."
        )


def capture_historical_trust_reference(
    *,
    user_id: str,
    member_id: str,
    circle_id: str,
    device_id: str,
    connection,
) -> dict:
    """Capture current authoritative trust event references.

    The caller must resolve and revalidate authenticated identity
    and hold a BEGIN IMMEDIATE transaction for evidence acceptance.

    This function never commits, rolls back or closes the caller's
    connection. It accepts no client-supplied observation timestamp.
    """

    _require_transaction(connection)

    for value in (
        user_id,
        member_id,
        circle_id,
        device_id,
    ):
        _require_identifier(value)

    observed_at = clock.now()

    observed_stamp = clock.format_internal_timestamp(
        observed_at
    )

    device = device_registry.get_device_by_id(
        device_id,
        connection=connection,
    )

    if device is None:
        raise HistoricalTrustNotGranted(
            "Device is not registered."
        )

    if device["ownerId"] != user_id:
        raise HistoricalTrustNotGranted(
            "Device ownership does not match."
        )

    member = membership_service.get_member_by_id(
        member_id,
        connection=connection,
    )

    if (
        member is None
        or member["userId"] != user_id
        or member["circleId"] != circle_id
        or member["status"] != "ACTIVE"
    ):
        raise HistoricalTrustNotGranted(
            "Active matching membership is required."
        )

    if (
        device["status"] != "ACTIVE"
        or device["compromisedAt"] is not None
    ):
        raise HistoricalTrustNotGranted(
            "An active uncompromised device is required."
        )

    if not circle_device_trust.is_circle_device_trusted_at(
        circle_id=circle_id,
        member_id=member_id,
        user_id=user_id,
        device_id=device_id,
        checked_at=observed_at,
        connection=connection,
    ):
        raise HistoricalTrustNotGranted(
            "Circle-specific trust is required."
        )

    global_history = device_registry.get_device_trust_history(
        device_id,
        connection=connection,
    )

    circle_history = (
        circle_device_trust.get_circle_device_trust_history(
            circle_id,
            device_id,
            connection=connection,
        )
    )

    membership_history = (
        membership_service.get_membership_history(
            member_id,
            connection=connection,
        )
    )

    if not (
        global_history
        and circle_history
        and membership_history
    ):
        raise HistoricalTrustUnavailable(
            "Required trust event history is missing."
        )


    _validate_global_history(
        device,
        global_history,
    )

    _validate_membership_history(
        member,
        membership_history,
    )

    global_event = global_history[-1]
    circle_event = circle_history[-1]
    membership_event = membership_history[-1]

    if (
        global_event["new_status"] != "ACTIVE"
        or circle_event["newStatus"] != "TRUSTED"
        or membership_event["membership"] != member
    ):
        raise HistoricalTrustUnavailable(
            "Current trust differs from its history."
        )

    event_times = (
        device_registry._parse(
            global_event["effective_at"]
        ),
        circle_device_trust._parse_timestamp(
            circle_event["effectiveAt"]
        ),
        clock.parse_internal_timestamp(
            membership_event["effectiveAt"]
        ),
    )

    if any(
        event_time > observed_at
        for event_time in event_times
    ):
        raise HistoricalTrustUnavailable(
            "Trust history extends beyond the observation."
        )

    event_ids = (
        global_event["event_id"],
        circle_event["eventId"],
        membership_event["eventId"],
    )

    if any(
        type(event_id) is not int or event_id <= 0
        for event_id in event_ids
    ):
        raise HistoricalTrustUnavailable(
            "Invalid authoritative event identifier."
        )

    return {
        "schemaVersion": REFERENCE_SCHEMA_VERSION,
        "userId": user_id,
        "memberId": member_id,
        "circleId": circle_id,
        "deviceId": device_id,
        "deviceTrustEventId": event_ids[0],
        "circleTrustEventId": event_ids[1],
        "membershipEventId": event_ids[2],
        "observedAt": observed_stamp,
    }


REFERENCE_FIELDS = frozenset({
    "schemaVersion",
    "userId",
    "memberId",
    "circleId",
    "deviceId",
    "deviceTrustEventId",
    "circleTrustEventId",
    "membershipEventId",
    "observedAt",
})


def _select_referenced_event(
    *,
    history,
    event_id,
    id_field,
    time_field,
    parser,
    observed_at,
):
    if not history:
        raise HistoricalTrustUnavailable(
            "Required event history is unavailable."
        )

    selected = None
    previous_key = None

    for event in history:
        instant = parser(event[time_field])

        key = (
            instant,
            event[id_field],
        )

        if previous_key is not None and key <= previous_key:
            raise HistoricalTrustUnavailable(
                "Inconsistent historical event ordering."
            )

        previous_key = key

        if event[id_field] == event_id:
            selected = event

            if instant > observed_at:
                return None

        elif (
            selected is not None
            and instant < observed_at
        ):
            # A newer event was already effective before
            # the claimed authoritative observation.
            return None

    if selected is None:
        raise HistoricalTrustUnavailable(
            "Referenced historical event is unavailable."
        )

    return selected


def validate_historical_trust_reference(
    *,
    reference: dict,
    user_id: str,
    member_id: str,
    circle_id: str,
    device_id: str,
    connection,
) -> bool:
    """Validate a backend-persisted historical trust reference.

    The reference must originate from authoritative evidence
    storage. This function does not authenticate arbitrary
    reference dictionaries supplied by clients.

    The caller independently verifies evidence binding,
    signatures, acceptance records and policy requirements.

    Later compromise or membership suspension does not
    automatically invalidate an earlier trusted observation.
    """

    _require_transaction(connection)

    for identifier in (
        user_id,
        member_id,
        circle_id,
        device_id,
    ):
        _require_identifier(identifier)

    if not isinstance(reference, dict):
        return False

    if set(reference) != REFERENCE_FIELDS:
        return False

    if (
        type(reference["schemaVersion"]) is not int
        or reference["schemaVersion"]
        != REFERENCE_SCHEMA_VERSION
    ):
        return False

    expected = {
        "userId": user_id,
        "memberId": member_id,
        "circleId": circle_id,
        "deviceId": device_id,
    }

    if any(
        reference[field] != value
        for field, value in expected.items()
    ):
        return False

    for field in (
        "deviceTrustEventId",
        "circleTrustEventId",
        "membershipEventId",
    ):
        value = reference[field]

        if type(value) is not int or value <= 0:
            return False

    try:
        observed_at = clock.parse_internal_timestamp(
            reference["observedAt"]
        )

        if clock.format_internal_timestamp(
            observed_at
        ) != reference["observedAt"]:
            return False

    except (TypeError, ValueError):
        return False

    if observed_at > clock.now():
        return False

    device = device_registry.get_device_by_id(
        device_id,
        connection=connection,
    )

    member = membership_service.get_member_by_id(
        member_id,
        connection=connection,
    )

    if device is None or member is None:
        raise HistoricalTrustUnavailable(
            "Authoritative identity records are missing."
        )

    if (
        device["ownerId"] != user_id
        or member["userId"] != user_id
        or member["circleId"] != circle_id
    ):
        return False

    if observed_at < device_registry._parse(
        device["registeredAt"]
    ):
        return False

    approval = (
        circle_device_trust.get_circle_device_trust(
            circle_id,
            device_id,
            connection=connection,
        )
    )

    if approval is None:
        raise HistoricalTrustUnavailable(
            "Circle device trust record is missing."
        )

    if approval["memberId"] != member_id:
        return False

    global_history = (
        device_registry.get_device_trust_history(
            device_id,
            connection=connection,
        )
    )

    circle_history = (
        circle_device_trust.get_circle_device_trust_history(
            circle_id,
            device_id,
            connection=connection,
        )
    )

    membership_history = (
        membership_service.get_membership_history(
            member_id,
            connection=connection,
        )
    )

    if not (
        global_history
        and circle_history
        and membership_history
    ):
        raise HistoricalTrustUnavailable(
            "Authoritative history is missing."
        )

    if (
        global_history[-1]["new_status"]
        != device["status"]
        or membership_history[-1]["membership"]
        != member
    ):
        raise HistoricalTrustUnavailable(
            "Current state differs from authoritative history."
        )


    _validate_global_history(
        device,
        global_history,
    )

    _validate_membership_history(
        member,
        membership_history,
    )

    previous_status = None

    for event in global_history:
        if event["previous_status"] != previous_status:
            raise HistoricalTrustUnavailable(
                "Global trust history is discontinuous."
            )

        previous_status = event["new_status"]

    global_event = _select_referenced_event(
        history=global_history,
        event_id=reference["deviceTrustEventId"],
        id_field="event_id",
        time_field="effective_at",
        parser=device_registry._parse,
        observed_at=observed_at,
    )

    circle_event = _select_referenced_event(
        history=circle_history,
        event_id=reference["circleTrustEventId"],
        id_field="eventId",
        time_field="effectiveAt",
        parser=circle_device_trust._parse_timestamp,
        observed_at=observed_at,
    )

    membership_event = _select_referenced_event(
        history=membership_history,
        event_id=reference["membershipEventId"],
        id_field="eventId",
        time_field="effectiveAt",
        parser=clock.parse_internal_timestamp,
        observed_at=observed_at,
    )

    if (
        global_event is None
        or circle_event is None
        or membership_event is None
    ):
        return False

    historical_member = membership_event["membership"]

    if not isinstance(historical_member, dict):
        raise HistoricalTrustUnavailable(
            "Invalid historical membership snapshot."
        )

    if (
        historical_member.get("memberId") != member_id
        or historical_member.get("userId") != user_id
        or historical_member.get("circleId") != circle_id
    ):
        return False

    if (
        device["compromisedAt"] is not None
        and device_registry._parse(
            device["compromisedAt"]
        ) < observed_at
    ):
        return False

    return (
        global_event["new_status"] == "ACTIVE"
        and circle_event["newStatus"] == "TRUSTED"
        and historical_member.get("status") == "ACTIVE"
    )


def _validate_global_history(device, history):
    """Validate authoritative global device transitions."""

    if not history:
        raise HistoricalTrustUnavailable(
            "Global device history is missing."
        )

    allowed = {
        None: {"ACTIVE", "SUSPENDED"},
        "ACTIVE": {
            "SUSPENDED",
            "COMPROMISED",
            "REVOKED",
        },
        "SUSPENDED": {
            "ACTIVE",
            "COMPROMISED",
            "REVOKED",
        },
        "COMPROMISED": set(),
        "REVOKED": set(),
    }

    previous_status = None
    previous_time = None
    previous_id = 0

    registered_at = device_registry._parse(
        device["registeredAt"]
    )

    for event in history:
        event_id = event["event_id"]

        effective_at = device_registry._parse(
            event["effective_at"]
        )

        if (
            type(event_id) is not int
            or event_id <= previous_id
        ):
            raise HistoricalTrustUnavailable(
                "Invalid global event ordering."
            )

        if event["device_id"] != device["deviceId"]:
            raise HistoricalTrustUnavailable(
                "Global device history binding differs."
            )

        if effective_at < registered_at:
            raise HistoricalTrustUnavailable(
                "Trust event precedes device registration."
            )

        if (
            previous_time is not None
            and effective_at < previous_time
        ):
            raise HistoricalTrustUnavailable(
                "Global trust time moved backwards."
            )

        if event["previous_status"] != previous_status:
            raise HistoricalTrustUnavailable(
                "Global trust history is discontinuous."
            )

        new_status = event["new_status"]

        if new_status not in allowed.get(
            previous_status,
            set(),
        ):
            raise HistoricalTrustUnavailable(
                "Invalid global trust transition."
            )

        previous_status = new_status
        previous_time = effective_at
        previous_id = event_id

    if previous_status != device["status"]:
        raise HistoricalTrustUnavailable(
            "Current global trust differs from history."
        )

    compromised_at = device["compromisedAt"]

    if previous_status == "COMPROMISED":
        if compromised_at is None:
            raise HistoricalTrustUnavailable(
                "Compromise timestamp is missing."
            )

        if device_registry._parse(
            compromised_at
        ) != previous_time:
            raise HistoricalTrustUnavailable(
                "Compromise timestamp differs from history."
            )

    elif compromised_at is not None:
        raise HistoricalTrustUnavailable(
            "Unexpected device compromise timestamp."
        )


def _validate_membership_history(member, history):
    """Validate membership snapshot identity and ordering."""

    if not history:
        raise HistoricalTrustUnavailable(
            "Membership history is missing."
        )

    previous_time = None
    previous_id = 0
    previous_status = None

    identity_fields = (
        "memberId",
        "circleId",
        "userId",
        "joinedAt",
    )

    for event in history:
        event_id = event["eventId"]

        effective_at = clock.parse_internal_timestamp(
            event["effectiveAt"]
        )

        snapshot = event["membership"]

        if not isinstance(snapshot, dict):
            raise HistoricalTrustUnavailable(
                "Invalid membership snapshot."
            )

        if (
            type(event_id) is not int
            or event_id <= previous_id
        ):
            raise HistoricalTrustUnavailable(
                "Invalid membership event ordering."
            )

        if any(
            field not in snapshot
            or snapshot[field] != member[field]
            for field in identity_fields
        ):
            raise HistoricalTrustUnavailable(
                "Historical membership identity differs."
            )

        if (
            previous_time is not None
            and effective_at <= previous_time
        ):
            raise HistoricalTrustUnavailable(
                "Membership timestamps are inconsistent."
            )

        if snapshot.get("updatedAt") != event["effectiveAt"]:
            raise HistoricalTrustUnavailable(
                "Membership snapshot timestamp differs."
            )

        if snapshot.get("status") not in (
            "ACTIVE",
            "SUSPENDED",
            "REMOVED",
        ):
            raise HistoricalTrustUnavailable(
                "Invalid historical membership status."
            )

        if (
            previous_status == "REMOVED"
            and snapshot["status"] != "REMOVED"
        ):
            raise HistoricalTrustUnavailable(
                "Removed membership was restored."
            )

        roles = snapshot.get("roles")
        permissions = snapshot.get("permissions")

        if not isinstance(roles, list):
            raise HistoricalTrustUnavailable(
                "Invalid historical membership roles."
            )

        if not isinstance(permissions, list):
            raise HistoricalTrustUnavailable(
                "Invalid historical membership permissions."
            )

        if (
            any(not isinstance(role, str) for role in roles)
            or not set(roles) <= membership_service.ROLES
        ):
            raise HistoricalTrustUnavailable(
                "Unknown historical membership role."
            )

        if (
            any(
                not isinstance(permission, str)
                for permission in permissions
            )
            or not set(permissions)
            <= membership_service.PERMISSIONS
        ):
            raise HistoricalTrustUnavailable(
                "Unknown historical membership permission."
            )

        if member["joinedAt"] is not None:
            joined_at = clock.parse_internal_timestamp(
                member["joinedAt"]
            )

            if effective_at < joined_at:
                raise HistoricalTrustUnavailable(
                    "Membership event precedes joining."
                )

        previous_time = effective_at
        previous_id = event_id
        previous_status = snapshot["status"]

    if history[-1]["membership"] != member:
        raise HistoricalTrustUnavailable(
            "Current membership differs from history."
        )


from datetime import timedelta
from enum import StrEnum


class LegacyTrustAssessment(StrEnum):
    TRUSTED = "TRUSTED"
    NOT_TRUSTED = "NOT_TRUSTED"
    INDETERMINATE = "INDETERMINATE"


def assess_legacy_historical_trust(
    *,
    user_id: str,
    member_id: str,
    circle_id: str,
    device_id: str,
    signed_at: str,
    connection,
) -> LegacyTrustAssessment:
    """Conservatively assess evidence without trust references.

    The original signed timestamp and signature remain unchanged.

    TRUSTED means the available authoritative histories
    establish trust throughout the signed UTC second.

    This is a foundation trust assessment only. Signature,
    evidence binding, policy and acceptance verification
    remain independent requirements.
    """

    _require_transaction(connection)

    for identifier in (
        user_id,
        member_id,
        circle_id,
        device_id,
    ):
        _require_identifier(identifier)

    try:
        start = clock.parse_internal_timestamp(
            signed_at
        )

        if clock.format_timestamp(start) != signed_at:
            raise ValueError(
                "Canonical whole-second timestamp required."
            )

        end = start + timedelta(seconds=1)

    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            "Invalid canonical signed timestamp."
        ) from exc

    observed_now = clock.now()

    if start > observed_now:
        return LegacyTrustAssessment.NOT_TRUSTED

    if end > observed_now:
        return LegacyTrustAssessment.INDETERMINATE

    device = device_registry.get_device_by_id(
        device_id,
        connection=connection,
    )

    member = membership_service.get_member_by_id(
        member_id,
        connection=connection,
    )

    if device is None or member is None:
        return LegacyTrustAssessment.INDETERMINATE

    if (
        device["ownerId"] != user_id
        or member["userId"] != user_id
        or member["circleId"] != circle_id
    ):
        return LegacyTrustAssessment.NOT_TRUSTED

    try:
        approval = (
            circle_device_trust.get_circle_device_trust(
                circle_id,
                device_id,
                connection=connection,
            )
        )

        if approval is None:
            return LegacyTrustAssessment.INDETERMINATE

        if approval["memberId"] != member_id:
            return LegacyTrustAssessment.NOT_TRUSTED

        global_history = (
            device_registry.get_device_trust_history(
                device_id,
                connection=connection,
            )
        )

        circle_history = (
            circle_device_trust.get_circle_device_trust_history(
                circle_id,
                device_id,
                connection=connection,
            )
        )

        membership_history = (
            membership_service.get_membership_history(
                member_id,
                connection=connection,
            )
        )

        _validate_global_history(
            device,
            global_history,
        )

        _validate_membership_history(
            member,
            membership_history,
        )

        if not circle_history:
            return LegacyTrustAssessment.INDETERMINATE

        event_times = [
            device_registry._parse(
                event["effective_at"]
            )
            for event in global_history
        ]

        event_times.extend(
            circle_device_trust._parse_timestamp(
                event["effectiveAt"]
            )
            for event in circle_history
        )

        event_times.extend(
            clock.parse_internal_timestamp(
                event["effectiveAt"]
            )
            for event in membership_history
        )

        event_times.append(
            device_registry._parse(
                device["registeredAt"]
            )
        )

        if member["joinedAt"] is not None:
            event_times.append(
                clock.parse_internal_timestamp(
                    member["joinedAt"]
                )
            )

        if any(
            instant > observed_now
            for instant in event_times
        ):
            return LegacyTrustAssessment.INDETERMINATE

        if any(
            start <= instant < end
            for instant in event_times
        ):
            return LegacyTrustAssessment.INDETERMINATE

        # Evaluate both ends of the completed signed
        # second only after excluding intervening events.

        final_instant = end - timedelta(
            microseconds=1
        )

        first_trusted = (
            circle_device_trust.is_circle_device_trusted_at(
                circle_id=circle_id,
                member_id=member_id,
                user_id=user_id,
                device_id=device_id,
                checked_at=start,
                connection=connection,
            )
        )

        last_trusted = (
            circle_device_trust.is_circle_device_trusted_at(
                circle_id=circle_id,
                member_id=member_id,
                user_id=user_id,
                device_id=device_id,
                checked_at=final_instant,
                connection=connection,
            )
        )

        if first_trusted != last_trusted:
            return LegacyTrustAssessment.INDETERMINATE

        if first_trusted:
            return LegacyTrustAssessment.TRUSTED

        return LegacyTrustAssessment.NOT_TRUSTED

    except (
        HistoricalTrustUnavailable,
        device_registry.DeviceRegistryError,
        circle_device_trust.CircleDeviceTrustError,
        membership_service.MembershipHistoryUnavailable,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
    ):
        return LegacyTrustAssessment.INDETERMINATE
