"""Regression tests for circle-specific trust history."""

from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from app import database
from app import circle_device_trust as trust


BASE_TIME = datetime(
    2026, 12, 1, 10, 0, 0,
    tzinfo=timezone.utc,
)


def stamp(value):
    return value.isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


@pytest.fixture
def trust_db(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "circle-trust-test.db",
    )

    monkeypatch.setattr(
        trust.clock,
        "now",
        lambda: BASE_TIME + timedelta(hours=1),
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
                "usr_test",
                "Example User",
                "member",
                stamp(BASE_TIME),
            ),
        )

        for circle_id in ("circle_one", "circle_two"):
            conn.execute(
                """
                INSERT INTO circles (
                    id, name, created_by_user_id, created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    circle_id,
                    circle_id,
                    "usr_test",
                    stamp(BASE_TIME),
                ),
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
                "dev_test",
                "usr_test",
                "Example Device",
                "mobile",
                "active",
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
                "member_test",
                "circle_one",
                "usr_test",
                "ACTIVE",
                stamp(BASE_TIME),
                stamp(BASE_TIME),
            ),
        )


def insert_history(
    statuses=("PENDING_APPROVAL", "TRUSTED"),
):
    with database.transaction() as conn:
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
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "circle_one",
                "dev_test",
                "member_test",
                statuses[-1],
                stamp(BASE_TIME),
                stamp(
                    BASE_TIME
                    + timedelta(minutes=len(statuses) - 1)
                ),
            ),
        )

        previous = None

        for index, status in enumerate(statuses):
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
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "circle_one",
                    "dev_test",
                    previous,
                    status,
                    stamp(
                        BASE_TIME
                        + timedelta(minutes=index)
                    ),
                    "Synthetic trust test",
                ),
            )

            previous = status


def test_unknown_circle_device_trust(trust_db):
    assert trust.get_circle_device_trust(
        "circle_one", "dev_test"
    ) is None

    assert trust.get_circle_device_trust_history(
        "circle_one", "dev_test"
    ) == []


def test_current_trust_record(trust_db):
    insert_history()

    result = trust.get_circle_device_trust(
        "circle_one", "dev_test"
    )

    assert result["status"] == "TRUSTED"
    assert result["memberId"] == "member_test"


def test_historical_pending_approval(trust_db):
    insert_history()

    result = trust.get_circle_device_trust_at(
        "circle_one",
        "dev_test",
        BASE_TIME,
    )

    assert result["status"] == "PENDING_APPROVAL"


def test_before_registration_has_no_trust(trust_db):
    insert_history()

    assert trust.get_circle_device_trust_at(
        "circle_one",
        "dev_test",
        BASE_TIME - timedelta(seconds=1),
    ) is None


def test_trust_at_exact_approval_time(trust_db):
    insert_history()

    assert trust.is_circle_device_approved_at(
        "circle_one",
        "dev_test",
        BASE_TIME + timedelta(minutes=1),
    )


def test_unapproved_device_is_not_trusted(trust_db):
    insert_history(("PENDING_APPROVAL",))

    assert not trust.is_circle_device_approved_now(
        "circle_one", "dev_test"
    )


def test_approval_is_circle_specific(trust_db):
    insert_history()

    assert trust.is_circle_device_approved_now(
        "circle_one", "dev_test"
    )

    assert not trust.is_circle_device_approved_now(
        "circle_two", "dev_test"
    )


def test_historical_trust_survives_revocation(trust_db):
    insert_history((
        "PENDING_APPROVAL",
        "TRUSTED",
        "REVOKED",
    ))

    assert trust.is_circle_device_approved_at(
        "circle_one",
        "dev_test",
        BASE_TIME + timedelta(minutes=1, seconds=30),
    )

    assert not trust.is_circle_device_approved_at(
        "circle_one",
        "dev_test",
        BASE_TIME + timedelta(minutes=2),
    )

    assert not trust.is_circle_device_approved_now(
        "circle_one", "dev_test"
    )


def test_rejected_device_is_not_approved(trust_db):
    insert_history((
        "PENDING_APPROVAL",
        "REJECTED",
    ))

    assert not trust.is_circle_device_approved_now(
        "circle_one", "dev_test"
    )


def test_rejected_device_can_have_new_request_history(trust_db):
    insert_history((
        "PENDING_APPROVAL",
        "REJECTED",
        "PENDING_APPROVAL",
        "TRUSTED",
    ))

    history = trust.get_circle_device_trust_history(
        "circle_one", "dev_test"
    )

    assert len(history) == 4

    assert history[1]["newStatus"] == "REJECTED"

    assert trust.is_circle_device_approved_now(
        "circle_one", "dev_test"
    )


def test_timezone_naive_timestamp_refused(trust_db):
    with pytest.raises(ValueError):
        trust.get_circle_device_trust_at(
            "circle_one",
            "dev_test",
            BASE_TIME.replace(tzinfo=None),
        )


def test_future_timestamp_refused(trust_db):
    with pytest.raises(ValueError):
        trust.get_circle_device_trust_at(
            "circle_one",
            "dev_test",
            BASE_TIME + timedelta(days=1),
        )


def test_missing_history_refused(trust_db):
    insert_history()

    with database.transaction() as conn:
        _mutate_test_history(conn,
            "DELETE FROM circle_device_trust_history"
        )

    with pytest.raises(trust.CircleDeviceTrustError):
        trust.get_circle_device_trust(
            "circle_one", "dev_test"
        )


def test_inconsistent_current_status_refused(trust_db):
    insert_history()

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_device_trust
            SET status = 'REJECTED'
            """
        )

    with pytest.raises(trust.CircleDeviceTrustError):
        trust.get_circle_device_trust(
            "circle_one", "dev_test"
        )


