from policy.adapters.foundation_adapter import FoundationPolicyAdapter
import os
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import (
    database,
    clock,
    membership_service,
    device_registry,
    credential_registry,
)

from policy.midnight.key_manager import initialize_key
from policy.services.midnight_runtime import (
    initialize_midnight_runtime,
)
from policy.services import eligibility_service as el
from policy.services.proof_generation import ProofGenerationError
from policy.services.policy_config_service import default_policy
from policy.repositories import policy_repository as repo
from policy.models.proof import MidnightProofSubmission

from .fakes import CIRCLE, T0, make_request
from .test_genuine_policy_acceptance import aligned_clock
from .test_proof_persistance import (
    SUB,
    _stage1,
    _stage2,
    _save,
    _count,
)


MEMBER = "member_perera_dilini"


@pytest.fixture
def runtime_env(env, aligned_clock, tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "shared.db",
    )


    # Shared Midnight fixture clock alignment.
    # Seed, foundation and policy services share one test clock.
    from app import seed

    assert database.DATABASE_PATH == tmp_path / "shared.db"

    env.clock.t = T0

    monkeypatch.setattr(clock, "now", env.clock)
    monkeypatch.setattr(clock, "real_now", env.clock)
    monkeypatch.setattr(seed, "now", env.clock)

    assert clock.now() == env.clock()
    assert clock.real_now() == env.clock()
    assert seed.now() == env.clock()

    database.initialize_database()
    device_registry.provision_demo_devices()

    with database.transaction() as conn:
        rows = conn.execute(
            "SELECT id, created_at FROM devices"
        ).fetchall()

        assert rows

        for row in rows:
            registered_at = clock.parse_internal_timestamp(
                row["created_at"]
            )

            assert registered_at <= env.clock(), (
                "Registration timestamp exceeds fixture clock",
                row["id"],
            )


    membership_service.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )


    # Establish actual circle-specific trust in the isolated database.
    # Global device registration alone does not grant circle access.
    from app import circle_trust_service

    assert database.DATABASE_PATH == tmp_path / "shared.db"

    with database.transaction() as conn:
        member = membership_service.get_membership(
            circle_id=CIRCLE,
            user_id="dilini",
            connection=conn,
        )

        assert member is not None
        assert member["memberId"] == MEMBER
        assert member["status"] == "ACTIVE"

        assert device_registry.device_belongs_to_user(
            "device_dilini_01",
            "dilini",
            connection=conn,
        ) is True

        assert device_registry.is_device_trusted_now(
            "device_dilini_01",
            connection=conn,
        ) is True

        stamp = clock.format_internal_timestamp(clock.now())

        existing = conn.execute(
            """
            SELECT member_id, status
            FROM circle_device_trust
            WHERE circle_id = ? AND device_id = ?
            """,
            (CIRCLE, "device_dilini_01"),
        ).fetchone()

        if existing is None:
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
                    CIRCLE,
                    "device_dilini_01",
                    MEMBER,
                    stamp,
                    stamp,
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
                    CIRCLE,
                    "device_dilini_01",
                    stamp,
                    "Isolated Midnight runtime trust fixture",
                ),
            )
        else:
            assert existing[0] == MEMBER
            assert existing[1] == "TRUSTED"

        assert circle_trust_service.is_device_trusted_now(
            circle_id=CIRCLE,
            device_id="device_dilini_01",
            connection=conn,
        ) is True

    key_dir = tmp_path / "protected"
    key_dir.mkdir(mode=0o700)

    key_path = key_dir / "witness.key"
    initialize_key(key_path)

    root = Path(os.environ["DEEPPROOF_MIDNIGHT_ROOT"])

    env.clock.t = T0 + timedelta(minutes=6)

    assert clock.now() == env.clock()
    assert clock.real_now() == env.clock()


    with database.transaction() as conn:
        assert FoundationPolicyAdapter().is_circle_device_trusted_now(
            circle_id=CIRCLE,
            device_id="device_dilini_01",
            connection=conn,
        ) is True

        assert circle_trust_service.is_device_trusted_at(
            circle_id=CIRCLE,
            device_id="device_dilini_01",
            checked_at=env.clock(),
            connection=conn,
        ) is True

        assert not conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()


    def get_request_context(request_id, connection=None):
        assert connection.in_transaction

        request = env.requests.get_request(
            request_id, connection=connection
        )

        challenge = env.requests.get_challenge_for_request(
            request_id, connection=connection
        )

        if request is None or challenge is None:
            return None

        return {
            **request,
            "challengeId": challenge["challengeId"],
            "challengeCommitment": challenge["challengeCommitment"],
            "expiresAt": challenge["expiresAt"],
        }

    config = {
        "worker_path": (
            root / "experiments/generate-corroboration-proof.mjs"
        ),
        "verifier_path": (
            root / "native-verifier/target/release/deepproof_verify"
        ),
        "witness_key_path": key_path,
        "memberships": membership_service,
        "devices": FoundationPolicyAdapter(),
        "requests": env.requests,
        "request_contexts": SimpleNamespace(
            get_request_context=get_request_context
        ),
        "finalisations": env.finalisations,
        "now": env.clock,
        "get_connection": database.get_connection,
        "transaction": database.transaction,
    }

    runtime = initialize_midnight_runtime(**config)

    env.get_connection = database.get_connection
    env.transaction = database.transaction
    env.deps = el.get_dependencies()

    with database.transaction() as conn:
        repo.save_policy_snapshot(
            conn,
            default_policy(CIRCLE, 1),
            T0,
        )

        credential = runtime.provisioning.provision(
            connection=conn,
            member_id=MEMBER,
            expires_at=env.clock() + timedelta(hours=1),
        )

    return runtime, env, credential, config


