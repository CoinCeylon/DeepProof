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

from person5.midnight.key_manager import initialize_key
from person5.services.midnight_runtime import (
    initialize_midnight_runtime,
)
from person5.services import eligibility_service as el
from person5.services.proof_generation import ProofGenerationError
from person5.services.policy_config_service import default_policy
from person5.repositories import policy_repository as repo
from person5.models.proof import MidnightProofSubmission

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

    database.initialize_database()
    device_registry.provision_demo_devices()

    membership_service.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )

    key_dir = tmp_path / "protected"
    key_dir.mkdir(mode=0o700)

    key_path = key_dir / "witness.key"
    initialize_key(key_path)

    root = Path(os.environ["DEEPPROOF_MIDNIGHT_ROOT"])

    env.clock.t = T0 + timedelta(minutes=6)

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
            root / "experiments/generate-person5-proof.mjs"
        ),
        "verifier_path": (
            root / "native-verifier/target/release/deepproof_verify"
        ),
        "witness_key_path": key_path,
        "memberships": membership_service,
        "devices": device_registry,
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
    from person5.models.policy_models import Action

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
    from person5.models.policy_models import Action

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
