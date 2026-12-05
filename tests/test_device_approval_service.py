"""Authorization and persistence tests for device approvals."""

from datetime import datetime, timedelta, timezone

import pytest

from app import database, clock
from app import account_service as accounts
from app import membership_service
from app import device_onboarding_service as onboarding
from app import device_approval_service as approvals
from app import circle_device_trust as trust


PASSWORD = "Approval-Workflow-Test-Password"
CIRCLE_ID = "circle_approval_test"


@pytest.fixture
def approval_db(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "approval-test.db",
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    current_time = [
        datetime(
            2026, 12, 1, 10, 0, 0,
            tzinfo=timezone.utc,
        )
    ]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current_time[0],
    )

    database.initialize_database()

    identities = {}

    for name in ("admin", "member", "outsider"):
        email = name + "@example.test"

        accounts.register_account(
            full_name=name.title(),
            email=email,
            password=PASSWORD,
            confirm_password=PASSWORD,
        )

        session = accounts.login_account(
            email=email,
            password=PASSWORD,
        )

        device = onboarding.register_account_device(
            token=session["accessToken"],
            device_name=name.title() + " Phone",
            device_type="mobile",
        )
        # Registration returns a rotated session.
        session["accessToken"] = device["accessToken"]

        identities[name] = {
            "token": session["accessToken"],
            "userId": session["userId"],
            "deviceId": device["deviceId"],
            "memberId": "member_" + name,
        }

    current_time[0] += timedelta(seconds=10)

    stamp = clock.format_timestamp(
        clock.now()
    )

    admin = identities["admin"]

    with database.transaction() as conn:
        conn.execute(
            """
            INSERT INTO circles (
                id, name, created_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                CIRCLE_ID,
                "Approval Test Circle",
                admin["userId"],
                stamp,
            ),
        )

        for name in ("admin", "member"):
            identity = identities[name]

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
                    identity["memberId"],
                    CIRCLE_ID,
                    identity["userId"],
                    stamp,
                    stamp,
                ),
            )

            conn.execute(
                """
                INSERT INTO member_roles
                VALUES (?, 'MEMBER')
                """,
                (identity["memberId"],),
            )

            if name == "admin":
                conn.execute(
                    """
                    INSERT INTO member_roles
                    VALUES (?, 'CIRCLE_ADMIN')
                    """,
                    (identity["memberId"],),
                )

                conn.execute(
                    """
                    INSERT INTO member_permissions
                    VALUES (?, 'APPROVE_MEMBERSHIP')
                    """,
                    (identity["memberId"],),
                )

            membership_service._save_snapshot(
                conn,
                identity["memberId"],
                stamp,
                "Synthetic approval test membership",
            )

        conn.execute(
            """
            UPDATE devices
            SET trust_status = 'active'
            WHERE id = ?
            """,
            (admin["deviceId"],),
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
                admin["deviceId"],
                stamp,
                "Synthetic administrator activation",
            ),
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
                CIRCLE_ID,
                admin["deviceId"],
                admin["memberId"],
                stamp,
                stamp,
                admin["memberId"],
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
                CIRCLE_ID,
                admin["deviceId"],
                stamp,
                admin["memberId"],
                "Synthetic administrator trust",
            ),
        )

    return identities, current_time


def request(env, name="member"):
    identities, current_time = env

    current_time[0] += timedelta(seconds=10)

    return approvals.request_device_approval(
        token=identities[name]["token"],
        circle_id=CIRCLE_ID,
    )


def decide(
    env,
    pending,
    decision="APPROVE",
    actor="admin",
    **overrides,
):
    identities, current_time = env

    current_time[0] += timedelta(seconds=10)

    values = {
        "token": identities[actor]["token"],
        "circle_id": CIRCLE_ID,
        "device_id": pending["deviceId"],
        "decision": decision,
        "expected_updated_at": pending["updatedAt"],
    }

    values.update(overrides)

    return approvals.decide_device_approval(
        **values
    )


def test_request_device_approval(approval_db):
    pending = request(approval_db)

    assert pending["status"] == "PENDING_APPROVAL"
    assert pending["memberId"] == "member_member"

    assert not trust.is_circle_device_approved_now(
        CIRCLE_ID,
        pending["deviceId"],
    )


def test_duplicate_request_is_idempotent(approval_db):
    first = request(approval_db)
    second = request(approval_db)

    assert first == second

    assert len(
        trust.get_circle_device_trust_history(
            CIRCLE_ID,
            first["deviceId"],
        )
    ) == 1


def test_nonmember_cannot_request_approval(approval_db):
    with pytest.raises(accounts.AccountError) as exc:
        request(
            approval_db,
            name="outsider",
        )

    assert exc.value.code == (
        "ACTIVE_MEMBERSHIP_REQUIRED"
    )


def test_admin_approves_device(approval_db):
    pending = request(approval_db)

    result = decide(approval_db, pending)

    assert result["status"] == "TRUSTED"

    assert result["decidedByMemberId"] == (
        "member_admin"
    )


def test_admin_rejects_device(approval_db):
    pending = request(approval_db)

    result = decide(
        approval_db,
        pending,
        decision="REJECT",
    )

    assert result["status"] == "REJECTED"


def test_member_cannot_approve_device(approval_db):
    pending = request(approval_db)

    with pytest.raises(accounts.AccountError) as exc:
        decide(
            approval_db,
            pending,
            actor="member",
        )

    assert exc.value.code == (
        "DEVICE_APPROVAL_FORBIDDEN"
    )


def test_stale_approval_refused(approval_db):
    pending = request(approval_db)

    with pytest.raises(accounts.AccountError) as exc:
        decide(
            approval_db,
            pending,
            expected_updated_at="outdated",
        )

    assert exc.value.code == (
        "DEVICE_APPROVAL_CONFLICT"
    )


def test_duplicate_decision_refused(approval_db):
    pending = request(approval_db)

    decide(approval_db, pending)

    with pytest.raises(accounts.AccountError) as exc:
        decide(approval_db, pending)

    assert exc.value.code == (
        "DEVICE_APPROVAL_CONFLICT"
    )


def test_rejected_device_can_request_again(approval_db):
    pending = request(approval_db)

    decide(
        approval_db,
        pending,
        decision="REJECT",
    )

    new_request = request(approval_db)

    assert new_request["status"] == (
        "PENDING_APPROVAL"
    )

    assert new_request["updatedAt"] != (
        pending["updatedAt"]
    )

    history = trust.get_circle_device_trust_history(
        CIRCLE_ID,
        pending["deviceId"],
    )

    assert [
        item["newStatus"]
        for item in history
    ] == [
        "PENDING_APPROVAL",
        "REJECTED",
        "PENDING_APPROVAL",
    ]




def suspend_approved_test_device(env, name="member"):
    """Synthetic administrative suspension for regression tests."""

    identities, current_time = env

    current_time[0] += timedelta(seconds=10)

    stamp = clock.format_timestamp(
        clock.now()
    )

    device_id = identities[name]["deviceId"]

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE devices
            SET trust_status = 'suspended'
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
            VALUES (?, 'ACTIVE', 'SUSPENDED', ?, ?)
            """,
            (
                device_id,
                stamp,
                "Synthetic administrative suspension",
            ),
        )