def generation_args():
    return {
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
        "request_id": "req_1",
        "response": "SUPPORTS_REQUEST",
    }


def test_runtime_uses_shared_database(runtime_env):
    runtime, env, credential, _ = runtime_env

    with database.transaction() as conn:
        status = runtime.credential_status.get_status(
            connection=conn,
            member_id=MEMBER,
            checked_at=env.clock(),
        )

        assert status["status"] == "READY"
        assert status["credentialId"] == credential["credentialId"]

        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        assert {
            "member_credentials",
            "midnight_witnesses",
            "stored_proofs",
            "policy_decisions",
        }.issubset(tables)


def test_runtime_genuine_generation(runtime_env):
    runtime, env, _, _ = runtime_env

    result = runtime.proof_generation.generate(
        **generation_args()
    )

    submission = MidnightProofSubmission(**result)

    assert submission.proof
    assert submission.request_id == "req_1"

    assert _count(env, "stored_proofs") == 0
    assert _count(env, "policy_decisions") == 0


def test_runtime_denies_locked_request(runtime_env):
    runtime, env, _, _ = runtime_env

    env.clock.t = T0 + timedelta(minutes=1)

    with pytest.raises(
        ProofGenerationError,
        match="CORROBORATION_INELIGIBLE",
    ):
        runtime.proof_generation.generate(
            **generation_args()
        )


def test_actual_credential_revocation(
    runtime_env, monkeypatch
):
    runtime, env, credential, _ = runtime_env

    monkeypatch.setattr(clock, "now", env.clock)
    monkeypatch.setattr(clock, "real_now", env.clock)

    env.clock.advance(minutes=1)

    with database.transaction() as conn:
        revoked = credential_registry.revoke_credential(
            credential_id=credential["credentialId"],
            connection=conn,
        )

        assert revoked["status"] == "REVOKED"

        status = runtime.credential_status.get_status(
            connection=conn,
            member_id=MEMBER,
            checked_at=env.clock(),
        )

        assert status["status"] == "REVOKED"
        assert status["ready"] is False

    with pytest.raises(ProofGenerationError):
        runtime.proof_generation.generate(
            **generation_args()
        )

    assert _count(env, "policy_decisions") == 0


def test_runtime_reinitialization(runtime_env):
    _, env, credential, config = runtime_env

    restarted = initialize_midnight_runtime(**config)

    with database.transaction() as conn:
        status = restarted.credential_status.get_status(
            connection=conn,
            member_id=MEMBER,
            checked_at=env.clock(),
        )

        assert status["status"] == "READY"
        assert status["credentialId"] == credential["credentialId"]

    result = restarted.proof_generation.generate(
        **generation_args()
    )

    assert result["proof"]


def test_missing_key_fails_closed(runtime_env):
    _, _, _, config = runtime_env

    missing = config["witness_key_path"].parent / "missing.key"

    with pytest.raises(FileNotFoundError):
        initialize_midnight_runtime(
            **{
                **config,
                "witness_key_path": missing,
            }
        )

    assert not missing.exists()


