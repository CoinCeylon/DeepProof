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
        _mutate_test_history(conn,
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
        _mutate_test_history(conn,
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


# --------------------------------------------------
# Shared Person 1 circle-specific trust interfaces
# --------------------------------------------------

from app import circle_trust_service as shared_trust


def test_shared_trust_current(registry_db):
    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is True


def test_shared_trust_historical(registry_db):
    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=3),
    ) is True


def test_shared_trust_before_approval(registry_db):
    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=1),
    ) is False


def test_shared_trust_exact_approval_boundary(registry_db):
    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=2),
    ) is True


def test_shared_trust_wrong_circle(registry_db):
    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id="circle_unknown",
    ) is False


def test_shared_trust_unknown_device(registry_db):
    assert shared_trust.is_device_trusted_now(
        device_id="device_unknown",
        circle_id=CIRCLE_ID,
    ) is False


def test_shared_trust_sender_available_now(registry_db):
    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is True


def test_shared_trust_sender_available_historically(registry_db):
    assert shared_trust.has_trusted_device_at(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=3),
    ) is True


def test_shared_trust_sender_unavailable_before_approval(registry_db):
    assert shared_trust.has_trusted_device_at(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=1),
    ) is False


def test_shared_trust_unknown_member(registry_db):
    assert shared_trust.has_trusted_device(
        member_id="member_unknown",
        circle_id=CIRCLE_ID,
    ) is False


def test_shared_trust_member_wrong_circle(registry_db):
    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id="circle_unknown",
    ) is False


def test_shared_trust_compromise_preserves_history(registry_db):
    compromise_time = registry_db[0]

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=3),
    ) is True

    assert shared_trust.has_trusted_device_at(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=3),
    ) is True

    assert shared_trust.has_trusted_device_at(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        checked_at=compromise_time,
    ) is False


def test_shared_trust_naive_timestamp_refused(registry_db):
    with pytest.raises(ValueError):
        shared_trust.is_device_trusted_at(
            device_id=DEVICE_ID,
            circle_id=CIRCLE_ID,
            checked_at=datetime(2026, 12, 1, 10, 3),
        )


def test_shared_trust_future_timestamp_refused(registry_db):
    with pytest.raises(ValueError):
        shared_trust.has_trusted_device_at(
            member_id=MEMBER_ID,
            circle_id=CIRCLE_ID,
            checked_at=registry_db[0] + timedelta(minutes=1),
        )


def test_shared_trust_invalid_identifiers_refused(registry_db):
    with pytest.raises(ValueError):
        shared_trust.is_device_trusted_now(
            device_id="",
            circle_id=CIRCLE_ID,
        )

    with pytest.raises(ValueError):
        shared_trust.has_trusted_device(
            member_id=MEMBER_ID,
            circle_id=None,
        )


def test_shared_trust_no_global_only_fallback(registry_db):
    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            DELETE FROM circle_device_trust_history
            WHERE circle_id = ? AND device_id = ?
            """,
            (CIRCLE_ID, DEVICE_ID),
        )

        _mutate_test_identity(conn,
            """
            DELETE FROM circle_device_trust
            WHERE circle_id = ? AND device_id = ?
            """,
            (CIRCLE_ID, DEVICE_ID),
        )

    assert device_registry.is_device_trusted_now(
        DEVICE_ID
    ) is True

    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is False


def test_shared_trust_missing_history_propagates(registry_db):
    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            DELETE FROM device_trust_history
            WHERE device_id = ?
            """,
            (DEVICE_ID,),
        )

    with pytest.raises(device_registry.TrustHistoryUnavailable):
        shared_trust.is_device_trusted_now(
            device_id=DEVICE_ID,
            circle_id=CIRCLE_ID,
        )

    with pytest.raises(device_registry.TrustHistoryUnavailable):
        shared_trust.has_trusted_device(
            member_id=MEMBER_ID,
            circle_id=CIRCLE_ID,
        )


def test_shared_trust_caller_transaction(registry_db):
    class RollbackTest(Exception):
        pass

    with pytest.raises(RollbackTest):
        with database.transaction() as conn:
            assert shared_trust.is_device_trusted_now(
                device_id=DEVICE_ID,
                circle_id=CIRCLE_ID,
                connection=conn,
            )

            assert device_registry.mark_device_compromised(
                DEVICE_ID,
                USER_ID,
                connection=conn,
            )

            assert shared_trust.has_trusted_device(
                member_id=MEMBER_ID,
                circle_id=CIRCLE_ID,
                connection=conn,
            ) is False

            assert conn.in_transaction

            raise RollbackTest()

    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is True


