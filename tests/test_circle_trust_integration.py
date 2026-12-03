"""Database-backed integration of all three trust registries."""

from datetime import datetime, timedelta, timezone

import pytest

from app import database
from app import clock
from app import device_registry
from app import membership_service
from app import circle_device_trust as trust


BASE_TIME = datetime(
    2026, 12, 1, 10, 0, 0,
    tzinfo=timezone.utc,
)

CIRCLE_ID = "circle_integration"
USER_ID = "usr_integration"
DEVICE_ID = "dev_integration"
MEMBER_ID = "member_integration"


def stamp(value):
    return clock.format_timestamp(value)


@pytest.fixture
def registry_db(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "registry-integration.db",
    )

    current_time = [
        BASE_TIME + timedelta(minutes=5)
    ]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current_time[0],
    )

    database.initialize_database()

    with database.transaction() as conn:
        conn.execute(
            """
            INSERT INTO users (
                id, name, role, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                USER_ID,
                "Integration Test User",
                "member",
                stamp(BASE_TIME),
            ),
        )

        conn.execute(
            """
            INSERT INTO circles (
                id, name, created_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                CIRCLE_ID,
                "Integration Test Circle",
                USER_ID,
                stamp(BASE_TIME),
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
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                MEMBER_ID,
                CIRCLE_ID,
                USER_ID,
                "ACTIVE",
                stamp(BASE_TIME),
                stamp(BASE_TIME),
            ),
        )

        conn.execute(
            """
            INSERT INTO member_roles (
                member_id, role
            )
            VALUES (?, 'MEMBER')
            """,
            (MEMBER_ID,),
        )

        membership_service._save_snapshot(
            conn,
            MEMBER_ID,
            stamp(BASE_TIME),
            "Initial integration test membership",
        )

        conn.execute(
            """
            INSERT INTO devices (
                id,
                owner_id,
                device_name,
                device_type,
                trust_status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                DEVICE_ID,
                USER_ID,
                "Integration Test Phone",
                "mobile",
                "active",
                stamp(BASE_TIME),
            ),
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
            VALUES (?, NULL, 'ACTIVE', ?, ?)
            """,
            (
                DEVICE_ID,
                stamp(BASE_TIME),
                "Initial integration test device",
            ),
        )

        approval_time = (
            BASE_TIME + timedelta(minutes=2)
        )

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
            VALUES (?, ?, ?, 'TRUSTED', ?, ?)
            """,
            (
                CIRCLE_ID,
                DEVICE_ID,
                MEMBER_ID,
                stamp(BASE_TIME),
                stamp(approval_time),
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
                reason
            )
            VALUES (?, ?, NULL, 'PENDING_APPROVAL', ?, ?)
            """,
            (
                CIRCLE_ID,
                DEVICE_ID,
                stamp(BASE_TIME),
                "Initial approval request",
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
                reason
            )
            VALUES (?, ?, 'PENDING_APPROVAL', 'TRUSTED', ?, ?)
            """,
            (
                CIRCLE_ID,
                DEVICE_ID,
                stamp(approval_time),
                "Synthetic approved device",
            ),
        )

    return current_time


def trusted_at(checked_at, **overrides):
    arguments = {
        "circle_id": CIRCLE_ID,
        "member_id": MEMBER_ID,
        "user_id": USER_ID,
        "device_id": DEVICE_ID,
        "checked_at": checked_at,
    }

    arguments.update(overrides)

    return trust.is_circle_device_trusted_at(
        **arguments
    )


def trusted_now(**overrides):
    arguments = {
        "circle_id": CIRCLE_ID,
        "member_id": MEMBER_ID,
        "user_id": USER_ID,
        "device_id": DEVICE_ID,
    }

    arguments.update(overrides)

    return trust.is_circle_device_trusted_now(
        **arguments
    )


def test_actual_current_trust(registry_db):
    assert trusted_now()


def test_actual_historical_trust(registry_db):
    assert trusted_at(
        BASE_TIME + timedelta(minutes=3)
    )


def test_actual_before_circle_approval(registry_db):
    assert not trusted_at(
        BASE_TIME + timedelta(minutes=1)
    )


def test_actual_exact_approval_boundary(registry_db):
    assert trusted_at(
        BASE_TIME + timedelta(minutes=2)
    )


def test_actual_wrong_user_refused(registry_db):
    assert not trusted_now(
        user_id="usr_other"
    )


def test_actual_wrong_membership_refused(registry_db):
    assert not trusted_now(
        member_id="member_other"
    )


def test_actual_wrong_circle_refused(registry_db):
    assert not trusted_now(
        circle_id="circle_other"
    )


def test_actual_unknown_device_refused(registry_db):
    assert not trusted_now(
        device_id="dev_other"
    )


def test_actual_compromise_preserves_history(registry_db):
    compromise_time = registry_db[0]

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    assert not trusted_now()

    assert trusted_at(
        BASE_TIME + timedelta(minutes=3)
    )

    assert not trusted_at(
        compromise_time
    )


def test_actual_membership_removal_preserves_history(
    registry_db,
):
    removal_time = registry_db[0]

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_members
            SET status = 'REMOVED',
                updated_at = ?
            WHERE member_id = ?
            """,
            (
                stamp(removal_time),
                MEMBER_ID,
            ),
        )

        membership_service._save_snapshot(
            conn,
            MEMBER_ID,
            stamp(removal_time),
            "Synthetic membership removal",
        )

    assert not trusted_now()

    assert trusted_at(
        BASE_TIME + timedelta(minutes=3)
    )

    assert not trusted_at(
        removal_time
    )


