"""Account-mode circle creation and membership onboarding."""

from uuid import uuid4

from app import database, clock
from app import account_service as accounts
from app import membership_service as membership
from app import device_approval_service as approvals
from app import account_identity_service as identity
from app import onboarding_hooks


def _refuse(code, message, status=403):
    raise accounts.AccountError(
        code,
        message,
        status,
    )


def _normalize_circle_name(value):
    if not isinstance(value, str):
        _refuse(
            "INVALID_CIRCLE_NAME",
            "A valid circle name is required.",
            422,
        )

    name = value.strip()

    if (
        not 1 <= len(name) <= 100
        or not name.isprintable()
    ):
        _refuse(
            "INVALID_CIRCLE_NAME",
            "Circle name must contain 1 to 100 printable characters.",
            422,
        )

    return name


CIRCLE_DESCRIPTION_MAX_LENGTH = 500


def _normalize_circle_description(value):
    if value is None:
        return None

    if not isinstance(value, str):
        _refuse(
            "INVALID_CIRCLE_DESCRIPTION",
            "Circle description must be text.",
            422,
        )

    if (
        len(value) > CIRCLE_DESCRIPTION_MAX_LENGTH
        or any(
            not char.isprintable()
            and char not in ("\n", "\r", "\t")
            for char in value
        )
    ):
        _refuse(
            "INVALID_CIRCLE_DESCRIPTION",
            "Circle description must contain at most "
            "500 characters and valid text.",
            422,
        )

    description = value.strip()

    return description or None