def shared_stage1(runtime, env):
    from policy.models.policy_models import Action

    generated = runtime.proof_generation.generate(
        **generation_args()
    )

    proof = MidnightProofSubmission(**generated)

    result = el.check_eligibility(
        CIRCLE,
        MEMBER,
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini_01",
        proof=proof,
        response="SUPPORTS_REQUEST",
        submission_id=SUB,
        received_at=env.clock(),
    )

    assert result.eligible, repr(result)
    assert result.verification_mode == "REAL_MIDNIGHT"

    stored = el.save_proof_record(
        submission_id=SUB,
        received_at=result.received_at,
        proof=proof,
        verification=result.verification,
    )

    return proof, result, stored


def shared_stage2(conn, proof, stage1):
    from policy.models.policy_models import Action

    return el.check_eligibility(
        CIRCLE,
        MEMBER,
        Action.CORROBORATE,
        request_id="req_1",
        device_id="device_dilini_01",
        proof=proof,
        response="SUPPORTS_REQUEST",
        submission_id=SUB,
        received_at=stage1.received_at,
        verified_proof=stage1.verification,
        require_preverified_proof=True,
        connection=conn,
    )


def test_shared_database_complete_acceptance(runtime_env):
    runtime, env, credential, _ = runtime_env

    proof, stage1, stored = shared_stage1(runtime, env)

    assert stored.context_binding.credential_id == (
        credential["credentialId"]
    )

    assert _count(env, "stored_proofs") == 1
    assert _count(env, "policy_decisions") == 0

    with database.transaction() as conn:
        stage2 = shared_stage2(conn, proof, stage1)

        assert stage2.eligible, repr(stage2)

        decision = el.record_accepted_policy_decision(
            connection=conn,
            result=stage2,
            received_at=stage1.received_at,
            accepted_at=env.clock(),
        )

        assert decision.proof_ref == stored.proof_ref

    assert _count(env, "stored_proofs") == 1
    assert _count(env, "policy_decisions") == 1

    assert repo.get_proof_by_submission_id(SUB) == stored


def test_shared_database_acceptance_rollback(runtime_env):
    runtime, env, _, _ = runtime_env

    proof, stage1, stored = shared_stage1(runtime, env)

    with pytest.raises(RuntimeError, match="forced rollback"):
        with database.transaction() as conn:
            stage2 = shared_stage2(conn, proof, stage1)

            assert stage2.eligible, repr(stage2)

            el.record_accepted_policy_decision(
                connection=conn,
                result=stage2,
                received_at=stage1.received_at,
                accepted_at=env.clock(),
            )

            raise RuntimeError("forced rollback")

    assert _count(env, "policy_decisions") == 0
    assert repo.get_proof_by_submission_id(SUB) == stored


def test_actual_revocation_between_stages(
    runtime_env, monkeypatch
):
    runtime, env, credential, _ = runtime_env

    proof, stage1, stored = shared_stage1(runtime, env)

    monkeypatch.setattr(clock, "now", env.clock)
    monkeypatch.setattr(clock, "real_now", env.clock)

    # Credential lifecycle transitions must follow verification.
    previous_time = env.clock()
    env.clock.advance(seconds=1)

    assert env.clock() > previous_time
    assert clock.now() == env.clock()


    with database.transaction() as conn:
        revoked = credential_registry.revoke_credential(
            credential_id=credential["credentialId"],
            connection=conn,
        )

        assert revoked["status"] == "REVOKED"

    with database.transaction() as conn:
        stage2 = shared_stage2(conn, proof, stage1)

        assert not stage2.eligible

    assert _count(env, "policy_decisions") == 0
    assert repo.get_proof_by_submission_id(SUB) == stored


def test_actual_replacement_between_stages(
    runtime_env, monkeypatch
):
    runtime, env, credential, _ = runtime_env

    proof, stage1, stored = shared_stage1(runtime, env)

    monkeypatch.setattr(clock, "now", env.clock)
    monkeypatch.setattr(clock, "real_now", env.clock)

    # Credential lifecycle transitions must follow verification.
    previous_time = env.clock()
    env.clock.advance(seconds=1)

    assert env.clock() > previous_time
    assert clock.now() == env.clock()


    with database.transaction() as conn:
        replacement = runtime.provisioning.replace(
            connection=conn,
            member_id=MEMBER,
            expected_credential_id=credential["credentialId"],
            expires_at=env.clock() + timedelta(hours=1),
        )

        assert replacement["credentialId"] != (
            credential["credentialId"]
        )

        assert replacement["credentialVersion"] == (
            credential["credentialVersion"] + 1
        )

    with database.transaction() as conn:
        stage2 = shared_stage2(conn, proof, stage1)

        assert not stage2.eligible

    assert _count(env, "policy_decisions") == 0
    assert repo.get_proof_by_submission_id(SUB) == stored