def test_approval_does_not_bypass_global_trust(
    approval_db,
):
    identities, _ = approval_db

    pending = request(approval_db)

    decide(approval_db, pending)

    suspend_approved_test_device(approval_db)

    member = identities["member"]

    assert trust.is_circle_device_approved_now(
        CIRCLE_ID,
        member["deviceId"],
    )

    assert not trust.is_circle_device_trusted_now(
        circle_id=CIRCLE_ID,
        member_id=member["memberId"],
        user_id=member["userId"],
        device_id=member["deviceId"],
    )


def test_compromised_admin_cannot_approve(
    approval_db,
):
    from app import device_registry

    identities, current_time = approval_db

    pending = request(approval_db)

    current_time[0] += timedelta(seconds=10)

    admin = identities["admin"]

    device_registry.mark_device_compromised(
        admin["deviceId"],
        admin["userId"],
    )

    with pytest.raises(accounts.AccountError) as exc:
        decide(approval_db, pending)

    assert exc.value.code == "DEVICE_UNAVAILABLE"


def test_compromised_target_cannot_be_approved(
    approval_db,
):
    from app import device_registry

    identities, current_time = approval_db

    pending = request(approval_db)

    current_time[0] += timedelta(seconds=10)

    member = identities["member"]

    device_registry.mark_device_compromised(
        member["deviceId"],
        member["userId"],
    )

    with pytest.raises(accounts.AccountError) as exc:
        decide(approval_db, pending)

    assert exc.value.code == "DEVICE_UNAVAILABLE"