def test_shared_trust_inactive_transaction_refused(registry_db):
    conn = database.get_connection()

    try:
        with pytest.raises(ValueError):
            shared_trust.is_device_trusted_now(
                device_id=DEVICE_ID,
                circle_id=CIRCLE_ID,
                connection=conn,
            )
    finally:
        conn.close()


# --------------------------------------------------
# Multiple-device availability and membership history
# --------------------------------------------------

SECOND_DEVICE_ID = "dev_integration_second"


def _add_second_shared_trust_device(*, approved):
    registration_time = stamp(
        BASE_TIME + timedelta(minutes=1)
    )

    approval_time = stamp(
        BASE_TIME + timedelta(minutes=4)
    )

    with database.transaction() as conn:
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
            VALUES (?, ?, ?, ?, 'active', ?)
            """,
            (
                SECOND_DEVICE_ID,
                USER_ID,
                "Second integration device",
                "mobile",
                registration_time,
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
                SECOND_DEVICE_ID,
                registration_time,
                "Second integration device registered",
            ),
        )

        if approved:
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
                    SECOND_DEVICE_ID,
                    MEMBER_ID,
                    approval_time,
                    approval_time,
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
                VALUES (?, ?, NULL, 'TRUSTED', ?, ?)
                """,
                (
                    CIRCLE_ID,
                    SECOND_DEVICE_ID,
                    approval_time,
                    "Second integration device approved",
                ),
            )


def test_shared_trust_multiple_devices(registry_db):
    _add_second_shared_trust_device(
        approved=True
    )

    assert shared_trust.is_device_trusted_now(
        device_id=SECOND_DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is True

    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is True


def test_shared_trust_one_of_two_devices_compromised(
    registry_db,
):
    _add_second_shared_trust_device(
        approved=True
    )

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.is_device_trusted_now(
        device_id=SECOND_DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is True

    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is True


def test_shared_trust_all_devices_compromised(
    registry_db,
):
    _add_second_shared_trust_device(
        approved=True
    )

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    registry_db[0] += timedelta(seconds=1)

    assert device_registry.mark_device_compromised(
        SECOND_DEVICE_ID,
        USER_ID,
    )

    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.has_trusted_device_at(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=4),
    ) is True


def test_shared_trust_unapproved_second_device(
    registry_db,
):
    _add_second_shared_trust_device(
        approved=False
    )

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    assert device_registry.is_device_trusted_now(
        SECOND_DEVICE_ID
    ) is True

    assert shared_trust.is_device_trusted_now(
        device_id=SECOND_DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is False


def test_shared_trust_second_device_approval_boundary(
    registry_db,
):
    _add_second_shared_trust_device(
        approved=True
    )

    assert shared_trust.is_device_trusted_at(
        device_id=SECOND_DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=3),
    ) is False

    assert shared_trust.is_device_trusted_at(
        device_id=SECOND_DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=4),
    ) is True


def test_shared_trust_historical_sender_after_compromise(
    registry_db,
):
    _add_second_shared_trust_device(
        approved=True
    )

    compromise_time = registry_db[0]

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    assert shared_trust.has_trusted_device_at(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        checked_at=compromise_time,
    ) is True


@pytest.mark.parametrize(
    "new_status",
    ["SUSPENDED", "REMOVED"],
)
def test_shared_trust_inactive_membership_preserves_history(
    registry_db,
    new_status,
):
    event_time = stamp(registry_db[0])

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_members
            SET status = ?, updated_at = ?
            WHERE member_id = ?
            """,
            (
                new_status,
                event_time,
                MEMBER_ID,
            ),
        )

        membership_service._save_snapshot(
            conn,
            MEMBER_ID,
            event_time,
            "Synthetic membership lifecycle transition",
        )

    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.has_trusted_device(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=3),
    ) is True

    assert shared_trust.has_trusted_device_at(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=3),
    ) is True

    assert shared_trust.has_trusted_device_at(
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        checked_at=registry_db[0],
    ) is False


def test_shared_trust_multiple_devices_missing_history(
    registry_db,
):
    _add_second_shared_trust_device(
        approved=True
    )

    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            DELETE FROM device_trust_history
            WHERE device_id = ?
            """,
            (SECOND_DEVICE_ID,),
        )

    with pytest.raises(
        device_registry.TrustHistoryUnavailable
    ):
        shared_trust.has_trusted_device(
            member_id=MEMBER_ID,
            circle_id=CIRCLE_ID,
        )


