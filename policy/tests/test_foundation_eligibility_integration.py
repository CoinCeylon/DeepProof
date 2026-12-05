import sqlite3
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app import clock as foundation_clock
from app import database, membership_service, seed
from app import device_registry

from policy.adapters.foundation_adapter import FoundationPolicyAdapter
from policy.models.proof import MidnightProofSubmission
from policy.repositories.policy_repository import (
    init_policy_tables,
    save_policy_snapshot,
)
from policy.services import eligibility_service as eligibility
from policy.services.eligibility_service import PolicyDependencies
from policy.services.policy_config_service import default_policy
from policy.models.policy_models import Action

from .fakes import (
    CIRCLE,
    COMMIT,
    HASH,
    FakeRequests,
    FakeVerifier,
    make_request,
)

class FakeFinalisations:
    def __init__(self):
        self.records = {}

    def get_finalisation_record(
        self,
        request_id,
        connection=None,
    ):
        return self.records.get(request_id)

@pytest.fixture
def foundation_eligibility_env(tmp_path, monkeypatch):
    """Run eligibility against real Person 1 membership and device services."""

    # Use one temporary database for both Persons 1 and 5.
    test_db = tmp_path / "shared_integration.db"
    monkeypatch.setattr(database, "DATABASE_PATH", test_db)

    # Start Person 1's shared clock.
    foundation_clock.reset_time()
    start_time = foundation_clock.now()

    # Initialise Person 1's real database tables and demo records.
    seed.seed_database()

    membership_service.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )


    # Provision genuine circle-specific trust in the isolated test database.
    from app.circle_trust_service import is_device_trusted_now

    with database.transaction() as connection:
        observed_at = foundation_clock.format_internal_timestamp(
            foundation_clock.now()
        )

        for user_id in ("dilini", "kamal", "mum"):
            device_id = f"device_{user_id}_01"
            member_id = f"member_perera_{user_id}"

            existing = connection.execute(
                """
                SELECT member_id, status
                FROM circle_device_trust
                WHERE circle_id = ? AND device_id = ?
                """,
                (CIRCLE, device_id),
            ).fetchone()

            if existing is None:
                connection.execute(
                    """
                    INSERT INTO circle_device_trust (
                        circle_id, device_id, member_id,
                        status, requested_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        CIRCLE, device_id, member_id,
                        "TRUSTED", observed_at, observed_at,
                    ),
                )

                connection.execute(
                    """
                    INSERT INTO circle_device_trust_history (
                        circle_id, device_id, previous_status,
                        new_status, effective_at, reason
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        CIRCLE, device_id, None,
                        "TRUSTED", observed_at,
                        "Person 5 isolated integration fixture",
                    ),
                )
            else:
                assert existing[0] == member_id
                assert existing[1] == "TRUSTED"

    foundation_clock.advance_time(2)

    with database.transaction() as connection:
        for user_id in ("dilini", "kamal", "mum"):
            assert is_device_trusted_now(
                device_id=f"device_{user_id}_01",
                circle_id=CIRCLE,
                connection=connection,
            ) is True

    # Initialise Person 5's policy tables in the SAME database.
    with database.transaction() as connection:
        init_policy_tables(connection)

        save_policy_snapshot(
            connection,
            default_policy(CIRCLE, 1),
            start_time,
        )

    # Use Person 1's clock for all Person 5 timing checks too.
    requests = FakeRequests(clock=foundation_clock.now)
    finalisations = FakeFinalisations()
    verifier = FakeVerifier(clock=foundation_clock.now)

    requests.contexts["req_1"] = make_request(
        created_at=start_time,
        expires_at=start_time + timedelta(minutes=10),
    )

    proof = MidnightProofSubmission(
        proof="proof-bytes",
        circle_id=CIRCLE,
        action="CORROBORATE",
        request_id="req_1",
        request_hash=HASH,
        challenge_id="ch_1",
        challenge_commitment=COMMIT,
        policy_version=1,
        response="SUPPORTS_REQUEST",
    )

    # Both membership and device dependencies use the real adapter.
    adapter = FoundationPolicyAdapter()

    deps = PolicyDependencies(
        memberships=adapter,
        devices=adapter,
        requests=requests,
        finalisations=finalisations,
        verifier=verifier,
        now=foundation_clock.now,
        get_connection=database.get_connection,
        transaction=database.transaction,
        allowed_verification_modes=frozenset({
            "REAL_MIDNIGHT",
            "TEST_FAKE",
        }),
        verifier_timeout_seconds=1.0,
        max_concurrent_verifications=4,
        max_proof_age_seconds=120,
    )

    eligibility.configure(deps)

    test_env = SimpleNamespace(
        clock=foundation_clock,
        adapter=adapter,
        requests=requests,
        finalisations=finalisations,
        verifier=verifier,
        deps=deps,
        proof=proof,
        get_connection=database.get_connection,
        transaction=database.transaction,
    )

    try:
        yield test_env

    finally:
        executor = getattr(eligibility, "_executor", None)

        if executor is not None:
            executor.shutdown(
                wait=False,
                cancel_futures=True,
            )

        eligibility._executor = None
        eligibility._deps = None
        eligibility._slots = None

        foundation_clock.reset_time()


