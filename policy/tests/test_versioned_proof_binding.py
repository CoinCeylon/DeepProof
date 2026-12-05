import json
from dataclasses import replace
from pathlib import Path

import pytest

from policy.models.proof import ProofContextBinding
from policy.midnight.context import context_digest


@pytest.fixture
def binding():
    return ProofContextBinding(
        circle_id="circle_perera",
        action="CORROBORATE",
        request_id="req_1",
        request_hash="ab" * 32,
        member_id="11111111-1111-4111-8111-111111111111",
        device_id="device_dilini",
        challenge_id="ch_1",
        challenge_commitment="cd" * 32,
        policy_version=1,
        response="SUPPORTS_REQUEST",
        context_version=1,
        requester_id="member_alex",
        expected_sender_id="member_mum",
        expires_at="2026-12-03T12:00:00Z",
        credential_id="22222222-2222-4222-8222-222222222222",
        credential_commitment=(
            "83dbb73e5165f0644be32f03b5c3e0297"
            "e0bca1dee796e83c0e23b62af7d6953"
        ),
        commitment_version=1,
        credential_version=1,
    )


def test_exact_context_digest(binding):
    assert len(binding.as_context()) == 17

    assert context_digest(binding.as_context()) == (
        "5d9956b1798c2b663cab219720893d210"
        "9fb0929a0b98252096f02bd715294c7"
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("context_version", 2),
        ("context_version", True),
        ("context_version", 0),
        ("credential_id", None),
        ("credential_commitment", "invalid"),
        ("commitment_version", 2),
        ("credential_version", 0),
        ("requester_id", None),
        ("expected_sender_id", None),
        ("expires_at", "invalid"),
    ],
)
def test_invalid_binding_rejected(binding, field, value):
    with pytest.raises(ValueError):
        replace(binding, **{field: value})


@pytest.mark.parametrize(
    "field,value",
    [
        ("device_id", "different_device"),
        ("credential_version", 2),
        ("response", "RAISES_CONCERN"),
        ("request_hash", "ef" * 32),
        ("requester_id", "different_requester"),
    ],
)
def test_context_changes_digest(binding, field, value):
    changed = replace(binding, **{field: value})

    assert context_digest(changed.as_context()) != (
        context_digest(binding.as_context())
    )


def test_decoded_proof_digest(binding):
    import base64
    import hashlib

    from policy.models.proof import bound_proof_digest

    raw = b"synthetic-proof-digest-test"
    encoded = base64.b64encode(raw).decode("ascii")

    assert bound_proof_digest(encoded, binding) == (
        hashlib.sha256(raw).hexdigest()
    )


@pytest.mark.parametrize(
    "proof",
    [
        "invalid!",
        "",
        "YQ",
        "YQ==\n",
        " YQ==",
        "YR==",
    ],
)
def test_noncanonical_proof_rejected(binding, proof):
    from policy.models.proof import bound_proof_digest

    with pytest.raises(ValueError):
        bound_proof_digest(proof, binding)


def test_legacy_digest_compatibility(binding):
    import hashlib

    from policy.models.proof import bound_proof_digest

    legacy = replace(
        binding,
        context_version=0,
        requester_id=None,
        expected_sender_id=None,
        expires_at=None,
        credential_id=None,
        credential_commitment=None,
        commitment_version=None,
        credential_version=None,
    )

    proof = "legacy-test-proof"

    assert bound_proof_digest(proof, legacy) == (
        hashlib.sha256(proof.encode("utf-8")).hexdigest()
    )