def test_shared_trust_member_without_devices(
    registry_db,
):
    with database.transaction() as conn:
        conn.execute(
            """
            INSERT INTO users (
                id, name, role, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "usr_no_device",
                "Member without devices",
                "member",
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
            VALUES (?, ?, ?, 'ACTIVE', ?, ?)
            """,
            (
                "member_no_device",
                CIRCLE_ID,
                "usr_no_device",
                stamp(BASE_TIME),
                stamp(BASE_TIME),
            ),
        )

        membership_service._save_snapshot(
            conn,
            "member_no_device",
            stamp(BASE_TIME),
            "Member without devices",
        )

    assert shared_trust.has_trusted_device(
        member_id="member_no_device",
        circle_id=CIRCLE_ID,
    ) is False

    assert shared_trust.has_trusted_device_at(
        member_id="member_no_device",
        circle_id=CIRCLE_ID,
        checked_at=BASE_TIME + timedelta(minutes=3),
    ) is False


# --------------------------------------------------
# Mixed legacy and precise historical reader tests
# --------------------------------------------------

def _set_precise_circle_approval():
    approval_time = BASE_TIME.replace(
        microsecond=500000
    )

    precise_stamp = clock.format_internal_timestamp(
        approval_time
    )

    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            UPDATE circle_device_trust_history
            SET effective_at = ?
            WHERE circle_id = ?
              AND device_id = ?
              AND new_status = 'TRUSTED'
            """,
            (
                precise_stamp,
                CIRCLE_ID,
                DEVICE_ID,
            ),
        )

        conn.execute(
            """
            UPDATE circle_device_trust
            SET updated_at = ?
            WHERE circle_id = ?
              AND device_id = ?
            """,
            (
                precise_stamp,
                CIRCLE_ID,
                DEVICE_ID,
            ),
        )

    return approval_time


def test_precise_circle_history_ordering(registry_db):
    approval_time = _set_precise_circle_approval()

    history = trust.get_circle_device_trust_history(
        CIRCLE_ID,
        DEVICE_ID,
    )

    assert len(history) == 2

    assert history[0]["newStatus"] == (
        "PENDING_APPROVAL"
    )

    assert history[1]["newStatus"] == "TRUSTED"

    assert history[1]["effectiveAt"] == (
        clock.format_internal_timestamp(
            approval_time
        )
    )


def test_precise_circle_approval_boundary(registry_db):
    approval_time = _set_precise_circle_approval()

    before = approval_time - timedelta(
        microseconds=1
    )

    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=before,
    ) is False

    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=approval_time,
    ) is True

    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is True


def _set_precise_membership_suspension():
    suspension_time = BASE_TIME.replace(
        microsecond=800000
    )

    precise_stamp = clock.format_internal_timestamp(
        suspension_time
    )

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_members
            SET status = 'SUSPENDED',
                updated_at = ?
            WHERE member_id = ?
            """,
            (
                precise_stamp,
                MEMBER_ID,
            ),
        )

        membership_service._save_snapshot(
            conn,
            MEMBER_ID,
            precise_stamp,
            "Synthetic precise suspension",
        )

    return suspension_time


def test_precise_membership_history_ordering(
    registry_db,
):
    suspension_time = (
        _set_precise_membership_suspension()
    )

    history = (
        membership_service.get_membership_history(
            MEMBER_ID
        )
    )

    assert len(history) == 2

    assert history[0]["membership"]["status"] == (
        "ACTIVE"
    )

    assert history[1]["membership"]["status"] == (
        "SUSPENDED"
    )

    assert history[1]["effectiveAt"] == (
        clock.format_internal_timestamp(
            suspension_time
        )
    )


def test_precise_membership_suspension_boundary(
    registry_db,
):
    _set_precise_circle_approval()

    suspension_time = (
        _set_precise_membership_suspension()
    )

    before = suspension_time - timedelta(
        microseconds=1
    )

    previous = membership_service.get_membership_at(
        CIRCLE_ID,
        USER_ID,
        before,
    )

    current = membership_service.get_membership_at(
        CIRCLE_ID,
        USER_ID,
        suspension_time,
    )

    assert previous["status"] == "ACTIVE"
    assert current["status"] == "SUSPENDED"

    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=before,
    ) is True

    assert shared_trust.is_device_trusted_at(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
        checked_at=suspension_time,
    ) is False

    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is False


def test_precise_membership_future_query_refused(
    registry_db,
):
    future = registry_db[0] + timedelta(
        microseconds=1
    )

    with pytest.raises(ValueError):
        membership_service.get_membership_at(
            CIRCLE_ID,
            USER_ID,
            future,
        )


# --------------------------------------------------
# Authoritative historical trust reference generation
# --------------------------------------------------

from app import historical_trust_service as references


def _capture_test_reference(connection):
    return references.capture_historical_trust_reference(
        user_id=USER_ID,
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        device_id=DEVICE_ID,
        connection=connection,
    )