def test_integration_fixture_uses_real_foundation_services(
    foundation_eligibility_env,
):
    """Confirm that the shared fixture reads real Person 1 records."""

    env = foundation_eligibility_env

    # Real membership records.
    dilini = env.adapter.get_member_by_id(
        "member_perera_dilini"
    )

    assert dilini is not None
    assert dilini.user_id == "dilini"
    assert dilini.status == "ACTIVE"

    # Real device ownership and trust records.
    assert env.adapter.device_belongs_to_user(
        "device_dilini_01",
        "dilini",
    ) is True

    assert env.adapter.is_device_trusted_now(
        "device_dilini_01",
    ) is True

    # Confirm that Person 5's policy tables are in the same database.
    with env.get_connection() as connection:
        tables = {
            row[0]
            for row in connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            )
        }

    assert "circle_members" in tables
    assert "member_roles" in tables
    assert "member_permissions" in tables
    assert "devices" in tables
    assert "policy_snapshots" in tables

def test_active_corroborator_with_trusted_device_is_eligible(
    foundation_eligibility_env,
):
    """An active member with their own trusted device passes eligibility."""

    env = foundation_eligibility_env

    # Corroboration becomes available after the six-minute unlock period.
    foundation_clock.advance_time(360)

    result = eligibility.check_eligibility(
        CIRCLE,
        "member_perera_dilini",
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini_01",
        proof=env.proof,
        received_at=foundation_clock.now(),
        response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-000000000001",
    )

    assert result.eligible is True
    assert result.reason_code == "ELIGIBLE_CORROBORATOR"
    assert env.verifier.calls == 1

def test_suspended_member_is_not_eligible(
    foundation_eligibility_env,
):
    """A suspended member cannot corroborate a request."""

    env = foundation_eligibility_env

    # Advance time so the corroboration unlock period has passed.
    foundation_clock.advance_time(360)

    # Retrieve Dilini's existing membership.
    member = env.adapter.get_member_by_id(
        "member_perera_dilini"
    )

    assert member is not None

    # Suspend Dilini using Person 1's real membership service.
    membership_service.update_demo_membership(
        "member_perera_dilini",
        status="SUSPENDED",
        roles=member.roles,
        permissions=member.permissions,
        reason="Integration test: suspend member",
    )

    # Attempt corroboration after suspension.
    result = eligibility.check_eligibility(
        CIRCLE,
        "member_perera_dilini",
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini_01",
        proof=env.proof,
        received_at=foundation_clock.now(),
        response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-000000000002",
    )

    assert result.eligible is False
    assert result.reason_code == "MEMBER_NOT_ACTIVE"

def test_removed_member_is_not_eligible(
    foundation_eligibility_env,
):
    """A removed member cannot corroborate a request."""

    env = foundation_eligibility_env

    foundation_clock.advance_time(360)

    member = env.adapter.get_member_by_id(
        "member_perera_dilini"
    )

    assert member is not None

    membership_service.update_demo_membership(
        "member_perera_dilini",
        status="REMOVED",
        roles=member.roles,
        permissions=member.permissions,
        reason="Integration test: remove member",
    )

    result = eligibility.check_eligibility(
        CIRCLE,
        "member_perera_dilini",
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini_01",
        proof=env.proof,
        received_at=foundation_clock.now(),
        response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-000000000003",
    )

    assert result.eligible is False
    assert result.reason_code == "MEMBER_NOT_ACTIVE"

def test_compromised_device_is_not_eligible(
    foundation_eligibility_env,
):
    """A member cannot corroborate using a compromised device."""

    env = foundation_eligibility_env

    # Pass the six-minute corroboration unlock period.
    foundation_clock.advance_time(360)

    print("Mum's devices:", device_registry.get_user_devices("mum"))

    # Compromise Dilini's device through Person 1's real service.
    device_registry.mark_device_compromised(
        "device_dilini_01",
        "dilini",
    )

    # Confirm that Person 1 now considers the device untrusted.
    assert env.adapter.is_device_trusted_now(
        "device_dilini_01"
    ) is False

    # Attempt corroboration using the compromised device.
    result = eligibility.check_eligibility(
        CIRCLE,
        "member_perera_dilini",
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini_01",
        proof=env.proof,
        received_at=foundation_clock.now(),
        response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-000000000004",
    )

    assert result.eligible is False
    assert result.reason_code == "DEVICE_NOT_TRUSTED"


def test_member_cannot_use_another_members_device(
    foundation_eligibility_env,
):
    """A member cannot corroborate using another member's trusted device."""

    env = foundation_eligibility_env

    print("Mum's devices:", device_registry.get_user_devices("mum"))

    foundation_clock.advance_time(360)

    # Confirm Kamal's device is trusted but belongs to Kamal.
    assert env.adapter.device_belongs_to_user(
        "device_kamal_01",
        "kamal",
    ) is True

    assert env.adapter.is_device_trusted_now(
        "device_kamal_01",
    ) is True

    # Dilini must not be allowed to use Kamal's device.
    assert env.adapter.device_belongs_to_user(
        "device_kamal_01",
        "dilini",
    ) is False

    result = eligibility.check_eligibility(
        CIRCLE,
        "member_perera_dilini",
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_kamal_01",
        proof=env.proof,
        received_at=foundation_clock.now(),
        response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-000000000005",
    )

    assert result.eligible is False
    assert result.reason_code == "DEVICE_NOT_TRUSTED"