def test_discontinuous_history_refused(trust_db):
    insert_history()

    with database.transaction() as conn:
        _mutate_test_history(conn,
            """
            UPDATE circle_device_trust_history
            SET previous_status = 'REJECTED'
            WHERE new_status = 'TRUSTED'
            """
        )

    with pytest.raises(trust.CircleDeviceTrustError):
        trust.get_circle_device_trust_history(
            "circle_one", "dev_test"
        )


def test_invalid_transition_refused(trust_db):
    insert_history((
        "PENDING_APPROVAL",
        "REJECTED",
        "TRUSTED",
    ))

    with pytest.raises(trust.CircleDeviceTrustError):
        trust.get_circle_device_trust(
            "circle_one", "dev_test"
        )


def test_invalid_membership_circle_binding_refused(trust_db):
    insert_history()

    with database.transaction() as conn:
        _mutate_test_identity(conn,
            """
            UPDATE circle_members
            SET circle_id = 'circle_two'
            WHERE member_id = 'member_test'
            """
        )

    with pytest.raises(trust.CircleDeviceTrustError):
        trust.is_circle_device_approved_now(
            "circle_one", "dev_test"
        )


def test_caller_owned_transaction_supported(trust_db):
    insert_history()

    with database.transaction() as conn:
        assert trust.is_circle_device_approved_now(
            "circle_one",
            "dev_test",
            connection=conn,
        )

        assert conn.in_transaction