def test_reference_capture_valid(registry_db):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        global_history = (
            device_registry.get_device_trust_history(
                DEVICE_ID,
                connection=conn,
            )
        )

        circle_history = (
            trust.get_circle_device_trust_history(
                CIRCLE_ID,
                DEVICE_ID,
                connection=conn,
            )
        )

        membership_history = (
            membership_service.get_membership_history(
                MEMBER_ID,
                connection=conn,
            )
        )

        assert reference == {
            "schemaVersion": 1,
            "userId": USER_ID,
            "memberId": MEMBER_ID,
            "circleId": CIRCLE_ID,
            "deviceId": DEVICE_ID,
            "deviceTrustEventId": (
                global_history[-1]["event_id"]
            ),
            "circleTrustEventId": (
                circle_history[-1]["eventId"]
            ),
            "membershipEventId": (
                membership_history[-1]["eventId"]
            ),
            "observedAt": (
                clock.format_internal_timestamp(
                    registry_db[0]
                )
            ),
        }

        assert conn.in_transaction


def test_reference_capture_requires_transaction(
    registry_db,
):
    from contextlib import closing

    with closing(database.get_connection()) as conn:
        with pytest.raises(ValueError):
            _capture_test_reference(conn)


@pytest.mark.parametrize(
    "changed_field, changed_value",
    [
        ("user_id", "usr_unknown"),
        ("member_id", "member_unknown"),
        ("circle_id", "circle_unknown"),
        ("device_id", "dev_unknown"),
    ],
)
def test_reference_capture_wrong_binding(
    registry_db,
    changed_field,
    changed_value,
):
    arguments = {
        "user_id": USER_ID,
        "member_id": MEMBER_ID,
        "circle_id": CIRCLE_ID,
        "device_id": DEVICE_ID,
    }

    arguments[changed_field] = changed_value

    with database.transaction() as conn:
        with pytest.raises(
            references.HistoricalTrustNotGranted
        ):
            references.capture_historical_trust_reference(
                **arguments,
                connection=conn,
            )


def test_reference_capture_after_compromise(
    registry_db,
):
    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    with database.transaction() as conn:
        with pytest.raises(
            references.HistoricalTrustNotGranted
        ):
            _capture_test_reference(conn)


def test_reference_capture_after_suspension(
    registry_db,
):
    _set_precise_membership_suspension()

    with database.transaction() as conn:
        with pytest.raises(
            references.HistoricalTrustNotGranted
        ):
            _capture_test_reference(conn)


def test_reference_capture_missing_circle_history(
    registry_db,
):
    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            DELETE FROM circle_device_trust_history
            WHERE circle_id = ?
              AND device_id = ?
            """,
            (CIRCLE_ID, DEVICE_ID),
        )

        with pytest.raises(
            trust.CircleDeviceTrustError
        ):
            _capture_test_reference(conn)


def test_reference_capture_precise_observation(
    registry_db,
):
    registry_db[0] += timedelta(
        microseconds=123456
    )

    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    assert reference["observedAt"] == (
        clock.format_internal_timestamp(
            registry_db[0]
        )
    )

    assert clock.parse_internal_timestamp(
        reference["observedAt"]
    ) == registry_db[0]


def test_reference_capture_no_commit_or_rollback(
    registry_db,
):
    class RollbackTest(Exception):
        pass

    with pytest.raises(RollbackTest):
        with database.transaction() as conn:
            reference = _capture_test_reference(conn)

            assert reference["schemaVersion"] == 1

            assert device_registry.mark_device_compromised(
                DEVICE_ID,
                USER_ID,
                connection=conn,
            )

            with pytest.raises(
                references.HistoricalTrustNotGranted
            ):
                _capture_test_reference(conn)

            assert conn.in_transaction

            raise RollbackTest()

    with database.transaction() as conn:
        restored = _capture_test_reference(conn)

        assert restored == reference


def test_reference_capture_retains_original_event_ids(
    registry_db,
):
    with database.transaction() as conn:
        original = _capture_test_reference(conn)

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    history = device_registry.get_device_trust_history(
        DEVICE_ID
    )

    assert history[-1]["new_status"] == "COMPROMISED"

    assert history[-2]["event_id"] == (
        original["deviceTrustEventId"]
    )

    assert history[-1]["event_id"] > (
        original["deviceTrustEventId"]
    )


# --------------------------------------------------
# Authoritative historical trust reference validation
# --------------------------------------------------

def _validate_test_reference(reference, connection):
    return references.validate_historical_trust_reference(
        reference=reference,
        user_id=USER_ID,
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        device_id=DEVICE_ID,
        connection=connection,
    )


def test_reference_validation_valid(registry_db):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        assert _validate_test_reference(
            reference,
            conn,
        ) is True

        assert conn.in_transaction


def test_reference_validation_after_compromise(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    registry_db[0] += timedelta(
        microseconds=500000
    )

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    assert shared_trust.is_device_trusted_now(
        device_id=DEVICE_ID,
        circle_id=CIRCLE_ID,
    ) is False

    with database.transaction() as conn:
        assert _validate_test_reference(
            reference,
            conn,
        ) is True


def test_reference_validation_equal_instant_compromise(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    # Deliberately retain the exact observation time.

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    with database.transaction() as conn:
        assert _validate_test_reference(
            reference,
            conn,
        ) is True

        assert shared_trust.is_device_trusted_now(
            device_id=DEVICE_ID,
            circle_id=CIRCLE_ID,
            connection=conn,
        ) is False


@pytest.mark.parametrize(
    "new_status",
    ["SUSPENDED", "REMOVED"],
)
def test_reference_validation_after_membership_change(
    registry_db,
    new_status,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    registry_db[0] += timedelta(
        microseconds=500000
    )

    event_time = clock.format_internal_timestamp(
        registry_db[0]
    )

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_members
            SET status = ?, updated_at = ?
            WHERE member_id = ?
            """,
            (
                new_status,
                event_time,
                MEMBER_ID,
            ),
        )

        membership_service._save_snapshot(
            conn,
            MEMBER_ID,
            event_time,
            "Synthetic historical membership transition",
        )

        assert _validate_test_reference(
            reference,
            conn,
        ) is True

        assert shared_trust.is_device_trusted_now(
            device_id=DEVICE_ID,
            circle_id=CIRCLE_ID,
            connection=conn,
        ) is False