def test_approval_history_preserved(approval_db):
    pending = request(approval_db)

    result = decide(
        approval_db,
        pending,
    )

    earlier = trust._parse_timestamp(
        pending["updatedAt"]
    )

    approved = trust._parse_timestamp(
        result["updatedAt"]
    )

    assert not trust.is_circle_device_approved_at(
        CIRCLE_ID,
        pending["deviceId"],
        earlier,
    )

    assert trust.is_circle_device_approved_at(
        CIRCLE_ID,
        pending["deviceId"],
        approved,
    )


def test_logged_out_admin_cannot_approve(
    approval_db,
):
    identities, _ = approval_db

    pending = request(approval_db)

    accounts.logout_account(
        identities["admin"]["token"]
    )

    with pytest.raises(accounts.AccountError) as exc:
        decide(approval_db, pending)

    assert exc.value.code == "UNAUTHENTICATED"


def test_invalid_approval_decision(approval_db):
    pending = request(approval_db)

    with pytest.raises(accounts.AccountError) as exc:
        decide(
            approval_db,
            pending,
            decision="INVALID",
        )

    assert exc.value.code == (
        "INVALID_APPROVAL_DECISION"
    )


def sign_test_payload(identity, circle_id=CIRCLE_ID):
    from app.device_signing import sign_as_device

    payload = {
        "deviceId": identity["deviceId"],
        "circleId": circle_id,
        "test": "Synthetic signing boundary test",
    }

    signature = sign_as_device(
        authenticated_user_id=identity["userId"],
        device_id=identity["deviceId"],
        circle_id=circle_id,
        payload=payload,
    )

    return payload, signature


def activate_test_device(env, name="member"):
    """Synthetic fixture activation, not a production operation."""

    identities, current_time = env

    current_time[0] += timedelta(seconds=10)

    stamp = clock.format_timestamp(
        clock.now()
    )

    identity = identities[name]

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE devices
            SET trust_status = 'active'
            WHERE id = ?
            """,
            (identity["deviceId"],),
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
                identity["deviceId"],
                stamp,
                "Synthetic signing test activation",
            ),
        )


def test_account_signing_requires_circle_approval(
    approval_db,
):
    identities, _ = approval_db

    activate_test_device(approval_db)

    with pytest.raises(
        PermissionError,
        match="Circle-specific device trust required",
    ):
        sign_test_payload(
            identities["member"]
        )


def test_account_signing_rejects_pending_approval(
    approval_db,
):
    identities, _ = approval_db

    request(approval_db)

    activate_test_device(approval_db)

    with pytest.raises(
        PermissionError,
        match="Circle-specific device trust required",
    ):
        sign_test_payload(
            identities["member"]
        )


def test_account_signing_rejects_rejected_device(
    approval_db,
):
    identities, _ = approval_db

    pending = request(approval_db)

    decide(
        approval_db,
        pending,
        decision="REJECT",
    )

    activate_test_device(approval_db)

    with pytest.raises(
        PermissionError,
        match="Circle-specific device trust required",
    ):
        sign_test_payload(
            identities["member"]
        )


def test_account_signing_approved_device(
    approval_db,
):
    import base64

    from app import device_registry
    from shared.canonical import canonical_serialize

    identities, _ = approval_db

    pending = request(approval_db)

    decide(approval_db, pending)

    member = identities["member"]

    payload, signature = sign_test_payload(
        member
    )

    public_key = device_registry.get_device_public_key(
        member["deviceId"]
    )

    public_key.verify(
        base64.b64decode(signature, validate=True),
        canonical_serialize(payload),
    )


def test_account_signing_rejects_revoked_recognition(
    approval_db,
):
    identities, _ = approval_db

    pending = request(approval_db)

    decide(approval_db, pending)

    member = identities["member"]

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE account_device_credentials
            SET revoked_at = ?
            WHERE device_id = ?
            """,
            (
                accounts._stamp(accounts._now()),
                member["deviceId"],
            ),
        )

    with pytest.raises(
        PermissionError,
        match="Device recognition credential unavailable",
    ):
        sign_test_payload(member)


def test_account_signing_rejects_compromised_device(
    approval_db,
):
    from app import device_registry

    identities, current_time = approval_db

    pending = request(approval_db)

    decide(approval_db, pending)

    member = identities["member"]

    current_time[0] += timedelta(seconds=10)

    device_registry.mark_device_compromised(
        member["deviceId"],
        member["userId"],
    )

    with pytest.raises(PermissionError):
        sign_test_payload(member)


