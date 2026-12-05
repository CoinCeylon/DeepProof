"""Current and historical circle-specific device trust."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone

from app import database
from app import clock
from app import device_registry
from app import membership_service


class CircleDeviceTrustError(RuntimeError):
    """Circle device trust records are inconsistent."""


@contextmanager
def _read_connection(connection=None):
    if connection is not None:
        yield connection
        return

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")
        yield conn


def _validate_timestamp(value):
    if not isinstance(value, datetime):
        raise ValueError(
            "A timezone-aware datetime is required."
        )

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(
            "A timezone-aware datetime is required."
        )

    return value.astimezone(timezone.utc)


def _parse_timestamp(value):
    try:
        result = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        return _validate_timestamp(result)

    except (TypeError, AttributeError, ValueError) as exc:
        raise CircleDeviceTrustError(
            "Invalid stored trust timestamp."
        ) from exc


def _trust_record(row):
    return {
        "circleId": row["circle_id"],
        "deviceId": row["device_id"],
        "memberId": row["member_id"],
        "status": row["status"],
        "requestedAt": row["requested_at"],
        "updatedAt": row["updated_at"],
        "decidedByMemberId": row["decided_by_member_id"],
    }


def _history_record(row):
    return {
        "eventId": row["event_id"],
        "circleId": row["circle_id"],
        "deviceId": row["device_id"],
        "previousStatus": row["previous_status"],
        "newStatus": row["new_status"],
        "effectiveAt": row["effective_at"],
        "decidedByMemberId": row["decided_by_member_id"],
        "reason": row["reason"],
    }


def _get_trust_row(connection, circle_id, device_id):
    return connection.execute(
        """
        SELECT *
        FROM circle_device_trust
        WHERE circle_id = ?
          AND device_id = ?
        """,
        (circle_id, device_id),
    ).fetchone()


def _get_history_rows(connection, circle_id, device_id):
    rows = connection.execute(
        """
        SELECT *
        FROM circle_device_trust_history
        WHERE circle_id = ?
          AND device_id = ?
        """,
        (circle_id, device_id),
    ).fetchall()

    return sorted(
        rows,
        key=lambda event: (
            _parse_timestamp(event["effective_at"]),
            event["event_id"],
        ),
    )


def _validate_trust_history(trust, history):
    if not history:
        raise CircleDeviceTrustError(
            "Circle device trust history is missing."
        )

    previous_status = None
    previous_time = None

    allowed_transitions = {
        None: {"PENDING_APPROVAL", "TRUSTED"},
        "PENDING_APPROVAL": {"TRUSTED", "REJECTED", "REVOKED"},
        "TRUSTED": {"REVOKED"},
        "REJECTED": {"PENDING_APPROVAL"},
        "REVOKED": {"PENDING_APPROVAL"},
    }

    for event in history:
        effective_at = _parse_timestamp(
            event["effective_at"]
        )

        if event["previous_status"] != previous_status:
            raise CircleDeviceTrustError(
                "Circle device trust history is discontinuous."
            )

        if event["new_status"] not in allowed_transitions.get(
            previous_status, set()
        ):
            raise CircleDeviceTrustError(
                "Invalid historical circle trust transition."
            )

        if (
            previous_time is not None
            and effective_at <= previous_time
        ):
            raise CircleDeviceTrustError(
                "Circle device trust timestamps are inconsistent."
            )

        previous_status = event["new_status"]
        previous_time = effective_at

    if previous_status != trust["status"]:
        raise CircleDeviceTrustError(
            "Current circle trust does not match its history."
        )

    if previous_time != _parse_timestamp(trust["updated_at"]):
        raise CircleDeviceTrustError(
            "Current circle trust timestamp does not match history."
        )


def get_circle_device_trust(
    circle_id,
    device_id,
    connection=None,
):
    """Return current circle-specific approval record."""

    with _read_connection(connection) as conn:
        trust = _get_trust_row(
            conn,
            circle_id,
            device_id,
        )

        if trust is None:
            return None

        history = _get_history_rows(
            conn,
            circle_id,
            device_id,
        )

        _validate_trust_history(trust, history)

        return _trust_record(trust)


def get_circle_device_trust_history(
    circle_id,
    device_id,
    connection=None,
):
    """Return validated historical circle device trust events."""

    with _read_connection(connection) as conn:
        trust = _get_trust_row(
            conn,
            circle_id,
            device_id,
        )

        history = _get_history_rows(
            conn,
            circle_id,
            device_id,
        )

        if trust is None:
            if history:
                raise CircleDeviceTrustError(
                    "Circle trust history has no parent record."
                )

            return []

        _validate_trust_history(trust, history)

        return [
            _history_record(event)
            for event in history
        ]


def get_circle_device_trust_at(
    circle_id,
    device_id,
    checked_at,
    connection=None,
):
    """Return the circle-specific approval event at a timestamp."""

    checked_at = _validate_timestamp(checked_at)

    if checked_at > clock.now():
        raise ValueError(
            "Future trust queries are not supported."
        )

    with _read_connection(connection) as conn:
        trust = _get_trust_row(
            conn,
            circle_id,
            device_id,
        )

        if trust is None:
            return None

        history = _get_history_rows(
            conn,
            circle_id,
            device_id,
        )

        _validate_trust_history(trust, history)

        selected = None

        for event in history:
            if _parse_timestamp(
                event["effective_at"]
            ) <= checked_at:

                selected = event
            else:
                break

        if selected is None:
            return None

        return {
            "circleId": circle_id,
            "deviceId": device_id,
            "memberId": trust["member_id"],
            "status": selected["new_status"],
            "effectiveAt": selected["effective_at"],
            "decidedByMemberId": selected["decided_by_member_id"],
        }


def _validate_membership_binding(
    connection,
    circle_id,
    device_id,
    member_id,
):
    row = connection.execute(
        """
        SELECT
            m.member_id,
            m.user_id,
            m.circle_id,
            d.owner_id

        FROM circle_members AS m

        JOIN devices AS d
            ON d.id = ?

        WHERE m.member_id = ?
        """,
        (device_id, member_id),
    ).fetchone()

    if (
        row is None
        or row["circle_id"] != circle_id
        or row["user_id"] != row["owner_id"]
    ):
        raise CircleDeviceTrustError(
            "Invalid circle, membership or device ownership binding."
        )

    return row


def is_circle_device_approved_at(
    circle_id,
    device_id,
    checked_at,
    connection=None,
):
    """Check historical circle approval, independently of membership."""

    with _read_connection(connection) as conn:
        trust = get_circle_device_trust_at(
            circle_id,
            device_id,
            checked_at,
            connection=conn,
        )

        if trust is None:
            return False

        _validate_membership_binding(
            conn,
            circle_id,
            device_id,
            trust["memberId"],
        )

        return trust["status"] == "TRUSTED"


def is_circle_device_approved_now(
    circle_id,
    device_id,
    connection=None,
):
    return is_circle_device_approved_at(
        circle_id,
        device_id,
        clock.now(),
        connection=connection,
    )


def is_circle_device_trusted_at(
    *,
    circle_id,
    member_id,
    user_id,
    device_id,
    checked_at,
    connection=None,
):
    """Evaluate historical device and membership trust.

    This does not establish signature validity,
    credential validity or request-specific authorization.
    """

    checked_at = _validate_timestamp(checked_at)

    if checked_at > clock.now():
        raise ValueError(
            "Future trust queries are not supported."
        )

    with _read_connection(connection) as conn:
        approval = get_circle_device_trust_at(
            circle_id,
            device_id,
            checked_at,
            connection=conn,
        )

        if approval is None:
            return False

        if approval["memberId"] != member_id:
            return False

        binding = _validate_membership_binding(
            conn,
            circle_id,
            device_id,
            member_id,
        )

        if binding["user_id"] != user_id:
            return False

        if approval["status"] != "TRUSTED":
            return False

        if not device_registry.is_device_trusted_at(
            device_id,
            checked_at,
            connection=conn,
        ):
            return False

        membership = membership_service.get_membership_at(
            circle_id,
            user_id,
            checked_at,
            connection=conn,
        )

        if membership is None:
            return False

        return (
            membership["memberId"] == member_id
            and membership["circleId"] == circle_id
            and membership["userId"] == user_id
            and membership["status"] == "ACTIVE"
        )


def is_circle_device_trusted_now(
    *,
    circle_id,
    member_id,
    user_id,
    device_id,
    connection=None,
):
    """Evaluate current verification trust prerequisites."""

    with _read_connection(connection) as conn:
        checked_at = clock.now()

        if not is_circle_device_trusted_at(
            circle_id=circle_id,
            member_id=member_id,
            user_id=user_id,
            device_id=device_id,
            checked_at=checked_at,
            connection=conn,
        ):
            return False

        if not device_registry.is_device_trusted_now(
            device_id,
            connection=conn,
        ):
            return False

        membership = conn.execute(
            """
            SELECT status
            FROM circle_members
            WHERE member_id = ?
              AND circle_id = ?
              AND user_id = ?
            """,
            (member_id, circle_id, user_id),
        ).fetchone()

        return (
            membership is not None
            and membership["status"] == "ACTIVE"
        )