def test_versioned_verification_result(binding):
    import base64
    import hashlib
    from datetime import datetime, timezone

    from policy.models.proof import (
        MidnightProofSubmission,
        issue_result,
        validate_verification_result,
        VERIFIED,
    )

    raw = b"synthetic-proof-result-test"

    submission = MidnightProofSubmission(
        proof=base64.b64encode(raw).decode("ascii"),
        circle_id=binding.circle_id,
        action=binding.action,
        request_id=binding.request_id,
        request_hash=binding.request_hash,
        challenge_id=binding.challenge_id,
        challenge_commitment=binding.challenge_commitment,
        policy_version=binding.policy_version,
        response=binding.response,
    )

    result = issue_result(
        VERIFIED,
        None,
        submission,
        binding,
        "REAL_MIDNIGHT",
        datetime.now(timezone.utc).replace(microsecond=0),
        "ab" * 32,
    )

    assert result.proof_digest == hashlib.sha256(raw).hexdigest()

    validate_verification_result(
        result,
        submission,
        binding,
    )

    with pytest.raises(ValueError):
        validate_verification_result(
            replace(result, proof_digest="ff" * 32),
            submission,
            binding,
        )


def test_verifier_uses_canonical_context(binding):
    from policy.services.verifier import (
        context_digest as verifier_digest,
    )

    assert verifier_digest(binding) == (
        context_digest(binding.as_context())
    )


def test_verifier_rejects_unknown_context_version():
    from types import SimpleNamespace

    from policy.services.verifier import (
        context_digest as verifier_digest,
    )

    with pytest.raises(ValueError):
        verifier_digest(
            SimpleNamespace(context_version=99)
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("requester_id", "different_requester"),
        ("expected_sender_id", "different_sender"),
        ("expires_at", "2026-12-03T13:00:00Z"),
        ("credential_id", "different_credential"),
        ("credential_commitment", "ff" * 32),
        ("credential_version", 2),
    ],
)
def test_verification_seal_covers_extended_binding(
    binding, field, value
):
    import base64
    from datetime import datetime, timezone

    from policy.models.proof import (
        MidnightProofSubmission,
        issue_result,
        VERIFIED,
    )

    from policy.services.eligibility_service import (
        _verification_seal,
    )

    submission = MidnightProofSubmission(
        proof=base64.b64encode(
            b"synthetic-seal-test"
        ).decode("ascii"),
        circle_id=binding.circle_id,
        action=binding.action,
        request_id=binding.request_id,
        request_hash=binding.request_hash,
        challenge_id=binding.challenge_id,
        challenge_commitment=binding.challenge_commitment,
        policy_version=binding.policy_version,
        response=binding.response,
    )

    result = issue_result(
        VERIFIED,
        None,
        submission,
        binding,
        "REAL_MIDNIGHT",
        datetime.now(timezone.utc).replace(microsecond=0),
        "ab" * 32,
    )

    changed = replace(
        result,
        context_binding=replace(
            binding,
            **{field: value},
        ),
    )

    assert _verification_seal(result) != (
        _verification_seal(changed)
    )


@pytest.fixture
def native_submission(binding):
    import base64

    from policy.models.proof import MidnightProofSubmission

    return MidnightProofSubmission(
        proof=base64.b64encode(
            b"synthetic-adapter-test"
        ).decode("ascii"),
        circle_id=binding.circle_id,
        action=binding.action,
        request_id=binding.request_id,
        request_hash=binding.request_hash,
        challenge_id=binding.challenge_id,
        challenge_commitment=binding.challenge_commitment,
        policy_version=binding.policy_version,
        response=binding.response,
    )


def test_native_policy_adapter_success(binding, native_submission):
    from datetime import datetime, timezone
    from unittest.mock import Mock

    from policy.midnight.policy_verifier import NativePolicyVerifier
    from policy.models.proof import validate_verification_result

    engine = Mock()
    engine.verify.return_value = "ab" * 32

    verifier = NativePolicyVerifier(
        engine=engine,
        now=lambda: datetime.now(timezone.utc),
    )

    result = verifier.verify(native_submission, binding)

    assert result.status == "VERIFIED"
    assert result.verification_mode == "REAL_MIDNIGHT"
    assert result.proof_ref == "ab" * 32

    engine.verify.assert_called_once_with(
        context=binding.as_context(),
        commitment=binding.credential_commitment,
        proof=native_submission.proof,
    )

    validate_verification_result(
        result, native_submission, binding
    )


