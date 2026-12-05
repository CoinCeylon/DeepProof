"""Authorized circle-specific device approval operations."""

from app import database, clock
from app import membership_service
from app import device_registry
from app import account_service as accounts
from app import device_onboarding_service as onboarding
from app import circle_device_trust as trust


def _refuse(code, message, status=403):
    raise accounts.AccountError(
        code,
        message,
        status,
    )


def _session_device(conn, token):
    account = accounts._session_account(
        conn,
        token,
    )

    binding = onboarding._bound_device(
        conn,
        token,
    )

    if binding is None:
        _refuse(
            "DEVICE_REQUIRED",
            "A registered device is required.",
        )

    device = device_registry.get_device_by_id(
        binding["device_id"],
        conn,
    )

    if (
        device is None
        or device["ownerId"] != account["user_id"]
    ):
        _refuse(
            "DEVICE_BINDING_INVALID",
            "Invalid device association.",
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
        or device["status"] not in (
            "ACTIVE",
            "SUSPENDED",
        )
        or device["compromisedAt"] is not None
    ):
        _refuse(
            "DEVICE_UNAVAILABLE",
            "This device cannot be used.",
        )

    return account, device


def _active_member(conn, circle_id, user_id):
    member = membership_service.get_circle_member(
        circle_id,
        user_id,
        connection=conn,
    )

    if (
        member is None
        or member["status"] != "ACTIVE"
    ):
        _refuse(
            "ACTIVE_MEMBERSHIP_REQUIRED",
            "Active circle membership is required.",
        )

    historical = membership_service.get_membership_at(
        circle_id,
        user_id,
        clock.now(),
        connection=conn,
    )

    if historical != member:
        raise trust.CircleDeviceTrustError(
            "Current membership history is inconsistent."
        )

    return member


def _event_time(conn, circle_id, device_id):
    stamp = clock.format_internal_timestamp(
        clock.now()
    )

    current = trust._get_trust_row(
        conn,
        circle_id,
        device_id,
    )

    if (
        current is not None
        and trust._parse_timestamp(stamp)
        <= trust._parse_timestamp(current["updated_at"])
    ):
        _refuse(
            "TRUST_EVENT_TIME_CONFLICT",
            "Please retry after the current trust event time.",
            409,
        )

    return stamp