def test_historical_device_trust_respects_compromise_time(
    foundation_eligibility_env,
):
    """Historical trust remains valid only before device compromise."""

    env = foundation_eligibility_env

    # Record a time when Dilini's device is trusted.
    foundation_clock.advance_time(30)
    trusted_at = foundation_clock.now()

    assert env.adapter.is_device_trusted_now(
        "device_dilini_01",
    ) is True

    # Compromise the device at a later time.
    foundation_clock.advance_time(30)
    device_registry.mark_device_compromised(
        "device_dilini_01",
        "dilini",
    )

    # Observe after the compromise event has been persisted.
    compromise_time = foundation_clock.now()

    # The device was trusted at the earlier historical time.
    assert env.adapter.has_trusted_device(
        "dilini",
        trusted_at,
    ) is True

    # The device is no longer trusted at the compromise time.
    assert env.adapter.has_trusted_device(
        "dilini",
        compromise_time,
    ) is False


def test_one_trusted_device_is_sufficient(foundation_eligibility_env):
    """A user's registered trusted device is recognised."""
    env = foundation_eligibility_env

    devices = device_registry.get_user_devices("mum")

    assert len(devices) == 1
    assert env.adapter.has_trusted_device(
        "mum",
        foundation_clock.now(),
    ) is True


def test_no_trusted_devices_returns_false(foundation_eligibility_env):
    """A user with no trusted devices returns False."""
    env = foundation_eligibility_env

    foundation_clock.advance_time(30)

    device_registry.mark_device_compromised(
        "device_mum_01",
        "mum",
    )

    assert env.adapter.has_trusted_device(
        "mum",
        foundation_clock.now(),
    ) is False


def test_user_without_devices_is_not_trusted(
    foundation_eligibility_env,
):
    """A user with no registered devices has no trusted device."""

    env = foundation_eligibility_env

    assert env.adapter.has_trusted_device(
        "unknown_user",
        foundation_clock.now(),
    ) is False


def test_full_two_stage_flow_on_the_shared_database(foundation_eligibility_env):
    env = foundation_eligibility_env
    foundation_clock.advance_time(360)

    sub = "sub_00000000-0000-4000-8000-0000000000d1"

    # Stage 1: Verify the submitted Midnight proof.
    s1 = eligibility.check_eligibility(
        CIRCLE,
        "member_perera_dilini",
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini_01",
        proof=env.proof,
        response="SUPPORTS_REQUEST",
        submission_id=sub,
        received_at=foundation_clock.now(),
    )

    assert s1.eligible

    # Narrow optional fields before passing them to service functions.
    assert s1.received_at is not None
    assert s1.verification is not None

    stage_one_received_at = s1.received_at
    stage_one_verification = s1.verification

    # Persist the verified proof.
    eligibility.save_proof_record(
        submission_id=sub,
        received_at=stage_one_received_at,
        proof=env.proof,
        verification=stage_one_verification,
    )

    # Stage 2: Recheck eligibility and accept the corroboration
    # within the shared database transaction.
    with database.transaction() as conn:
        s2 = eligibility.check_eligibility(
            CIRCLE,
            "member_perera_dilini",
            Action.CORROBORATE,
            request_id="req_1",
            device_id="device_dilini_01",
            proof=env.proof,
            response="SUPPORTS_REQUEST",
            submission_id=sub,
            verified_proof=stage_one_verification,
            require_preverified_proof=True,
            received_at=stage_one_received_at,
            connection=conn,
        )

        assert s2.eligible

        assert s2.received_at is not None

        record = eligibility.record_accepted_policy_decision(
            connection=conn,
            result=s2,
            received_at=stage_one_received_at,
            accepted_at=foundation_clock.now(),
        )

    # Database timestamps are stored at whole-second precision.
    stored_record = eligibility.get_policy_decision(
        record.policy_decision_id
    )

    assert stored_record is not None

    expected_record = replace(
        record,
        evaluated_at=record.evaluated_at.replace(microsecond=0),
        received_at=record.received_at.replace(microsecond=0),
        accepted_at=record.accepted_at.replace(microsecond=0),
    )

    assert stored_record == expected_record

def test_global_trust_does_not_imply_circle_trust(
    foundation_eligibility_env,
):
    env = foundation_eligibility_env

    assert env.adapter.is_device_trusted_now(
        "device_dilini_01"
    ) is True

    assert env.adapter.is_circle_device_trusted_now(
        device_id="device_dilini_01",
        circle_id=CIRCLE,
    ) is True

    assert env.adapter.is_circle_device_trusted_now(
        device_id="device_dilini_01",
        circle_id="unapproved_circle",
    ) is False