@pytest.mark.parametrize(
    "message,expected",
    [
        ("Proof rejected", "REJECTED"),
        ("Verifier unavailable", "UNAVAILABLE"),
    ],
)
def test_native_policy_adapter_failure(
    binding, native_submission, message, expected
):
    from datetime import datetime, timezone
    from unittest.mock import Mock

    from policy.midnight.policy_verifier import NativePolicyVerifier
    from policy.midnight.proof_engine import ProofEngineError

    engine = Mock()
    engine.verify.side_effect = ProofEngineError(message)

    verifier = NativePolicyVerifier(
        engine=engine,
        now=lambda: datetime.now(timezone.utc),
    )

    result = verifier.verify(native_submission, binding)

    assert result.status == expected
    assert result.proof_ref is None


def test_native_policy_adapter_wrong_context(
    binding, native_submission
):
    from datetime import datetime, timezone
    from unittest.mock import Mock

    from policy.midnight.policy_verifier import NativePolicyVerifier

    engine = Mock()

    verifier = NativePolicyVerifier(
        engine=engine,
        now=lambda: datetime.now(timezone.utc),
    )

    changed = replace(
        native_submission,
        request_hash="ff" * 32,
    )

    with pytest.raises(ValueError):
        verifier.verify(changed, binding)

    engine.verify.assert_not_called()


def test_native_policy_adapter_invalid_encoding(
    binding, native_submission
):
    from datetime import datetime, timezone
    from unittest.mock import Mock

    from policy.midnight.policy_verifier import NativePolicyVerifier

    engine = Mock()

    verifier = NativePolicyVerifier(
        engine=engine,
        now=lambda: datetime.now(timezone.utc),
    )

    changed = replace(
        native_submission,
        proof="invalid!",
    )

    with pytest.raises(ValueError):
        verifier.verify(changed, binding)

    engine.verify.assert_not_called()


def test_native_credential_refresh(binding):
    from datetime import datetime, timezone
    from unittest.mock import Mock

    from policy.midnight.policy_verifier import NativePolicyVerifier

    registry = Mock()
    registry.get_member_credential.return_value = {
        "memberId": binding.member_id,
        "credentialId": "replacement_credential",
        "credentialCommitment": "ef" * 32,
        "commitmentVersion": 1,
        "credentialVersion": 2,
        "status": "ACTIVE",
    }
    registry.is_credential_valid_at.return_value = True

    connection = Mock()
    connection.in_transaction = True
    now = datetime.now(timezone.utc)

    verifier = NativePolicyVerifier(
        engine=Mock(),
        now=lambda: now,
        credential_registry=registry,
    )

    refreshed = verifier.bind_credential(
        binding=binding,
        checked_at=now,
        connection=connection,
    )

    assert refreshed.credential_id == "replacement_credential"
    assert refreshed.credential_version == 2
    assert refreshed != binding

    registry.get_member_credential.assert_called_once_with(
        binding.member_id,
        connection=connection,
    )

    registry.is_credential_valid_at.assert_called_once_with(
        "replacement_credential",
        now,
        connection=connection,
    )


def test_native_credential_refresh_requires_transaction(binding):
    from datetime import datetime, timezone
    from unittest.mock import Mock

    from policy.midnight.policy_verifier import NativePolicyVerifier

    verifier = NativePolicyVerifier(
        engine=Mock(),
        now=lambda: datetime.now(timezone.utc),
        credential_registry=Mock(),
    )

    with pytest.raises(ValueError, match="Active transaction"):
        verifier.bind_credential(
            binding=binding,
            checked_at=datetime.now(timezone.utc),
            connection=None,
        )


def test_native_credential_refresh_missing_registry(binding):
    from datetime import datetime, timezone
    from unittest.mock import Mock

    from policy.midnight.policy_verifier import NativePolicyVerifier

    verifier = NativePolicyVerifier(
        engine=Mock(),
        now=lambda: datetime.now(timezone.utc),
    )

    with pytest.raises(ValueError, match="registry unavailable"):
        verifier.bind_credential(
            binding=binding,
            checked_at=datetime.now(timezone.utc),
            connection=Mock(),
        )