def _append_event(
    conn,
    *,
    circle_id,
    device_id,
    previous_status,
    new_status,
    stamp,
    actor_member_id,
    reason,
):
    conn.execute(
        """
        INSERT INTO circle_device_trust_history (
            circle_id,
            device_id,
            previous_status,
            new_status,
            effective_at,
            decided_by_member_id,
            reason
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            circle_id,
            device_id,
            previous_status,
            new_status,
            stamp,
            actor_member_id,
            reason,
        ),
    )


def request_device_approval(
    *,
    token,
    circle_id,
):
    accounts._require_account_mode()

    with database.transaction() as conn:
        account, device = _session_device(
            conn,
            token,
        )

        member = _active_member(
            conn,
            circle_id,
            account["user_id"],
        )

        device_id = device["deviceId"]

        current = trust.get_circle_device_trust(
            circle_id,
            device_id,
            connection=conn,
        )

        if current is not None:
            if current["memberId"] != member["memberId"]:
                raise trust.CircleDeviceTrustError(
                    "Device membership binding changed."
                )

            if current["status"] == "PENDING_APPROVAL":
                return current

            if current["status"] != "REJECTED":
                _refuse(
                    "DEVICE_APPROVAL_NOT_AVAILABLE",
                    "A new approval request is not permitted.",
                    409,
                )

        stamp = _event_time(
            conn,
            circle_id,
            device_id,
        )

        if current is None:
            conn.execute(
                """
                INSERT INTO circle_device_trust (
                    circle_id,
                    device_id,
                    member_id,
                    status,
                    requested_at,
                    updated_at
                )
                VALUES (?, ?, ?, 'PENDING_APPROVAL', ?, ?)
                """,
                (
                    circle_id,
                    device_id,
                    member["memberId"],
                    stamp,
                    stamp,
                ),
            )

            previous = None

        else:
            conn.execute(
                """
                UPDATE circle_device_trust
                SET status = 'PENDING_APPROVAL',
                    requested_at = ?,
                    updated_at = ?,
                    decided_by_member_id = NULL
                WHERE circle_id = ?
                  AND device_id = ?
                """,
                (
                    stamp,
                    stamp,
                    circle_id,
                    device_id,
                ),
            )

            previous = current["status"]

        _append_event(
            conn,
            circle_id=circle_id,
            device_id=device_id,
            previous_status=previous,
            new_status="PENDING_APPROVAL",
            stamp=stamp,
            actor_member_id=None,
            reason="Device owner requested approval",
        )

        return trust.get_circle_device_trust(
            circle_id,
            device_id,
            connection=conn,
        )



def _activate_approved_device(
    conn,
    *,
    circle_id,
    device_id,
    member_id,
    stamp,
):
    """Activate an approved, newly enrolled account device."""

    if not conn.in_transaction:
        raise ValueError("Active transaction required.")

    approval = trust.get_circle_device_trust(
        circle_id,
        device_id,
        connection=conn,
    )

    if (
        approval is None
        or approval["status"] != "TRUSTED"
        or approval["memberId"] != member_id
    ):
        _refuse(
            "DEVICE_APPROVAL_REQUIRED",
            "Device approval is required.",
        )

    device = device_registry.get_device_by_id(
        device_id,
        conn,
    )

    if (
        device is None
        or device["compromisedAt"] is not None
        or device["status"] not in ("ACTIVE", "SUSPENDED")
    ):
        _refuse(
            "DEVICE_UNAVAILABLE",
            "This device cannot be activated.",
        )

    trust._validate_membership_binding(
        conn,
        circle_id,
        device_id,
        member_id,
    )

    history = device_registry.get_device_trust_history(
        device_id,
        conn,
    )

    if not history:
        raise device_registry.TrustHistoryUnavailable(
            device_id
        )

    if history[-1]["new_status"] != device["status"]:
        raise trust.CircleDeviceTrustError(
            "Global device status differs from its history."
        )

    if device["status"] == "ACTIVE":
        if not device_registry.is_device_trusted_now(
            device_id,
            connection=conn,
        ):
            _refuse(
                "DEVICE_UNAVAILABLE",
                "Existing global device trust is invalid.",
            )

        return

    # Only the initial onboarding suspension can be activated.
    # A later administrative suspension requires a separate,
    # explicitly authorized recovery process.
    if (
        len(history) != 1
        or history[0]["previous_status"] is not None
        or history[0]["new_status"] != "SUSPENDED"
        or history[0]["reason"]
        != "Registered account device awaiting onboarding"
    ):
        _refuse(
            "DEVICE_REACTIVATION_FORBIDDEN",
            "This device requires an authorized recovery process.",
            409,
        )

    if (
        trust._parse_timestamp(stamp)
        < trust._parse_timestamp(history[-1]["effective_at"])
    ):
        _refuse(
            "TRUST_EVENT_TIME_CONFLICT",
            "Device activation time precedes registration.",
            409,
        )

    # Require existing key material.
    public_key = device_registry.get_device_public_key(
        device_id,
        conn,
    )

    private_key = conn.execute(
        """
        SELECT private_key
        FROM simulated_device_keys
        WHERE device_id = ?
        """,
        (device_id,),
    ).fetchone()

    if public_key is None or private_key is None:
        raise trust.CircleDeviceTrustError(
            "Registered device key material is unavailable."
        )

    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        PublicFormat,
    )

    derived_public = Ed25519PrivateKey.from_private_bytes(
        private_key[0]
    ).public_key()

    if derived_public.public_bytes(
        Encoding.Raw,
        PublicFormat.Raw,
    ) != public_key.public_bytes(
        Encoding.Raw,
        PublicFormat.Raw,
    ):
        raise trust.CircleDeviceTrustError(
            "Registered device key material does not match."
        )

    conn.execute(
        """
        UPDATE devices
        SET trust_status = 'active'
        WHERE id = ?
        """,
        (device_id,),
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
        VALUES (?, 'SUSPENDED', 'ACTIVE', ?, ?)
        """,
        (
            device_id,
            stamp,
            "Authorized initial device activation",
        ),
    )


