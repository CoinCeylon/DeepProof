"""Resolve account identities and verification prerequisites.

This module does not expose HTTP endpoints or grant request-specific
authorization. Callers must separately enforce action and policy rules.
"""

from contextlib import closing, contextmanager

from app import database
from app import account_service as accounts
from app import device_approval_service as approvals
from app import membership_service
from app import device_registry
from app import circle_device_trust as trust


@contextmanager
def _read(connection=None):
    if connection is not None:
        if not connection.in_transaction:
            raise ValueError(
                "Active caller transaction required."
            )

        yield connection
        return

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")
        yield conn


def _resolve_identity(conn, token):
    return _resolve_identity_by_hash(
        conn,
        accounts._token_hash(token),
    )


def _resolve_identity_by_hash(conn, session_reference):
    """Resolve identity using a server-derived session reference."""

    account = accounts._session_account_by_hash(
        conn,
        session_reference,
    )

    user_id = account["user_id"]

    result = {
        "userId": user_id,
        "deviceId": None,
        "circleId": None,
        "memberId": None,
        "membershipStatus": None,
        "deviceStatus": None,
        "circleTrustStatus": None,
        "verificationAccessGranted": False,
        "simulated": False,
    }

    memberships = conn.execute(
        """
        SELECT member_id, circle_id, status
        FROM circle_members
        WHERE user_id = ?
          AND status = 'ACTIVE'
        ORDER BY member_id
        """,
        (user_id,),
    ).fetchall()

    if len(memberships) > 1:
        raise trust.CircleDeviceTrustError(
            "Multiple active circles violate the current account policy."
        )

    member = None

    if memberships:
        record = memberships[0]

        member = approvals._active_member(
            conn,
            record["circle_id"],
            user_id,
        )

        result.update({
            "circleId": member["circleId"],
            "memberId": member["memberId"],
            "membershipStatus": member["status"],
        })

    binding = conn.execute(
        """
        SELECT device_id
        FROM account_session_devices
        WHERE token_hash = ?
        """,
        (session_reference,),
    ).fetchone()

    if binding is None:
        return result

    device = device_registry.get_device_by_id(
        binding["device_id"],
        connection=conn,
    )

    if (
        device is None
        or device["ownerId"] != user_id
    ):
        raise accounts.AccountError(
            "DEVICE_BINDING_INVALID",
            "Invalid device association.",
            403,
        )

    result.update({
        "deviceId": device["deviceId"],
        "deviceStatus": device["status"],
    })

    if member is None:
        return result

    circle_id = member["circleId"]

    approval = trust.get_circle_device_trust(
        circle_id,
        device["deviceId"],
        connection=conn,
    )

    if approval is None:
        result["circleTrustStatus"] = "NOT_APPROVED"
        return result

    if approval["memberId"] != member["memberId"]:
        raise trust.CircleDeviceTrustError(
            "Device approval membership binding is inconsistent."
        )

    result["circleTrustStatus"] = approval["status"]

    result["verificationAccessGranted"] = (
        trust.is_circle_device_trusted_now(
            circle_id=circle_id,
            member_id=member["memberId"],
            user_id=user_id,
            device_id=device["deviceId"],
            connection=conn,
        )
    )

    return result


def resolve_account_identity(
    *,
    token,
    connection=None,
):
    """Resolve account and device identity from the server-side session."""

    accounts._require_account_mode()

    with _read(connection) as conn:
        return _resolve_identity(
            conn,
            token,
        )


def require_verification_identity(
    *,
    token,
    circle_id,
    connection=None,
):
    """Require a bound device and current circle trust.

    Request-specific authorization, signature validation and policy
    checks remain the responsibility of the calling workflow.
    """

    accounts._require_account_mode()

    if (
        not isinstance(circle_id, str)
        or not circle_id.strip()
    ):
        raise accounts.AccountError(
            "INVALID_CIRCLE",
            "A valid circle is required.",
            422,
        )

    with _read(connection) as conn:
        identity = _resolve_identity(
            conn,
            token,
        )

        if identity["deviceId"] is None:
            raise accounts.AccountError(
                "DEVICE_REQUIRED",
                "A registered device is required.",
                403,
            )

        if identity["circleId"] != circle_id:
            raise accounts.AccountError(
                "ACTIVE_MEMBERSHIP_REQUIRED",
                "Active membership in this circle is required.",
                403,
            )

        if not identity["verificationAccessGranted"]:
            raise accounts.AccountError(
                "TRUSTED_DEVICE_REQUIRED",
                "A trusted circle device is required.",
                403,
            )

        return identity