def _ensure_no_active_circle(conn, user_id):
    existing = conn.execute(
        """
        SELECT member_id
        FROM circle_members
        WHERE user_id = ?
          AND status = 'ACTIVE'
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()

    if existing is not None:
        _refuse(
            "ACTIVE_CIRCLE_EXISTS",
            "This account already has an active circle.",
            409,
        )


def _ensure_no_pending_application(conn, user_id):
    existing = conn.execute(
        """
        SELECT application_id
        FROM membership_applications
        WHERE user_id = ?
          AND status = 'PENDING_APPROVAL'
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()

    if existing is not None:
        _refuse(
            "MEMBERSHIP_APPLICATION_PENDING",
            "A membership application is already pending.",
            409,
        )


def create_circle(
    *,
    token,
    circle_name,
    description=None,
    hooks=None,
):
    """Create a circle and bootstrap its first administrator."""

    accounts._require_account_mode()

    name = _normalize_circle_name(
        circle_name
    )

    description = _normalize_circle_description(
        description
    )

    with database.transaction() as conn:
        account, device = approvals._session_device(
            conn,
            token,
        )

        user_id = account["user_id"]
        device_id = device["deviceId"]

        _ensure_no_active_circle(
            conn,
            user_id,
        )

        _ensure_no_pending_application(
            conn,
            user_id,
        )

        circle_id = "circle_" + str(uuid4())

        member_id = "member_" + str(uuid4())

        stamp = clock.format_internal_timestamp(
            clock.now()
        )

        conn.execute(
            """
            INSERT INTO circles (
                id,
                name,
                created_by_user_id,
                created_at,
                description
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                circle_id,
                name,
                user_id,
                stamp,
                description,
            ),
        )

        conn.execute(
            """
            INSERT INTO circle_members (
                member_id,
                circle_id,
                user_id,
                status,
                joined_at,
                updated_at
            )
            VALUES (?, ?, ?, 'ACTIVE', ?, ?)
            """,
            (
                member_id,
                circle_id,
                user_id,
                stamp,
                stamp,
            ),
        )

        conn.executemany(
            """
            INSERT INTO member_roles (
                member_id,
                role
            )
            VALUES (?, ?)
            """,
            [
                (member_id, "MEMBER"),
                (member_id, "CIRCLE_ADMIN"),
            ],
        )

        conn.executemany(
            """
            INSERT INTO member_permissions (
                member_id,
                permission
            )
            VALUES (?, ?)
            """,
            [
                (member_id, permission)
                for permission in sorted(
                    membership.ADMIN_PERMISSIONS
                    | {"CORROBORATE_REQUEST"}
                )
            ],
        )

        membership._save_snapshot(
            conn,
            member_id,
            stamp,
            "Initial circle creator membership",
        )

        conn.execute(
            """
            INSERT INTO circle_device_trust (
                circle_id,
                device_id,
                member_id,
                status,
                requested_at,
                updated_at,
                decided_by_member_id
            )
            VALUES (?, ?, ?, 'TRUSTED', ?, ?, ?)
            """,
            (
                circle_id,
                device_id,
                member_id,
                stamp,
                stamp,
                member_id,
            ),
        )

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
            VALUES (?, ?, NULL, 'TRUSTED', ?, ?, ?)
            """,
            (
                circle_id,
                device_id,
                stamp,
                member_id,
                "Initial circle creator device trust",
            ),
        )

        approvals._activate_approved_device(
            conn,
            circle_id=circle_id,
            device_id=device_id,
            member_id=member_id,
            stamp=stamp,
        )

        if hooks is not None:
            onboarding_hooks.initialize_new_circle_policy(
                hooks=hooks,
                circle_id=circle_id,
                creator_member_id=member_id,
                connection=conn,
            )

            onboarding_hooks.provision_activated_member(
                hooks=hooks,
                member_id=member_id,
                connection=conn,
            )

        resolved = identity.require_verification_identity(
            token=token,
            circle_id=circle_id,
            connection=conn,
        )

        member = membership.get_circle_member(
            circle_id,
            user_id,
            connection=conn,
        )

        return {
            "circle": {
                "circleId": circle_id,
                "circleName": name,
                "description": description,
                "createdByUserId": user_id,
                "createdAt": stamp,
            },
            "membership": member,
            "identity": resolved,
        }


INVITATION_TTL_HOURS = 24


def _invitation_code_hash(code):
    """Validate and hash an invitation bearer secret."""

    import hashlib
    import re

    if (
        not isinstance(code, str)
        or re.fullmatch(r"[A-Za-z0-9_-]{43}", code) is None
    ):
        _refuse(
            "INVALID_INVITATION",
            "The invitation is invalid or unavailable.",
            422,
        )

    return hashlib.sha256(
        code.encode("ascii")
    ).hexdigest()


def _require_circle_administrator(
    conn,
    token,
    circle_id,
    permission,
):
    """Require current device trust and administrator permission."""

    resolved = identity.require_verification_identity(
        token=token,
        circle_id=circle_id,
        connection=conn,
    )

    member = approvals._active_member(
        conn,
        circle_id,
        resolved["userId"],
    )

    if (
        "CIRCLE_ADMIN" not in member["roles"]
        or permission not in member["permissions"]
    ):
        _refuse(
            "CIRCLE_PERMISSION_REQUIRED",
            "Administrator permission is required.",
        )

    return resolved, member


def create_circle_invitation(
    *,
    token,
    circle_id,
):
    """Issue a single-use, 24-hour circle invitation."""

    import secrets

    from datetime import timedelta

    accounts._require_account_mode()

    with database.transaction() as conn:
        _, administrator = _require_circle_administrator(
            conn,
            token,
            circle_id,
            "INVITE_MEMBER",
        )

        invitation_id = "inv_" + str(uuid4())

        invitation_code = secrets.token_urlsafe(32)

        digest = _invitation_code_hash(
            invitation_code
        )

        now = accounts._now()

        created_at = accounts._stamp(now)

        expires_at = accounts._stamp(
            now + timedelta(
                hours=INVITATION_TTL_HOURS
            )
        )

        conn.execute(
            """
            INSERT INTO circle_invitations (
                invitation_id,
                circle_id,
                created_by_member_id,
                code_hash,
                created_at,
                expires_at,
                consumed_at,
                consumed_by_user_id,
                revoked_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?,
                NULL, NULL, NULL
            )
            """,
            (
                invitation_id,
                circle_id,
                administrator["memberId"],
                digest,
                created_at,
                expires_at,
            ),
        )

        return {
            "invitationId": invitation_id,
            "circleId": circle_id,
            "invitationCode": invitation_code,
            "createdAt": created_at,
            "expiresAt": expires_at,
            "status": "ISSUED",
        }


def list_circle_invitations(
    *,
    token,
    circle_id,
):
    """Return non-secret invitation history for an administrator."""

    from contextlib import closing

    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        _require_circle_administrator(
            conn,
            token,
            circle_id,
            "INVITE_MEMBER",
        )

        stamp = accounts._stamp(
            accounts._now()
        )

        rows = conn.execute(
            """
            SELECT
                invitation_id,
                circle_id,
                created_by_member_id,
                created_at,
                expires_at,
                consumed_at,
                revoked_at
            FROM circle_invitations
            WHERE circle_id = ?
            ORDER BY created_at DESC, invitation_id DESC
            """,
            (circle_id,),
        ).fetchall()

        invitations = []

        for row in rows:
            if row["consumed_at"] is not None:
                status = "USED"

            elif row["revoked_at"] is not None:
                status = "REVOKED"

            elif stamp >= row["expires_at"]:
                status = "EXPIRED"

            else:
                status = "ISSUED"

            invitations.append({
                "invitationId": row["invitation_id"],
                "circleId": row["circle_id"],
                "createdByMemberId": row["created_by_member_id"],
                "createdAt": row["created_at"],
                "expiresAt": row["expires_at"],
                "consumedAt": row["consumed_at"],
                "revokedAt": row["revoked_at"],
                "status": status,
            })

        return {
            "circleId": circle_id,
            "invitations": invitations,
        }


def _application_record(row):
    if row is None:
        return None

    return {
        "applicationId": row["application_id"],
        "invitationId": row["invitation_id"],
        "circleId": row["circle_id"],
        "userId": row["user_id"],
        "deviceId": row["device_id"],
        "status": row["status"],
        "submittedAt": row["submitted_at"],
        "updatedAt": row["updated_at"],
        "decidedAt": row["decided_at"],
        "decidedByMemberId": row["decided_by_member_id"],
        "approvedMemberId": row["approved_member_id"],
    }


def _invalid_invitation():
    _refuse(
        "INVALID_INVITATION",
        "The invitation is invalid or unavailable.",
        422,
    )


def accept_circle_invitation(
    *,
    token,
    invitation_code,
):
    """Consume an invitation and create a pending application."""

    accounts._require_account_mode()

    digest = _invitation_code_hash(
        invitation_code
    )

    with database.transaction() as conn:
        account, device = approvals._session_device(
            conn,
            token,
        )

        user_id = account["user_id"]
        device_id = device["deviceId"]

        _ensure_no_active_circle(
            conn,
            user_id,
        )

        _ensure_no_pending_application(
            conn,
            user_id,
        )

        stamp = accounts._stamp(
            accounts._now()
        )

        invitation = conn.execute(
            """
            SELECT *
            FROM circle_invitations
            WHERE code_hash = ?
            """,
            (digest,),
        ).fetchone()

        if (
            invitation is None
            or invitation["consumed_at"] is not None
            or invitation["revoked_at"] is not None
            or stamp < invitation["created_at"]
            or stamp >= invitation["expires_at"]
        ):
            _invalid_invitation()

        circle_id = invitation["circle_id"]

        issuer = membership.get_member_by_id(
            invitation["created_by_member_id"],
            connection=conn,
        )

        if (
            issuer is None
            or issuer["circleId"] != circle_id
            or issuer["status"] != "ACTIVE"
            or "CIRCLE_ADMIN" not in issuer["roles"]
            or "INVITE_MEMBER" not in issuer["permissions"]
        ):
            _invalid_invitation()

        approvals._active_member(
            conn,
            circle_id,
            issuer["userId"],
        )

        existing = membership.get_circle_member(
            circle_id,
            user_id,
            connection=conn,
        )

        if existing is not None:
            _refuse(
                "MEMBERSHIP_ALREADY_EXISTS",
                "An existing membership record requires review.",
                409,
            )

        application_id = "application_" + str(uuid4())

        consumed = conn.execute(
            """
            UPDATE circle_invitations

            SET consumed_at = ?,
                consumed_by_user_id = ?

            WHERE invitation_id = ?
              AND consumed_at IS NULL
              AND revoked_at IS NULL
              AND created_at <= ?
              AND expires_at > ?
            """,
            (
                stamp,
                user_id,
                invitation["invitation_id"],
                stamp,
                stamp,
            ),
        )

        if consumed.rowcount != 1:
            _invalid_invitation()

        conn.execute(
            """
            INSERT INTO membership_applications (
                application_id,
                invitation_id,
                circle_id,
                user_id,
                device_id,
                status,
                submitted_at,
                updated_at,
                decided_at,
                decided_by_member_id,
                approved_member_id
            )
            VALUES (
                ?, ?, ?, ?, ?,
                'PENDING_APPROVAL',
                ?, ?,
                NULL, NULL, NULL
            )
            """,
            (
                application_id,
                invitation["invitation_id"],
                circle_id,
                user_id,
                device_id,
                stamp,
                stamp,
            ),
        )

        application = conn.execute(
            """
            SELECT *
            FROM membership_applications
            WHERE application_id = ?
            """,
            (application_id,),
        ).fetchone()

        return {
            "application": _application_record(application),
            "verificationAccessGranted": False,
        }


def _get_application(conn, application_id):
    return conn.execute(
        """
        SELECT *
        FROM membership_applications
        WHERE application_id = ?
        """,
        (application_id,),
    ).fetchone()


def _validate_application_binding(conn, application):
    invitation = conn.execute(
        """
        SELECT *
        FROM circle_invitations
        WHERE invitation_id = ?
        """,
        (application["invitation_id"],),
    ).fetchone()

    device = conn.execute(
        """
        SELECT d.owner_id
        FROM devices AS d
        JOIN account_devices AS a
            ON a.device_id = d.id
        WHERE d.id = ?
        """,
        (application["device_id"],),
    ).fetchone()

    if (
        invitation is None
        or invitation["circle_id"] != application["circle_id"]
        or invitation["consumed_by_user_id"] != application["user_id"]
        or invitation["consumed_at"] != application["submitted_at"]
        or device is None
        or device["owner_id"] != application["user_id"]
    ):
        raise membership.MembershipError(
            "Inconsistent membership application binding."
        )


def decide_membership_application(
    *,
    token,
    circle_id,
    application_id,
    decision,
    expected_updated_at,
    hooks=None,
):
    """Approve or reject a pending membership application."""

    accounts._require_account_mode()

    if decision not in ("APPROVE", "REJECT"):
        _refuse(
            "INVALID_MEMBERSHIP_DECISION",
            "Decision must be APPROVE or REJECT.",
            422,
        )

    if (
        not isinstance(application_id, str)
        or not application_id
        or not isinstance(expected_updated_at, str)
        or not expected_updated_at
    ):
        _refuse(
            "INVALID_INPUT",
            "Application identity and version are required.",
            422,
        )

    with database.transaction() as conn:
        resolved, administrator = _require_circle_administrator(
            conn,
            token,
            circle_id,
            "APPROVE_MEMBERSHIP",
        )

        application = _get_application(
            conn,
            application_id,
        )

        if (
            application is None
            or application["circle_id"] != circle_id
        ):
            _refuse(
                "APPLICATION_NOT_FOUND",
                "Membership application not found.",
                404,
            )

        if (
            application["status"] != "PENDING_APPROVAL"
            or application["updated_at"] != expected_updated_at
        ):
            _refuse(
                "MEMBERSHIP_APPLICATION_CONFLICT",
                "The membership application has changed.",
                409,
            )

        _validate_application_binding(
            conn,
            application,
        )

        applicant_id = application["user_id"]

        if applicant_id == resolved["userId"]:
            _refuse(
                "MEMBERSHIP_APPROVAL_FORBIDDEN",
                "Self-approval is forbidden.",
            )

        decided_at = accounts._stamp(
            accounts._now()
        )

        if decided_at < application["updated_at"]:
            _refuse(
                "MEMBERSHIP_APPLICATION_CONFLICT",
                "Application time is inconsistent.",
                409,
            )

        approved_member_id = None

        if decision == "APPROVE":
            _ensure_no_active_circle(
                conn,
                applicant_id,
            )

            existing = membership.get_circle_member(
                circle_id,
                applicant_id,
                connection=conn,
            )

            if existing is not None:
                _refuse(
                    "MEMBERSHIP_ALREADY_EXISTS",
                    "An existing membership requires review.",
                    409,
                )

            target = conn.execute(
                """
                SELECT
                    d.trust_status,
                    d.compromised_at,
                    c.revoked_at
                FROM devices AS d
                JOIN account_device_credentials AS c
                    ON c.device_id = d.id
                WHERE d.id = ?
                  AND d.owner_id = ?
                """,
                (
                    application["device_id"],
                    applicant_id,
                ),
            ).fetchone()

            if (
                target is None
                or target["trust_status"] not in ("active", "suspended")
                or target["compromised_at"] is not None
                or target["revoked_at"] is not None
            ):
                _refuse(
                    "APPLICANT_DEVICE_UNAVAILABLE",
                    "The applicant device is unavailable.",
                    409,
                )

            approved_member_id = "member_" + str(uuid4())

            membership_stamp = clock.format_internal_timestamp(
                clock.now()
            )

            conn.execute(
                """
                INSERT INTO circle_members (
                    member_id,
                    circle_id,
                    user_id,
                    status,
                    joined_at,
                    updated_at
                )
                VALUES (?, ?, ?, 'ACTIVE', ?, ?)
                """,
                (
                    approved_member_id,
                    circle_id,
                    applicant_id,
                    membership_stamp,
                    membership_stamp,
                ),
            )

            conn.execute(
                """
                INSERT INTO member_roles (
                    member_id,
                    role
                )
                VALUES (?, 'MEMBER')
                """,
                (approved_member_id,),
            )

            conn.execute(
                '''
                INSERT INTO member_permissions (
                    member_id,
                    permission
                )
                VALUES (?, 'CORROBORATE_REQUEST')
                ''',
                (approved_member_id,),
            )

            membership._save_snapshot(
                conn,
                approved_member_id,
                membership_stamp,
                "Approved membership application",
            )

            new_status = "APPROVED"

        else:
            new_status = "REJECTED"

        updated = conn.execute(
            """
            UPDATE membership_applications
            SET status = ?,
                updated_at = ?,
                decided_at = ?,
                decided_by_member_id = ?,
                approved_member_id = ?
            WHERE application_id = ?
              AND circle_id = ?
              AND status = 'PENDING_APPROVAL'
              AND updated_at = ?
            """,
            (
                new_status,
                decided_at,
                decided_at,
                administrator["memberId"],
                approved_member_id,
                application_id,
                circle_id,
                expected_updated_at,
            ),
        )

        if updated.rowcount != 1:
            _refuse(
                "MEMBERSHIP_APPLICATION_CONFLICT",
                "The membership application has changed.",
                409,
            )

        result = _get_application(
            conn,
            application_id,
        )

        member = None

        if approved_member_id is not None:
            if hooks is not None:
                onboarding_hooks.provision_activated_member(
                    hooks=hooks,
                    member_id=approved_member_id,
                    connection=conn,
                )

            member = membership.get_member_by_id(
                approved_member_id,
                connection=conn,
            )

        return {
            "application": _application_record(result),
            "membership": member,
            "verificationAccessGranted": False,
        }


def _circle_record(row):
    if row is None:
        return None

    return {
        "circleId": row["id"],
        "circleName": row["name"],
        "description": row["description"],
        "createdByUserId": row["created_by_user_id"],
        "createdAt": row["created_at"],
    }


def _get_circle(conn, circle_id):
    return conn.execute(
        """
        SELECT *
        FROM circles
        WHERE id = ?
        """,
        (circle_id,),
    ).fetchone()


def get_onboarding_status(*, token):
    """Return the authoritative account onboarding state."""

    from contextlib import closing

    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        resolved = identity.resolve_account_identity(
            token=token,
            connection=conn,
        )

        user_id = resolved["userId"]

        application = conn.execute(
            """
            SELECT *
            FROM membership_applications
            WHERE user_id = ?
            ORDER BY
                CASE
                    WHEN status = 'PENDING_APPROVAL'
                    THEN 0
                    ELSE 1
                END,
                submitted_at DESC,
                application_id DESC
            LIMIT 1
            """,
            (user_id,),
        ).fetchone()

        if application is not None:
            _validate_application_binding(
                conn,
                application,
            )

        application_data = _application_record(
            application
        )

        circle = None
        member = None
        application_circle = None

        if application is not None:
            application_circle = _circle_record(
                _get_circle(
                    conn,
                    application["circle_id"],
                )
            )

        if resolved["circleId"] is not None:
            circle = _circle_record(
                _get_circle(
                    conn,
                    resolved["circleId"],
                )
            )

            member = approvals._active_member(
                conn,
                resolved["circleId"],
                user_id,
            )

        if resolved["deviceId"] is None:
            state = "DEVICE_REGISTRATION_REQUIRED"

        elif resolved["circleId"] is None:
            if (
                application is not None
                and application["status"] == "PENDING_APPROVAL"
            ):
                state = "MEMBERSHIP_PENDING"

            elif (
                application is not None
                and application["status"] == "REJECTED"
            ):
                state = "MEMBERSHIP_REJECTED"

            else:
                state = "CIRCLE_REQUIRED"

        elif resolved["verificationAccessGranted"]:
            state = "VERIFICATION_READY"

        elif resolved["circleTrustStatus"] == "PENDING_APPROVAL":
            state = "DEVICE_APPROVAL_PENDING"

        elif resolved["circleTrustStatus"] == "REJECTED":
            state = "DEVICE_APPROVAL_REJECTED"

        elif resolved["circleTrustStatus"] in (
            "NOT_APPROVED",
            None,
        ):
            state = "DEVICE_APPROVAL_REQUIRED"

        else:
            state = "DEVICE_UNAVAILABLE"

        can_create_or_join = (
            resolved["deviceId"] is not None
            and resolved["circleId"] is None
            and state in (
                "CIRCLE_REQUIRED",
                "MEMBERSHIP_REJECTED",
            )
        )

        can_request_device_approval = (
            member is not None
            and state in (
                "DEVICE_APPROVAL_REQUIRED",
                "DEVICE_APPROVAL_REJECTED",
            )
        )

        return {
            "state": state,
            "identity": resolved,
            "circle": circle,
            "membership": member,
            "membershipApplication": application_data,
            "applicationCircle": application_circle,
            "canCreateCircle": can_create_or_join,
            "canJoinCircle": can_create_or_join,
            "canRequestDeviceApproval": (
                can_request_device_approval
            ),
            "verificationAccessGranted": (
                resolved["verificationAccessGranted"]
            ),
        }


def list_pending_membership_applications(
    *,
    token,
    circle_id,
):
    """Return pending applications to authorized administrators."""

    from contextlib import closing

    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        resolved, _ = _require_circle_administrator(
            conn,
            token,
            circle_id,
            "APPROVE_MEMBERSHIP",
        )

        rows = conn.execute(
            """
            SELECT
                a.*,
                u.name AS applicant_name,
                d.device_name,
                d.device_type,
                d.trust_status AS device_status,
                d.compromised_at,
                c.device_id AS recognition_device_id,
                c.revoked_at

            FROM membership_applications AS a

            JOIN users AS u
                ON u.id = a.user_id

            JOIN devices AS d
                ON d.id = a.device_id

            LEFT JOIN account_device_credentials AS c
                ON c.device_id = a.device_id

            WHERE a.circle_id = ?
              AND a.status = 'PENDING_APPROVAL'

            ORDER BY
                a.submitted_at,
                a.application_id
            """,
            (circle_id,),
        ).fetchall()

        applications = []

        for row in rows:
            _validate_application_binding(
                conn,
                row,
            )

            record = _application_record(row)

            existing = membership.get_circle_member(
                circle_id,
                row["user_id"],
                connection=conn,
            )

            active_circle = conn.execute(
                """
                SELECT 1
                FROM circle_members
                WHERE user_id = ?
                  AND status = 'ACTIVE'
                LIMIT 1
                """,
                (row["user_id"],),
            ).fetchone()

            device_available = (
                row["device_status"] in (
                    "active",
                    "suspended",
                )
                and row["compromised_at"] is None
                and row["recognition_device_id"] is not None
                and row["revoked_at"] is None
            )

            can_reject = (
                row["user_id"] != resolved["userId"]
            )

            can_approve = (
                can_reject
                and device_available
                and active_circle is None
                and existing is None
            )

            record.update({
                "fullName": row["applicant_name"],
                "deviceName": row["device_name"],
                "deviceType": row["device_type"],
                "deviceStatus": (
                    row["device_status"].upper()
                ),
                "canApprove": can_approve,
                "canReject": can_reject,
            })

            applications.append(record)

        return {
            "circleId": circle_id,
            "pendingApplications": applications,
        }


def get_account_circle(*, token, circle_id):
    """Return the circle directory to an authorized member."""

    from contextlib import closing

    from app import circle_device_trust as trust
    from app import device_registry

    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("BEGIN")

        resolved = identity.require_verification_identity(
            token=token,
            circle_id=circle_id,
            connection=conn,
        )

        viewer = approvals._active_member(
            conn,
            circle_id,
            resolved["userId"],
        )

        circle = _circle_record(
            _get_circle(
                conn,
                circle_id,
            )
        )

        if circle is None:
            raise membership.MembershipError(
                "Circle record is unavailable."
            )

        member_rows = conn.execute(
            """
            SELECT
                m.member_id,
                m.user_id,
                u.name AS full_name

            FROM circle_members AS m

            JOIN users AS u
                ON u.id = m.user_id

            WHERE m.circle_id = ?
              AND m.status IN (
                  'ACTIVE',
                  'SUSPENDED',
                  'REMOVED'
              )

            ORDER BY
                u.name,
                m.member_id
            """,
            (circle_id,),
        ).fetchall()

        members = []

        for row in member_rows:
            record = membership.get_member_by_id(
                row["member_id"],
                connection=conn,
            )

            if record is None:
                raise membership.MembershipError(
                    "Circle membership is unavailable."
                )

            record = dict(record)

            record["fullName"] = row["full_name"]

            record["isCurrentUser"] = (
                row["user_id"] == resolved["userId"]
            )

            members.append(record)

        device_rows = conn.execute(
            """
            SELECT
                t.device_id,
                t.member_id,
                m.user_id,
                m.status AS membership_status,
                u.name AS full_name,
                d.device_name,
                d.device_type,
                d.created_at,
                d.last_used

            FROM circle_device_trust AS t

            JOIN circle_members AS m
                ON m.member_id = t.member_id

            JOIN users AS u
                ON u.id = m.user_id

            JOIN devices AS d
                ON d.id = t.device_id

            WHERE t.circle_id = ?

            ORDER BY
                u.name,
                d.device_name,
                t.device_id
            """,
            (circle_id,),
        ).fetchall()

        devices = []

        for row in device_rows:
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

            device = device_registry.get_device_by_id(
                row["device_id"],
                connection=conn,
            )

            if device is None:
                raise membership.MembershipError(
                    "Circle device is unavailable."
                )

            devices.append({
                "deviceId": row["device_id"],
                "memberId": row["member_id"],
                "userId": row["user_id"],
                "fullName": row["full_name"],
                "deviceName": row["device_name"],
                "deviceType": row["device_type"],
                "deviceStatus": device["status"],
                "membershipStatus": (
                    row["membership_status"]
                ),
                "circleTrustStatus": approval["status"],
                "createdAt": row["created_at"],
                "lastUsed": row["last_used"],
                "compromisedAt": device["compromisedAt"],
                "isOwnDevice": (
                    row["user_id"] == resolved["userId"]
                ),
                "isCurrentDevice": (
                    row["device_id"] == resolved["deviceId"]
                ),
                "canReportCompromised": (
                    row["user_id"] == resolved["userId"]
                    and device["status"] in (
                        "ACTIVE",
                        "SUSPENDED",
                    )
                ),
            })

        is_admin = (
            "CIRCLE_ADMIN" in viewer["roles"]
        )

        return {
            "circle": circle,
            "currentMembership": viewer,
            "members": members,
            "devices": devices,
            "permissions": {
                "canInviteMembers": (
                    is_admin
                    and "INVITE_MEMBER" in viewer["permissions"]
                ),
                "canApproveMembership": (
                    is_admin
                    and "APPROVE_MEMBERSHIP" in viewer["permissions"]
                ),
                "canApproveDevices": (
                    is_admin
                    and "APPROVE_MEMBERSHIP" in viewer["permissions"]
                ),
            },
        }

def get_account_circle_policy(*, token, circle_id):
    """Return the current persisted policy to an authorized circle member."""

    import sqlite3
    from contextlib import closing

    from policy.repositories.policy_repository import get_current_policy

    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        resolved = identity.require_verification_identity(
            token=token,
            circle_id=circle_id,
            connection=conn,
        )

        approvals._active_member(
            conn,
            circle_id,
            resolved["userId"],
        )

        circle = _circle_record(
            _get_circle(conn, circle_id)
        )

        if circle is None:
            _refuse(
                "CIRCLE_UNAVAILABLE",
                "Circle record is unavailable.",
                404,
            )

        try:
            policy = get_current_policy(conn, circle_id)

        except (sqlite3.Error, ValueError, TypeError, KeyError):
            _refuse(
                "POLICY_UNAVAILABLE",
                "Current circle policy is unavailable.",
                503,
            )

        if policy is None:
            _refuse(
                "POLICY_UNAVAILABLE",
                "Current circle policy is unavailable.",
                503,
            )

        return {
            "circleId": circle["circleId"],
            "circleName": circle["circleName"],
            "policyVersion": policy.policy_version,
            "membership": {
                "eligibleStatus": policy.eligible_status,
            },
            "corroboration": {
                "requiredCount": policy.required_count,
                "distinctMembersOnly": policy.distinct_members_only,
                "requesterAllowed": policy.requester_allowed,
                "expectedSenderAllowed": policy.expected_sender_allowed,
                "requiredRole": policy.required_role,
                "requiredPermission": policy.required_permission,
                "conflictRule": policy.conflict_rule,
            },
            "timing": {
                "corroborationUnlockMinutes": policy.unlock_minutes,
                "requestExpiryMinutes": policy.expiry_minutes,
                "earlyCorroborationAllowed": policy.early_corroboration_allowed,
                "sharedClockRequired": policy.shared_clock_required,
            },
            "proof": {
                "midnightRequired": policy.midnight_required,
                "failClosed": policy.fail_closed,
                "verificationMode": policy.verification_mode,
            },
        }