def test_account_signing_rejects_other_circle(
    approval_db,
):
    identities, _ = approval_db

    pending = request(approval_db)

    decide(approval_db, pending)

    member = identities["member"]

    stamp = clock.format_timestamp(
        clock.now()
    )

    with database.transaction() as conn:
        conn.execute(
            """
            INSERT INTO circles (
                id, name, created_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "circle_other_test",
                "Other Synthetic Circle",
                member["userId"],
                stamp,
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
                "member_other_test",
                "circle_other_test",
                member["userId"],
                stamp,
                stamp,
            ),
        )

        membership_service._save_snapshot(
            conn,
            "member_other_test",
            stamp,
            "Synthetic other-circle membership",
        )

    with pytest.raises(
        PermissionError,
        match="Circle-specific device trust required",
    ):
        sign_test_payload(
            member,
            circle_id="circle_other_test",
        )


def test_old_decision_cannot_approve_new_request(
    approval_db,
):
    first = request(approval_db)

    decide(
        approval_db,
        first,
        decision="REJECT",
    )

    second = request(approval_db)

    assert first["updatedAt"] != second["updatedAt"]

    with pytest.raises(accounts.AccountError) as exc:
        decide(approval_db, first)

    assert exc.value.code == "DEVICE_APPROVAL_CONFLICT"

    current = trust.get_circle_device_trust(
        CIRCLE_ID,
        second["deviceId"],
    )

    assert current["status"] == "PENDING_APPROVAL"


def test_administrator_permission_removed(
    approval_db,
):
    identities, current_time = approval_db

    pending = request(approval_db)

    current_time[0] += timedelta(seconds=10)

    stamp = clock.format_timestamp(
        clock.now()
    )

    admin = identities["admin"]

    with database.transaction() as conn:
        conn.execute(
            """
            DELETE FROM member_permissions
            WHERE member_id = ?
              AND permission = 'APPROVE_MEMBERSHIP'
            """,
            (admin["memberId"],),
        )

        conn.execute(
            """
            UPDATE circle_members
            SET updated_at = ?
            WHERE member_id = ?
            """,
            (
                stamp,
                admin["memberId"],
            ),
        )

        membership_service._save_snapshot(
            conn,
            admin["memberId"],
            stamp,
            "Synthetic permission removal",
        )

    with pytest.raises(accounts.AccountError) as exc:
        decide(approval_db, pending)

    assert exc.value.code == "DEVICE_APPROVAL_FORBIDDEN"


def test_concurrent_approval_decisions(
    approval_db,
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    identities, current_time = approval_db

    pending = request(approval_db)

    current_time[0] += timedelta(seconds=10)

    barrier = Barrier(2)

    def attempt(decision):
        barrier.wait(timeout=10)

        try:
            result = approvals.decide_device_approval(
                token=identities["admin"]["token"],
                circle_id=CIRCLE_ID,
                device_id=pending["deviceId"],
                decision=decision,
                expected_updated_at=pending["updatedAt"],
            )

            return result["status"]

        except accounts.AccountError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                attempt,
                ("APPROVE", "REJECT"),
            )
        )

    assert results.count(
        "DEVICE_APPROVAL_CONFLICT"
    ) == 1

    assert sum(
        result in ("TRUSTED", "REJECTED")
        for result in results
    ) == 1

    history = trust.get_circle_device_trust_history(
        CIRCLE_ID,
        pending["deviceId"],
    )

    assert len(history) == 2


def test_administrator_cannot_approve_own_new_device(
    approval_db,
):
    identities, _ = approval_db

    admin = identities["admin"]

    session = accounts.login_account(
        email="admin@example.test",
        password=PASSWORD,
    )

    new_device = onboarding.register_account_device(
        token=session["accessToken"],
        device_name="Additional Administrator Device",
        device_type="mobile",
    )
    # Registration returns a rotated session.
    session["accessToken"] = new_device["accessToken"]

    pending = approvals.request_device_approval(
        token=session["accessToken"],
        circle_id=CIRCLE_ID,
    )

    assert pending["deviceId"] == new_device["deviceId"]

    with pytest.raises(accounts.AccountError) as exc:
        decide(
            approval_db,
            pending,
            token=admin["token"],
        )

    assert exc.value.code == "SELF_APPROVAL_FORBIDDEN"


def test_identity_trusted_administrator(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    admin = identities["admin"]

    result = identity.require_verification_identity(
        token=admin["token"],
        circle_id=CIRCLE_ID,
    )

    assert result["userId"] == admin["userId"]
    assert result["deviceId"] == admin["deviceId"]
    assert result["memberId"] == admin["memberId"]
    assert result["circleId"] == CIRCLE_ID
    assert result["verificationAccessGranted"] is True


def test_identity_member_without_approval(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    member = identities["member"]

    result = identity.resolve_account_identity(
        token=member["token"],
    )

    assert result["membershipStatus"] == "ACTIVE"
    assert result["circleTrustStatus"] == "NOT_APPROVED"
    assert result["verificationAccessGranted"] is False


def test_identity_pending_device(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    request(approval_db)

    result = identity.resolve_account_identity(
        token=identities["member"]["token"],
    )

    assert result["circleTrustStatus"] == "PENDING_APPROVAL"
    assert result["verificationAccessGranted"] is False


def test_identity_rejected_device(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    pending = request(approval_db)

    decide(
        approval_db,
        pending,
        decision="REJECT",
    )

    result = identity.resolve_account_identity(
        token=identities["member"]["token"],
    )

    assert result["circleTrustStatus"] == "REJECTED"
    assert result["verificationAccessGranted"] is False


def test_identity_approval_with_later_global_suspension(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    pending = request(approval_db)

    decide(approval_db, pending)

    suspend_approved_test_device(approval_db)

    result = identity.resolve_account_identity(
        token=identities["member"]["token"],
    )

    assert result["circleTrustStatus"] == "TRUSTED"
    assert result["deviceStatus"] == "SUSPENDED"
    assert result["verificationAccessGranted"] is False


def test_identity_approved_active_device(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    pending = request(approval_db)

    decide(approval_db, pending)

    member = identities["member"]

    result = identity.require_verification_identity(
        token=member["token"],
        circle_id=CIRCLE_ID,
    )

    assert result["deviceId"] == member["deviceId"]
    assert result["circleTrustStatus"] == "TRUSTED"
    assert result["deviceStatus"] == "ACTIVE"
    assert result["verificationAccessGranted"] is True


def test_identity_wrong_circle_refused(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    with pytest.raises(accounts.AccountError) as exc:
        identity.require_verification_identity(
            token=identities["admin"]["token"],
            circle_id="circle_other",
        )

    assert exc.value.code == "ACTIVE_MEMBERSHIP_REQUIRED"


def test_identity_pending_device_cannot_verify(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    request(approval_db)

    with pytest.raises(accounts.AccountError) as exc:
        identity.require_verification_identity(
            token=identities["member"]["token"],
            circle_id=CIRCLE_ID,
        )

    assert exc.value.code == "TRUSTED_DEVICE_REQUIRED"


def test_identity_revoked_recognition_refused(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    admin = identities["admin"]

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE account_device_credentials
            SET revoked_at = ?
            WHERE device_id = ?
            """,
            (
                accounts._stamp(accounts._now()),
                admin["deviceId"],
            ),
        )

    with pytest.raises(accounts.AccountError) as exc:
        identity.require_verification_identity(
            token=admin["token"],
            circle_id=CIRCLE_ID,
        )

    assert exc.value.code == "DEVICE_UNAVAILABLE"