@pytest.mark.parametrize(
    "field, value",
    [
        ("userId", "usr_other"),
        ("memberId", "member_other"),
        ("circleId", "circle_other"),
        ("deviceId", "dev_other"),
        ("schemaVersion", 2),
        ("schemaVersion", True),
        ("deviceTrustEventId", 0),
        ("circleTrustEventId", -1),
        ("membershipEventId", True),
        ("observedAt", "invalid"),
    ],
)
def test_reference_validation_invalid_fields(
    registry_db,
    field,
    value,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        reference[field] = value

        assert _validate_test_reference(
            reference,
            conn,
        ) is False


def test_reference_validation_missing_field(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        del reference["membershipEventId"]

        assert _validate_test_reference(
            reference,
            conn,
        ) is False


def test_reference_validation_extra_field(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        reference["trusted"] = True

        assert _validate_test_reference(
            reference,
            conn,
        ) is False


def test_reference_validation_future_observation(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        reference["observedAt"] = (
            clock.format_internal_timestamp(
                registry_db[0]
                + timedelta(microseconds=1)
            )
        )

        assert _validate_test_reference(
            reference,
            conn,
        ) is False


def test_reference_validation_before_approval(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        reference["observedAt"] = (
            clock.format_internal_timestamp(
                BASE_TIME + timedelta(minutes=1)
            )
        )

        assert _validate_test_reference(
            reference,
            conn,
        ) is False


def test_reference_validation_stale_global_event(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    registry_db[0] += timedelta(seconds=1)

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    registry_db[0] += timedelta(seconds=1)

    # A reference cannot claim that an old trusted
    # event remained authoritative after compromise.

    reference["observedAt"] = (
        clock.format_internal_timestamp(
            registry_db[0]
        )
    )

    with database.transaction() as conn:
        assert _validate_test_reference(
            reference,
            conn,
        ) is False


def test_reference_validation_unknown_event(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        reference["deviceTrustEventId"] = (
            999999999
        )

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            _validate_test_reference(
                reference,
                conn,
            )


def test_reference_validation_missing_global_history(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        _mutate_test_history(conn,
            """
            DELETE FROM device_trust_history
            WHERE device_id = ?
            """,
            (DEVICE_ID,),
        )

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            _validate_test_reference(
                reference,
                conn,
            )


def test_reference_validation_requires_transaction(
    registry_db,
):
    from contextlib import closing

    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    with closing(database.get_connection()) as conn:
        with pytest.raises(ValueError):
            _validate_test_reference(
                reference,
                conn,
            )


# --------------------------------------------------
# Historical reference integrity
# --------------------------------------------------

def test_reference_integrity_global_binding(registry_db):
    with database.transaction() as conn:
        device = device_registry.get_device_by_id(
            DEVICE_ID,
            connection=conn,
        )

        history = device_registry.get_device_trust_history(
            DEVICE_ID,
            connection=conn,
        )

        history[0]["device_id"] = "dev_wrong"

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            references._validate_global_history(
                device,
                history,
            )


def test_reference_integrity_global_discontinuity(
    registry_db,
):
    with database.transaction() as conn:
        device = device_registry.get_device_by_id(
            DEVICE_ID,
            connection=conn,
        )

        history = device_registry.get_device_trust_history(
            DEVICE_ID,
            connection=conn,
        )

        history[0]["previous_status"] = "SUSPENDED"

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            references._validate_global_history(
                device,
                history,
            )


def test_reference_integrity_compromise_timestamp(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        assert device_registry.mark_device_compromised(
            DEVICE_ID,
            USER_ID,
            connection=conn,
        )

        device = device_registry.get_device_by_id(
            DEVICE_ID,
            connection=conn,
        )

        history = device_registry.get_device_trust_history(
            DEVICE_ID,
            connection=conn,
        )

        device["compromisedAt"] = None

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            references._validate_global_history(
                device,
                history,
            )


@pytest.mark.parametrize(
    "field, value",
    [
        ("userId", "usr_wrong"),
        ("circleId", "circle_wrong"),
        ("memberId", "member_wrong"),
        ("status", "UNKNOWN"),
        ("roles", ["UNKNOWN"]),
        ("permissions", ["UNKNOWN"]),
        ("updatedAt", "invalid"),
    ],
)
def test_reference_integrity_membership_snapshot(
    registry_db,
    field,
    value,
):
    with database.transaction() as conn:
        member = membership_service.get_member_by_id(
            MEMBER_ID,
            connection=conn,
        )

        history = (
            membership_service.get_membership_history(
                MEMBER_ID,
                connection=conn,
            )
        )

        history[0]["membership"][field] = value

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            references._validate_membership_history(
                member,
                history,
            )


def test_reference_integrity_capture_refuses_corruption(
    registry_db,
):
    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            UPDATE device_trust_history
            SET previous_status = 'SUSPENDED'
            WHERE device_id = ?
            """,
            (DEVICE_ID,),
        )

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            _capture_test_reference(conn)


def test_reference_integrity_validation_refuses_corruption(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        _mutate_test_history(conn,
            """
            UPDATE device_trust_history
            SET previous_status = 'SUSPENDED'
            WHERE device_id = ?
            """,
            (DEVICE_ID,),
        )

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            _validate_test_reference(
                reference,
                conn,
            )


# --------------------------------------------------
# Legacy historical trust assessment
# --------------------------------------------------

def _assess_test_legacy(signed_at, connection):
    return references.assess_legacy_historical_trust(
        user_id=USER_ID,
        member_id=MEMBER_ID,
        circle_id=CIRCLE_ID,
        device_id=DEVICE_ID,
        signed_at=signed_at,
        connection=connection,
    )


def test_legacy_assessment_unambiguous_trust(
    registry_db,
):
    signed_at = clock.format_timestamp(
        registry_db[0] - timedelta(seconds=10)
    )

    with database.transaction() as conn:
        assert _assess_test_legacy(
            signed_at,
            conn,
        ) == references.LegacyTrustAssessment.TRUSTED


def test_legacy_assessment_later_compromise(
    registry_db,
):
    signed_at = clock.format_timestamp(
        registry_db[0] - timedelta(seconds=10)
    )

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    with database.transaction() as conn:
        assert _assess_test_legacy(
            signed_at,
            conn,
        ) == references.LegacyTrustAssessment.TRUSTED


def test_legacy_assessment_same_second_compromise(
    registry_db,
):
    base = registry_db[0].replace(microsecond=0)

    registry_db[0] = base + timedelta(
        microseconds=500000
    )

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    registry_db[0] = base + timedelta(seconds=2)

    with database.transaction() as conn:
        assert _assess_test_legacy(
            clock.format_timestamp(base),
            conn,
        ) == references.LegacyTrustAssessment.INDETERMINATE


def test_legacy_assessment_compromised_before_signing(
    registry_db,
):
    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    signed_time = registry_db[0] + timedelta(
        seconds=2
    )

    registry_db[0] += timedelta(seconds=5)

    with database.transaction() as conn:
        assert _assess_test_legacy(
            clock.format_timestamp(signed_time),
            conn,
        ) == references.LegacyTrustAssessment.NOT_TRUSTED


def test_legacy_assessment_same_second_approval(
    registry_db,
):
    approval_time = _set_precise_circle_approval()

    with database.transaction() as conn:
        assert _assess_test_legacy(
            clock.format_timestamp(approval_time),
            conn,
        ) == references.LegacyTrustAssessment.INDETERMINATE


def test_legacy_assessment_before_circle_approval(
    registry_db,
):
    signed_at = clock.format_timestamp(
        BASE_TIME + timedelta(minutes=1)
    )

    with database.transaction() as conn:
        assert _assess_test_legacy(
            signed_at,
            conn,
        ) == references.LegacyTrustAssessment.NOT_TRUSTED


def test_legacy_assessment_same_second_membership_change(
    registry_db,
):
    suspension_time = (
        _set_precise_membership_suspension()
    )

    with database.transaction() as conn:
        assert _assess_test_legacy(
            clock.format_timestamp(suspension_time),
            conn,
        ) == references.LegacyTrustAssessment.INDETERMINATE


def test_legacy_assessment_missing_history(
    registry_db,
):
    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            DELETE FROM device_trust_history
            WHERE device_id = ?
            """,
            (DEVICE_ID,),
        )

        assert _assess_test_legacy(
            clock.format_timestamp(
                registry_db[0] - timedelta(seconds=10)
            ),
            conn,
        ) == references.LegacyTrustAssessment.INDETERMINATE


def test_legacy_assessment_corrupted_history(
    registry_db,
):
    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            UPDATE device_trust_history
            SET previous_status = 'SUSPENDED'
            WHERE device_id = ?
            """,
            (DEVICE_ID,),
        )

        assert _assess_test_legacy(
            clock.format_timestamp(
                registry_db[0] - timedelta(seconds=10)
            ),
            conn,
        ) == references.LegacyTrustAssessment.INDETERMINATE


def test_legacy_assessment_incomplete_signed_second(
    registry_db,
):
    registry_db[0] = registry_db[0].replace(
        microsecond=500000
    )

    with database.transaction() as conn:
        assert _assess_test_legacy(
            clock.format_timestamp(registry_db[0]),
            conn,
        ) == references.LegacyTrustAssessment.INDETERMINATE


def test_legacy_assessment_future_time(
    registry_db,
):
    signed_at = clock.format_timestamp(
        registry_db[0] + timedelta(seconds=10)
    )

    with database.transaction() as conn:
        assert _assess_test_legacy(
            signed_at,
            conn,
        ) == references.LegacyTrustAssessment.NOT_TRUSTED


@pytest.mark.parametrize(
    "signed_at",
    [
        None,
        "",
        "invalid",
        "2026-12-01T10:00:00.123456Z",
        "2026-12-01T10:00:00+00:00",
    ],
)
def test_legacy_assessment_invalid_timestamp(
    registry_db,
    signed_at,
):
    with database.transaction() as conn:
        with pytest.raises(ValueError):
            _assess_test_legacy(
                signed_at,
                conn,
            )


def test_legacy_assessment_requires_transaction(
    registry_db,
):
    from contextlib import closing

    with closing(database.get_connection()) as conn:
        with pytest.raises(ValueError):
            _assess_test_legacy(
                clock.format_timestamp(BASE_TIME),
                conn,
            )


def test_legacy_assessment_wrong_identity(
    registry_db,
):
    with database.transaction() as conn:
        result = (
            references.assess_legacy_historical_trust(
                user_id="usr_wrong",
                member_id=MEMBER_ID,
                circle_id=CIRCLE_ID,
                device_id=DEVICE_ID,
                signed_at=clock.format_timestamp(
                    registry_db[0] - timedelta(seconds=10)
                ),
                connection=conn,
            )
        )

        assert result == (
            references.LegacyTrustAssessment.NOT_TRUSTED
        )


def test_legacy_assessment_boundary_next_second(
    registry_db,
):
    compromise_time = registry_db[0].replace(
        microsecond=0
    )

    registry_db[0] = compromise_time

    assert device_registry.mark_device_compromised(
        DEVICE_ID,
        USER_ID,
    )

    signed_time = compromise_time - timedelta(
        seconds=1
    )

    registry_db[0] += timedelta(seconds=2)

    with database.transaction() as conn:
        assert _assess_test_legacy(
            clock.format_timestamp(signed_time),
            conn,
        ) == references.LegacyTrustAssessment.TRUSTED


# --------------------------------------------------
# Final historical reference boundary checks
# --------------------------------------------------

def _revoke_test_circle_trust(current_time):
    event_stamp = clock.format_internal_timestamp(
        current_time
    )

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
                event_stamp,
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
                decided_by_member_id,
                reason
            )
            VALUES (?, ?, 'TRUSTED', 'REVOKED', ?, ?, ?)
            """,
            (
                CIRCLE_ID,
                DEVICE_ID,
                event_stamp,
                MEMBER_ID,
                "Synthetic historical revocation",
            ),
        )


def test_reference_final_circle_revocation(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    registry_db[0] += timedelta(
        microseconds=500000
    )

    _revoke_test_circle_trust(
        registry_db[0]
    )

    with database.transaction() as conn:
        assert _validate_test_reference(
            reference,
            conn,
        ) is True

        assert shared_trust.is_device_trusted_now(
            device_id=DEVICE_ID,
            circle_id=CIRCLE_ID,
            connection=conn,
        ) is False

        with pytest.raises(
            references.HistoricalTrustNotGranted
        ):
            _capture_test_reference(conn)


def test_reference_final_stale_circle_event(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    registry_db[0] += timedelta(seconds=1)

    _revoke_test_circle_trust(
        registry_db[0]
    )

    registry_db[0] += timedelta(seconds=1)

    reference["observedAt"] = (
        clock.format_internal_timestamp(
            registry_db[0]
        )
    )

    with database.transaction() as conn:
        assert _validate_test_reference(
            reference,
            conn,
        ) is False


def test_reference_final_stale_membership_event(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

    registry_db[0] += timedelta(seconds=1)

    stamp = clock.format_internal_timestamp(
        registry_db[0]
    )

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_members
            SET status = 'SUSPENDED',
                updated_at = ?
            WHERE member_id = ?
            """,
            (
                stamp,
                MEMBER_ID,
            ),
        )

        membership_service._save_snapshot(
            conn,
            MEMBER_ID,
            stamp,
            "Synthetic membership suspension",
        )

    registry_db[0] += timedelta(seconds=1)

    reference["observedAt"] = (
        clock.format_internal_timestamp(
            registry_db[0]
        )
    )

    with database.transaction() as conn:
        assert _validate_test_reference(
            reference,
            conn,
        ) is False


def test_reference_final_unknown_circle_event(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        reference["circleTrustEventId"] = 999999999

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            _validate_test_reference(
                reference,
                conn,
            )


def test_reference_final_unknown_membership_event(
    registry_db,
):
    with database.transaction() as conn:
        reference = _capture_test_reference(conn)

        reference["membershipEventId"] = 999999999

        with pytest.raises(
            references.HistoricalTrustUnavailable
        ):
            _validate_test_reference(
                reference,
                conn,
            )


@pytest.mark.parametrize(
    "assessment, expected",
    [
        ("TRUSTED", True),
        ("NOT_TRUSTED", False),
        ("INDETERMINATE", False),
    ],
)
def test_reference_final_explicit_legacy_comparison(
    assessment,
    expected,
):
    result = references.LegacyTrustAssessment(
        assessment
    )

    assert (
        result == references.LegacyTrustAssessment.TRUSTED
    ) is expected



def _mutate_test_history(connection, sql, parameters=()):
    """Construct synthetic legacy/corrupt history in isolated tests.

    Test-only fixture preparation. Restore the relevant trigger
    immediately within the same transaction. Never use this
    helper in application code or against an application database.
    """
    import re

    match = re.match(
        r"^\s*(DELETE\s+FROM|UPDATE)\s+"
        r"(device_trust_history|"
        r"circle_device_trust_history|"
        r"membership_history)\b",
        sql,
        re.IGNORECASE,
    )

    assert match is not None
    assert connection.in_transaction

    operation = (
        "delete"
        if match.group(1).upper().startswith("DELETE")
        else "update"
    )

    table = match.group(2).lower()

    trigger_name = f"{table}_immutable_{operation}"

    row = connection.execute(
        """
        SELECT sql
        FROM sqlite_master
        WHERE type = 'trigger'
          AND name = ?
          AND tbl_name = ?
        """,
        (trigger_name, table),
    ).fetchone()

    assert row is not None, (
        "Expected history protection must be installed."
    )

    trigger_sql = row[0]

    connection.execute(
        f"DROP TRIGGER {trigger_name}"
    )

    try:
        return connection.execute(
            sql,
            parameters,
        )

    finally:
        connection.execute(trigger_sql)



def _mutate_test_identity(connection, sql, parameters=()):
    """Prepare inconsistent identity data in a temporary test DB."""
    import re
    import tempfile
    from pathlib import Path

    assert connection.in_transaction

    database_file = connection.execute(
        "PRAGMA database_list"
    ).fetchone()[2]

    assert database_file

    database_path = Path(database_file).resolve()
    temporary_root = Path(tempfile.gettempdir()).resolve()

    assert database_path.is_relative_to(temporary_root)
    assert any(
        part.startswith("pytest-")
        for part in database_path.parts
    ), "Identity corruption fixtures require a pytest database."

    match = re.match(
        r"^\s*(UPDATE|DELETE\s+FROM)\s+"
        r"(devices|circle_members|circle_device_trust)\b",
        sql,
        re.IGNORECASE,
    )

    assert match is not None

    operation = (
        "delete"
        if match.group(1).upper().startswith("DELETE")
        else "update"
    )

    table = match.group(2).lower()

    trigger_name = (
        f"{table}_identity_immutable_{operation}"
    )

    row = connection.execute(
        """
        SELECT sql
        FROM sqlite_master
        WHERE type = 'trigger'
          AND name = ?
          AND tbl_name = ?
        """,
        (trigger_name, table),
    ).fetchone()

    assert row is not None, (
        "Expected identity protection must be installed."
    )

    trigger_sql = row[0]

    connection.execute(
        f"DROP TRIGGER {trigger_name}"
    )

    try:
        return connection.execute(sql, parameters)

    finally:
        connection.execute(trigger_sql)