def test_invalid_device_owner_binding_refused(trust_db):
    insert_history()

    with database.transaction() as conn:
        conn.execute(
            """
            INSERT INTO users (
                id, name, role, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "usr_other",
                "Other User",
                "member",
                stamp(BASE_TIME),
            ),
        )

        _mutate_test_identity(conn,
            """
            UPDATE devices
            SET owner_id = 'usr_other'
            WHERE id = 'dev_test'
            """
        )

    with pytest.raises(trust.CircleDeviceTrustError):
        trust.is_circle_device_approved_now(
            "circle_one", "dev_test"
        )


@pytest.fixture
def combined_trust_db(trust_db, monkeypatch):
    insert_history()

    def global_trust(
        device_id,
        checked_at,
        connection=None,
    ):
        return device_id == "dev_test"

    def global_current(
        device_id,
        connection=None,
    ):
        return device_id == "dev_test"

    def historical_membership(
        circle_id,
        user_id,
        checked_at,
        connection=None,
    ):
        return {
            "memberId": "member_test",
            "circleId": circle_id,
            "userId": user_id,
            "status": "ACTIVE",
        }

    monkeypatch.setattr(
        trust.device_registry,
        "is_device_trusted_at",
        global_trust,
    )

    monkeypatch.setattr(
        trust.device_registry,
        "is_device_trusted_now",
        global_current,
    )

    monkeypatch.setattr(
        trust.membership_service,
        "get_membership_at",
        historical_membership,
    )


def combined_at(**overrides):
    arguments = {
        "circle_id": "circle_one",
        "member_id": "member_test",
        "user_id": "usr_test",
        "device_id": "dev_test",
        "checked_at": BASE_TIME + timedelta(minutes=2),
    }

    arguments.update(overrides)

    return trust.is_circle_device_trusted_at(
        **arguments
    )


def combined_now(**overrides):
    arguments = {
        "circle_id": "circle_one",
        "member_id": "member_test",
        "user_id": "usr_test",
        "device_id": "dev_test",
    }

    arguments.update(overrides)

    return trust.is_circle_device_trusted_now(
        **arguments
    )


def test_combined_current_trust(combined_trust_db):
    assert combined_now()


def test_combined_historical_trust(combined_trust_db):
    assert combined_at()


def test_combined_wrong_user_refused(combined_trust_db):
    assert not combined_now(
        user_id="usr_other"
    )


def test_combined_wrong_member_refused(combined_trust_db):
    assert not combined_now(
        member_id="member_other"
    )


def test_combined_wrong_circle_refused(combined_trust_db):
    assert not combined_now(
        circle_id="circle_two"
    )


def test_combined_unknown_device_refused(combined_trust_db):
    assert not combined_now(
        device_id="dev_other"
    )


def test_combined_before_approval_refused(combined_trust_db):
    assert not combined_at(
        checked_at=BASE_TIME
    )


def test_combined_global_untrusted_refused(
    combined_trust_db,
    monkeypatch,
):
    monkeypatch.setattr(
        trust.device_registry,
        "is_device_trusted_at",
        lambda *args, **kwargs: False,
    )

    assert not combined_at()
    assert not combined_now()


def test_combined_current_compromise_refused(
    combined_trust_db,
    monkeypatch,
):
    monkeypatch.setattr(
        trust.device_registry,
        "is_device_trusted_now",
        lambda *args, **kwargs: False,
    )

    assert combined_at()
    assert not combined_now()


def test_combined_inactive_historical_membership(
    combined_trust_db,
    monkeypatch,
):
    monkeypatch.setattr(
        trust.membership_service,
        "get_membership_at",
        lambda *args, **kwargs: {
            "memberId": "member_test",
            "circleId": "circle_one",
            "userId": "usr_test",
            "status": "SUSPENDED",
        },
    )

    assert not combined_at()


def test_combined_missing_historical_membership(
    combined_trust_db,
    monkeypatch,
):
    monkeypatch.setattr(
        trust.membership_service,
        "get_membership_at",
        lambda *args, **kwargs: None,
    )

    assert not combined_at()


def test_combined_current_membership_removed(
    combined_trust_db,
):
    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_members
            SET status = 'REMOVED'
            WHERE member_id = ?
            """,
            ("member_test",),
        )

    assert combined_at()
    assert not combined_now()


def test_combined_dependency_error_not_hidden(
    combined_trust_db,
    monkeypatch,
):
    def unavailable(*args, **kwargs):
        raise RuntimeError(
            "Synthetic registry failure"
        )

    monkeypatch.setattr(
        trust.device_registry,
        "is_device_trusted_at",
        unavailable,
    )

    with pytest.raises(
        RuntimeError,
        match="Synthetic registry failure",
    ):
        combined_at()


def test_combined_caller_transaction(
    combined_trust_db,
):
    with database.transaction() as conn:
        assert combined_at(
            connection=conn
        )

        assert combined_now(
            connection=conn
        )

        assert conn.in_transaction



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
