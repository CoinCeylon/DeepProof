from datetime import datetime, timedelta, timezone

import pytest

from app import database, clock, seed
from app import membership_service as membership

from decisions.membership_service import (
    resolve_member_id,
)


@pytest.fixture
def membership_environment(tmp_path, monkeypatch):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "membership_integration.db",
    )

    initial_time = datetime(
        2026, 11, 26, 12, 0,
        tzinfo=timezone.utc,
    )

    monkeypatch.setattr(
        clock,
        "now",
        lambda: initial_time,
    )

    monkeypatch.setattr(
        seed,
        "now",
        clock.now,
    )

    seed.seed_database()

    membership.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )

    return initial_time


def test_authoritative_member_resolution(
    membership_environment,
):

    with database.transaction() as conn:

        member_id = resolve_member_id(
            membership_service=membership,
            circle_id="circle_perera",
            user_id="mum",
            connection=conn,
        )

        assert member_id == "member_perera_mum"
        assert member_id != "mum"
        assert member_id != "device_mum_01"


def test_active_membership(
    membership_environment,
):

    with database.transaction() as conn:

        assert resolve_member_id(
            membership_service=membership,
            circle_id="circle_perera",
            user_id="mum",
            connection=conn,
            require_active=True,
        ) == "member_perera_mum"


def test_unknown_membership(
    membership_environment,
):

    with database.transaction() as conn:

        with pytest.raises(
            ValueError,
            match="MEMBERSHIP_NOT_FOUND",
        ):

            resolve_member_id(
                membership_service=membership,
                circle_id="circle_perera",
                user_id="unknown_user",
                connection=conn,
            )


def test_wrong_circle(
    membership_environment,
):

    with database.transaction() as conn:

        with pytest.raises(
            ValueError,
            match="MEMBERSHIP_NOT_FOUND",
        ):

            resolve_member_id(
                membership_service=membership,
                circle_id="wrong_circle",
                user_id="mum",
                connection=conn,
            )


def test_suspended_member_rejected(
    membership_environment,
    monkeypatch,
):

    monkeypatch.setattr(
        clock,
        "now",
        lambda: membership_environment
        + timedelta(seconds=60),
    )

    membership.update_demo_membership(
        "member_perera_mum",
        status="SUSPENDED",
        roles=["MEMBER"],
        permissions=[],
        reason="Integration test",
    )

    with database.transaction() as conn:

        with pytest.raises(
            ValueError,
            match="MEMBER_NOT_ACTIVE",
        ):

            resolve_member_id(
                membership_service=membership,
                circle_id="circle_perera",
                user_id="mum",
                connection=conn,
                require_active=True,
            )


def test_suspended_member_identity_preserved(
    membership_environment,
    monkeypatch,
):

    monkeypatch.setattr(
        clock,
        "now",
        lambda: membership_environment
        + timedelta(seconds=60),
    )

    membership.update_demo_membership(
        "member_perera_mum",
        status="SUSPENDED",
        roles=["MEMBER"],
        permissions=[],
        reason="Integration test",
    )

    with database.transaction() as conn:

        assert resolve_member_id(
            membership_service=membership,
            circle_id="circle_perera",
            user_id="mum",
            connection=conn,
            require_active=False,
        ) == "member_perera_mum"

        historical = membership.get_membership_at(
            "circle_perera",
            "mum",
            membership_environment,
            connection=conn,
        )

        assert historical["status"] == "ACTIVE"


def test_shared_membership_transaction(
    membership_environment,
    monkeypatch,
):

    monkeypatch.setattr(
        clock,
        "now",
        lambda: membership_environment
        + timedelta(seconds=60),
    )

    with pytest.raises(
        RuntimeError,
        match="rollback test",
    ):

        with database.transaction() as conn:

            membership.update_demo_membership(
                "member_perera_mum",
                status="SUSPENDED",
                roles=["MEMBER"],
                permissions=[],
                reason="Transaction test",
                connection=conn,
            )

            with pytest.raises(
                ValueError,
                match="MEMBER_NOT_ACTIVE",
            ):

                resolve_member_id(
                    membership_service=membership,
                    circle_id="circle_perera",
                    user_id="mum",
                    connection=conn,
                    require_active=True,
                )

            assert conn.in_transaction is True

            raise RuntimeError("rollback test")

    # Confirm the membership change was rolled back.

    with database.transaction() as conn:

        assert resolve_member_id(
            membership_service=membership,
            circle_id="circle_perera",
            user_id="mum",
            connection=conn,
            require_active=True,
        ) == "member_perera_mum"