def test_actual_global_suspension_preserves_history(
    registry_db,
):
    suspension_time = registry_db[0]

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE devices
            SET trust_status = 'suspended'
            WHERE id = ?
            """,
            (DEVICE_ID,),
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
                DEVICE_ID,
                stamp(suspension_time),
                "Synthetic suspension",
            ),
        )

    assert not trusted_now()

    assert trusted_at(
        BASE_TIME + timedelta(minutes=3)
    )

    assert not trusted_at(
        suspension_time
    )


def test_actual_circle_revocation_preserves_history(
    registry_db,
):
    revocation_time = registry_db[0]

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_device_trust
            SET status = 'REVOKED',
                updated_at = ?
            WHERE circle_id = ?
              AND device_id = ?
            """,
            (
                stamp(revocation_time),
                CIRCLE_ID,
                DEVICE_ID,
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
                reason
            )
            VALUES (?, ?, 'TRUSTED', 'REVOKED', ?, ?)
            """,
            (
                CIRCLE_ID,
                DEVICE_ID,
                stamp(revocation_time),
                "Synthetic circle revocation",
            ),
        )

    assert not trusted_now()

    assert trusted_at(
        BASE_TIME + timedelta(minutes=3)
    )

    assert not trusted_at(
        revocation_time
    )


def test_actual_missing_membership_history_refused(
    registry_db,
):
    with database.transaction() as conn:
        conn.execute(
            """
            DELETE FROM membership_history
            WHERE member_id = ?
            """,
            (MEMBER_ID,),
        )

    with pytest.raises(
        membership_service.MembershipHistoryUnavailable
    ):
        trusted_now()


def test_actual_missing_global_history_refused(
    registry_db,
):
    with database.transaction() as conn:
        conn.execute(
            """
            DELETE FROM device_trust_history
            WHERE device_id = ?
            """,
            (DEVICE_ID,),
        )

    with pytest.raises(
        device_registry.TrustHistoryUnavailable
    ):
        trusted_now()


def test_actual_membership_history_mismatch_refused(
    registry_db,
):
    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_members
            SET status = 'SUSPENDED'
            WHERE member_id = ?
            """,
            (MEMBER_ID,),
        )

    with pytest.raises(
        membership_service.MembershipHistoryUnavailable
    ):
        trusted_now()


def test_actual_caller_transaction(registry_db):
    with database.transaction() as conn:
        assert trusted_now(
            connection=conn
        )

        assert trusted_at(
            BASE_TIME + timedelta(minutes=3),
            connection=conn,
        )

        assert conn.in_transaction
