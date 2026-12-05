from dataclasses import replace
from datetime import timedelta

import pytest

from app import database, clock, credential_registry

from policy.midnight.native_verifier import NativeMidnightVerifier
from policy.midnight.proof_engine import ProofEngineError
from policy.services.credential_provisioning import CredentialProvisioning

from policy.tests.test_genuine_witness_proof import (
    environment,
    generated,
)


@pytest.fixture
def verified(environment, generated):
    store, credential, context, engine = environment

    adapter = NativeMidnightVerifier(
        engine=engine,
        credential_registry=credential_registry,
    )

    request = {
        key: context[key]
        for key in (
            "circleId",
            "requestId",
            "requestHash",
            "requesterId",
            "expectedSenderId",
            "challengeId",
            "challengeCommitment",
            "policyVersion",
            "expiresAt",
        )
    }

    member = {
        "memberId": credential["memberId"],
        "userId": "dilini",
        "circleId": context["circleId"],
        "status": "ACTIVE",
    }

    args = {
        "request": request,
        "member": member,
        "device_id": context["deviceId"],
        "response": context["response"],
        "proof": generated["proof"],
    }

    with database.transaction() as conn:
        current = adapter.load_credential(
            member_id=member["memberId"],
            checked_at=clock.now(),
            connection=conn,
        )

    metadata = adapter.verify(
        credential=current,
        **args,
    )

    assert metadata.proof_ref == generated["proofRef"]
    assert metadata.proof_digest == generated["proofDigest"]
    assert metadata.context_digest == generated["contextDigest"]

    return adapter, metadata, args, credential, store


def test_valid_transactional_revalidation(verified):
    adapter, metadata, args, credential, _ = verified

    with database.transaction() as conn:
        current = adapter.revalidate(
            metadata=metadata,
            checked_at=clock.now(),
            connection=conn,
            **args,
        )

        assert current == credential
        assert conn.in_transaction


def test_transaction_required(verified):
    adapter, metadata, args, _, _ = verified

    with pytest.raises(ValueError, match="Active acceptance"):
        adapter.revalidate(
            metadata=metadata,
            checked_at=clock.now(),
            connection=None,
            **args,
        )


def test_expired_credential_rejected(verified):
    adapter, metadata, args, _, _ = verified

    with database.transaction() as conn:
        with pytest.raises(ValueError, match="Credential not valid"):
            adapter.revalidate(
                metadata=metadata,
                checked_at=clock.now() + timedelta(hours=2),
                connection=conn,
                **args,
            )


def test_replaced_credential_rejected(verified, monkeypatch):
    adapter, metadata, args, credential, store = verified

    later = clock.now() + timedelta(seconds=10)
    monkeypatch.setattr(clock, "now", lambda: later)

    service = CredentialProvisioning(store)

    with database.transaction() as conn:
        replacement = service.replace(
            connection=conn,
            member_id=credential["memberId"],
            expected_credential_id=credential["credentialId"],
            expires_at=later + timedelta(hours=1),
        )

        assert replacement["credentialId"] != credential["credentialId"]

    with database.transaction() as conn:
        with pytest.raises(ValueError, match="Credential changed"):
            adapter.revalidate(
                metadata=metadata,
                checked_at=later,
                connection=conn,
                **args,
            )


@pytest.mark.parametrize(
    "field,value",
    [
        ("context_version", 2),
        ("context_digest", "ff" * 32),
        ("proof_digest", "ff" * 32),
        ("proof_ref", "ff" * 32),
        ("verifier_key_sha256", "ff" * 32),
        ("credential_id", "wrong_credential"),
        ("credential_commitment", "ff" * 32),
        ("credential_version", 999),
        ("commitment_version", 2),
    ],
)
def test_modified_metadata_rejected(verified, field, value):
    adapter, metadata, args, _, _ = verified

    changed = replace(metadata, **{field: value})

    with database.transaction() as conn:
        with pytest.raises(ValueError):
            adapter.revalidate(
                metadata=changed,
                checked_at=clock.now(),
                connection=conn,
                **args,
            )


@pytest.mark.parametrize(
    "field,value",
    [
        ("device_id", "different_device"),
        ("response", "RAISES_CONCERN"),
    ],
)
def test_changed_context_rejected(verified, field, value):
    adapter, metadata, args, _, _ = verified

    changed = dict(args)
    changed[field] = value

    with database.transaction() as conn:
        with pytest.raises(ValueError, match="Proof binding changed"):
            adapter.revalidate(
                metadata=metadata,
                checked_at=clock.now(),
                connection=conn,
                **changed,
            )


def test_wrong_request_proof_rejected(verified):
    adapter, _, args, credential, _ = verified

    changed = dict(args)
    changed["request"] = dict(args["request"])
    changed["request"]["requestHash"] = "ef" * 32

    with pytest.raises(ProofEngineError, match="Proof rejected"):
        adapter.verify(
            credential=credential,
            **changed,
        )
