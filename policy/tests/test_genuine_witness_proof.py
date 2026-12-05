import base64
import json
import os
from datetime import timedelta
from pathlib import Path

import pytest

from app import database, clock, credential_registry
from app import membership_service, device_registry

from policy.midnight.witness_store import (
    WitnessStore,
    initialize_witness_tables,
)
from policy.services.credential_provisioning import (
    CredentialProvisioning,
)
from policy.midnight.proof_engine import (
    ProofEngine,
    ProofEngineError,
)

MEMBER = "member_perera_dilini"


@pytest.fixture
def environment(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "integration.db",
    )

    database.initialize_database()

    device_registry.provision_demo_devices()

    membership_service.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )

    store = WitnessStore(os.urandom(32))
    service = CredentialProvisioning(store)

    with database.transaction() as conn:
        initialize_witness_tables(conn)

        credential = service.provision(
            connection=conn,
            member_id=MEMBER,
            expires_at=clock.now() + timedelta(hours=1),
        )

    root = Path(os.environ["DEEPPROOF_MIDNIGHT_ROOT"])

    engine = ProofEngine(
        worker=root / "experiments/generate-corroboration-proof.mjs",
        verifier=root / "native-verifier/target/release/deepproof_verify",
    )

    vector_path = (
        Path(__file__).resolve().parents[1]
        / "midnight/test_vectors/context-v1.json"
    )

    context = json.loads(
        vector_path.read_text()
    )["context"]

    context.update({
        "corroboratorId": credential["memberId"],
        "credentialId": credential["credentialId"],
        "commitmentVersion": credential["commitmentVersion"],
        "credentialVersion": credential["credentialVersion"],
    })

    return store, credential, context, engine


@pytest.fixture
def generated(environment):
    store, credential, context, engine = environment

    with database.transaction() as conn:
        current = credential_registry.get_member_credential(
            MEMBER,
            connection=conn,
        )

        assert current == credential

        assert credential_registry.is_credential_valid_at(
            credential["credentialId"],
            clock.now(),
            connection=conn,
        )

        secret = store.load(conn, credential)

    # Proof generation occurs outside the database transaction.
    result = engine.generate(
        context=context,
        credential=credential,
        secret=secret,
    )

    return result


def test_real_encrypted_witness_proof(environment, generated):
    store, credential, context, engine = environment

    reference = engine.verify(
        context=context,
        commitment=credential["credentialCommitment"],
        proof=generated["proof"],
    )

    assert reference == generated["proofRef"]

    assert len(
        base64.b64decode(generated["proof"], validate=True)
    ) > 0

    assert len(generated["proofDigest"]) == 64


def test_modified_request_rejected(environment, generated):
    _, credential, context, engine = environment

    changed = dict(context)
    changed["requestHash"] = "ef" * 32

    with pytest.raises(ProofEngineError, match="Proof rejected"):
        engine.verify(
            context=changed,
            commitment=credential["credentialCommitment"],
            proof=generated["proof"],
        )


def test_modified_response_rejected(environment, generated):
    _, credential, context, engine = environment

    changed = dict(context)
    changed["response"] = "RAISES_CONCERN"

    with pytest.raises(ProofEngineError, match="Proof rejected"):
        engine.verify(
            context=changed,
            commitment=credential["credentialCommitment"],
            proof=generated["proof"],
        )


def test_modified_device_rejected(environment, generated):
    _, credential, context, engine = environment

    changed = dict(context)
    changed["deviceId"] = "different_device"

    with pytest.raises(ProofEngineError, match="Proof rejected"):
        engine.verify(
            context=changed,
            commitment=credential["credentialCommitment"],
            proof=generated["proof"],
        )


def test_modified_credential_version_rejected(
    environment, generated
):
    _, credential, context, engine = environment

    changed = dict(context)
    changed["credentialVersion"] += 1

    with pytest.raises(ProofEngineError, match="Proof rejected"):
        engine.verify(
            context=changed,
            commitment=credential["credentialCommitment"],
            proof=generated["proof"],
        )


def test_generation_binding_mismatch(environment):
    store, credential, context, engine = environment

    with database.transaction() as conn:
        secret = store.load(conn, credential)

    changed = dict(context)
    changed["credentialVersion"] += 1

    with pytest.raises(
        ProofEngineError,
        match="Credential binding mismatch",
    ):
        engine.generate(
            context=changed,
            credential=credential,
            secret=secret,
        )


def test_incorrect_private_witness_rejected(environment):
    store, credential, context, engine = environment

    with database.transaction() as conn:
        secret = bytearray(store.load(conn, credential))

    secret[0] ^= 1

    with pytest.raises(
        ProofEngineError,
        match="Proof generation failed",
    ):
        engine.generate(
            context=context,
            credential=credential,
            secret=bytes(secret),
        )