def test_identity_multiple_active_circles_refused(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    admin = identities["admin"]

    stamp = clock.format_timestamp(
        clock.now()
    )

    with database.transaction() as conn:
        conn.execute(
            """
            INSERT INTO circles (
                id, name, created_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "circle_additional",
                "Synthetic Additional Circle",
                admin["userId"],
                stamp,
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
                "member_additional",
                "circle_additional",
                admin["userId"],
                stamp,
                stamp,
            ),
        )

        membership_service._save_snapshot(
            conn,
            "member_additional",
            stamp,
            "Synthetic duplicate active circle",
        )

    with pytest.raises(
        trust.CircleDeviceTrustError,
        match="Multiple active circles",
    ):
        identity.resolve_account_identity(
            token=admin["token"],
        )


def test_identity_supports_caller_transaction(approval_db):
    from app import account_identity_service as identity

    identities, _ = approval_db

    with database.transaction() as conn:
        result = identity.require_verification_identity(
            token=identities["admin"]["token"],
            circle_id=CIRCLE_ID,
            connection=conn,
        )

        assert result["verificationAccessGranted"] is True
        assert conn.in_transaction


def test_approval_activates_registered_device(approval_db):
    from app import device_registry
    from app import account_identity_service as identity

    identities, _ = approval_db

    pending = request(approval_db)

    member = identities["member"]

    assert device_registry.get_device_by_id(
        member["deviceId"]
    )["status"] == "SUSPENDED"

    result = decide(approval_db, pending)

    assert result["status"] == "TRUSTED"

    assert device_registry.get_device_by_id(
        member["deviceId"]
    )["status"] == "ACTIVE"

    resolved = identity.require_verification_identity(
        token=member["token"],
        circle_id=CIRCLE_ID,
    )

    assert resolved["verificationAccessGranted"] is True


def test_rejection_does_not_activate_device(approval_db):
    from app import device_registry

    pending = request(approval_db)

    result = decide(
        approval_db,
        pending,
        decision="REJECT",
    )

    assert result["status"] == "REJECTED"

    assert device_registry.get_device_by_id(
        pending["deviceId"]
    )["status"] == "SUSPENDED"


def test_activation_preserves_global_history(approval_db):
    from app import device_registry

    pending = request(approval_db)

    before = device_registry.get_device_trust_history(
        pending["deviceId"]
    )

    result = decide(approval_db, pending)

    after = device_registry.get_device_trust_history(
        pending["deviceId"]
    )

    assert after[:-1] == before

    assert after[-1]["previous_status"] == "SUSPENDED"
    assert after[-1]["new_status"] == "ACTIVE"

    assert after[-1]["effective_at"] == result["updatedAt"]


def test_activation_historical_boundary(approval_db):
    identities, _ = approval_db

    pending = request(approval_db)
    result = decide(approval_db, pending)

    member = identities["member"]

    arguments = {
        "circle_id": CIRCLE_ID,
        "member_id": member["memberId"],
        "user_id": member["userId"],
        "device_id": member["deviceId"],
    }

    approval_time = trust._parse_timestamp(
        result["updatedAt"]
    )

    assert not trust.is_circle_device_trusted_at(
        **arguments,
        checked_at=approval_time - timedelta(seconds=1),
    )

    assert trust.is_circle_device_trusted_at(
        **arguments,
        checked_at=approval_time,
    )


def test_activation_failure_rolls_back_approval(approval_db):
    import sqlite3

    from app import device_registry

    pending = request(approval_db)

    with database.transaction() as conn:
        conn.execute(
            """
            CREATE TRIGGER test_activation_failure
            BEFORE UPDATE OF trust_status ON devices
            WHEN NEW.trust_status = 'active'
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Synthetic activation failure'
                );
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        decide(approval_db, pending)

    current = trust.get_circle_device_trust(
        CIRCLE_ID,
        pending["deviceId"],
    )

    assert current == pending

    assert device_registry.get_device_by_id(
        pending["deviceId"]
    )["status"] == "SUSPENDED"

    history = trust.get_circle_device_trust_history(
        CIRCLE_ID,
        pending["deviceId"],
    )

    assert len(history) == 1


def test_activation_rejects_missing_key_material(approval_db):
    from app import device_registry

    pending = request(approval_db)

    with database.transaction() as conn:
        conn.execute(
            """
            DELETE FROM simulated_device_keys
            WHERE device_id = ?
            """,
            (pending["deviceId"],),
        )

    with pytest.raises(
        trust.CircleDeviceTrustError,
        match="key material is unavailable",
    ):
        decide(approval_db, pending)

    assert trust.get_circle_device_trust(
        CIRCLE_ID,
        pending["deviceId"],
    )["status"] == "PENDING_APPROVAL"

    assert device_registry.get_device_by_id(
        pending["deviceId"]
    )["status"] == "SUSPENDED"


def test_activation_does_not_restore_later_suspension(approval_db):
    pending = request(approval_db)

    decide(approval_db, pending)

    suspend_approved_test_device(approval_db)

    identities, current_time = approval_db

    member = identities["member"]

    current_time[0] += timedelta(seconds=10)

    with database.transaction() as conn:
        with pytest.raises(accounts.AccountError) as exc:
            approvals._activate_approved_device(
                conn,
                circle_id=CIRCLE_ID,
                device_id=member["deviceId"],
                member_id=member["memberId"],
                stamp=clock.format_timestamp(clock.now()),
            )

        assert exc.value.code == (
            "DEVICE_REACTIVATION_FORBIDDEN"
        )


def test_actual_approval_enables_signature(approval_db):
    import base64

    from app import device_registry
    from shared.canonical import canonical_serialize

    identities, _ = approval_db

    pending = request(approval_db)

    decide(approval_db, pending)

    member = identities["member"]

    payload, signature = sign_test_payload(member)

    public_key = device_registry.get_device_public_key(
        member["deviceId"]
    )

    public_key.verify(
        base64.b64decode(signature, validate=True),
        canonical_serialize(payload),
    )