def decide_device_approval(
    *,
    token,
    circle_id,
    device_id,
    decision,
    expected_updated_at,
):
    accounts._require_account_mode()

    if decision not in ("APPROVE", "REJECT"):
        _refuse(
            "INVALID_APPROVAL_DECISION",
            "Unsupported device approval decision.",
            422,
        )

    with database.transaction() as conn:
        account, actor_device = _session_device(
            conn,
            token,
        )

        actor = _active_member(
            conn,
            circle_id,
            account["user_id"],
        )

        if (
            "CIRCLE_ADMIN" not in actor["roles"]
            or "APPROVE_MEMBERSHIP" not in actor["permissions"]
        ):
            _refuse(
                "DEVICE_APPROVAL_FORBIDDEN",
                "Administrator approval permission is required.",
            )

        if not trust.is_circle_device_trusted_now(
            circle_id=circle_id,
            member_id=actor["memberId"],
            user_id=account["user_id"],
            device_id=actor_device["deviceId"],
            connection=conn,
        ):
            _refuse(
                "TRUSTED_DEVICE_REQUIRED",
                "A trusted administrator device is required.",
            )

        current = trust.get_circle_device_trust(
            circle_id,
            device_id,
            connection=conn,
        )

        if current is None:
            _refuse(
                "DEVICE_APPROVAL_NOT_FOUND",
                "Device approval request was not found.",
                404,
            )

        if (
            current["status"] != "PENDING_APPROVAL"
            or current["updatedAt"] != expected_updated_at
        ):
            _refuse(
                "DEVICE_APPROVAL_CONFLICT",
                "The approval request has changed.",
                409,
            )

        target = device_registry.get_device_by_id(
            device_id,
            conn,
        )

        if target is None:
            raise trust.CircleDeviceTrustError(
                "Approval request device is missing."
            )

        if target["ownerId"] == account["user_id"]:
            _refuse(
                "SELF_APPROVAL_FORBIDDEN",
                "An administrator cannot approve their own request.",
            )

        target_member = _active_member(
            conn,
            circle_id,
            target["ownerId"],
        )

        if target_member["memberId"] != current["memberId"]:
            raise trust.CircleDeviceTrustError(
                "Approval request membership does not match."
            )

        target_credential = conn.execute(
            """
            SELECT revoked_at
            FROM account_device_credentials
            WHERE device_id = ?
            """,
            (device_id,),
        ).fetchone()

        if (
            target_credential is None
            or target_credential["revoked_at"] is not None
            or target["status"] not in (
                "ACTIVE",
                "SUSPENDED",
            )
            or target["compromisedAt"] is not None
        ):
            _refuse(
                "DEVICE_UNAVAILABLE",
                "The requested device cannot be used.",
            )

        stamp = _event_time(
            conn,
            circle_id,
            device_id,
        )

        new_status = (
            "TRUSTED"
            if decision == "APPROVE"
            else "REJECTED"
        )

        conn.execute(
            """
            UPDATE circle_device_trust
            SET status = ?,
                updated_at = ?,
                decided_by_member_id = ?
            WHERE circle_id = ?
              AND device_id = ?
            """,
            (
                new_status,
                stamp,
                actor["memberId"],
                circle_id,
                device_id,
            ),
        )

        _append_event(
            conn,
            circle_id=circle_id,
            device_id=device_id,
            previous_status="PENDING_APPROVAL",
            new_status=new_status,
            stamp=stamp,
            actor_member_id=actor["memberId"],
            reason="Administrator decision: " + decision,
        )

        if decision == "APPROVE":
            _activate_approved_device(
                conn,
                circle_id=circle_id,
                device_id=device_id,
                member_id=target_member["memberId"],
                stamp=stamp,
            )

        return trust.get_circle_device_trust(
            circle_id,
            device_id,
            connection=conn,
        )


def list_pending_device_approvals(
    *,
    token,
    circle_id,
):
    """Return pending device requests to an authorized administrator."""

    from contextlib import closing

    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        account, device = _session_device(
            conn,
            token,
        )

        actor = _active_member(
            conn,
            circle_id,
            account["user_id"],
        )

        if (
            "CIRCLE_ADMIN" not in actor["roles"]
            or "APPROVE_MEMBERSHIP" not in actor["permissions"]
        ):
            _refuse(
                "DEVICE_APPROVAL_FORBIDDEN",
                "Administrator approval permission is required.",
            )

        if not trust.is_circle_device_trusted_now(
            circle_id=circle_id,
            member_id=actor["memberId"],
            user_id=account["user_id"],
            device_id=device["deviceId"],
            connection=conn,
        ):
            _refuse(
                "TRUSTED_DEVICE_REQUIRED",
                "A trusted administrator device is required.",
            )

        rows = conn.execute(
            """
            SELECT
                t.device_id,
                t.member_id,
                m.user_id,
                m.status AS membership_status,
                u.name AS full_name

            FROM circle_device_trust AS t

            JOIN circle_members AS m
                ON m.member_id = t.member_id

            JOIN users AS u
                ON u.id = m.user_id

            WHERE t.circle_id = ?
              AND t.status = 'PENDING_APPROVAL'

            ORDER BY t.requested_at, t.device_id
            """,
            (circle_id,),
        ).fetchall()

        pending = []

        for row in rows:
            approval = trust.get_circle_device_trust(
                circle_id,
                row["device_id"],
                connection=conn,
            )

            trust._validate_membership_binding(
                conn,
                circle_id,
                row["device_id"],
                row["member_id"],
            )

            trust.get_circle_device_trust_history(
                circle_id,
                row["device_id"],
                connection=conn,
            )

            target = device_registry.get_device_by_id(
                row["device_id"],
                conn,
            )

            if target is None:
                raise trust.CircleDeviceTrustError(
                    "Pending approval device is missing."
                )

            credential = conn.execute(
                """
                SELECT revoked_at
                FROM account_device_credentials
                WHERE device_id = ?
                """,
                (row["device_id"],),
            ).fetchone()

            can_decide = (
                row["user_id"] != account["user_id"]
                and row["membership_status"] == "ACTIVE"
                and target["status"] in ("ACTIVE", "SUSPENDED")
                and target["compromisedAt"] is None
                and credential is not None
                and credential["revoked_at"] is None
            )

            pending.append({
                **approval,
                "userId": row["user_id"],
                "fullName": row["full_name"],
                "membershipStatus": row["membership_status"],
                "deviceName": target["deviceName"],
                "deviceType": target["deviceType"],
                "deviceStatus": target["status"],
                "canDecide": can_decide,
            })

        return {
            "circleId": circle_id,
            "pendingApprovals": pending,
        }
