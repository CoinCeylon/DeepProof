import hashlib
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from typing import Any, cast

import pytest

from policy.models.proof import (
    VERIFIED,
    REJECTED,
    UNAVAILABLE,
    MidnightProofSubmission,
    ProofContextBinding,
    ProofVerificationResult,
    issue_result,
    proof_digest,
    validate_verification_result,
)


NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)

HASH = "ab" * 32
COMMITMENT = "cd" * 32
PROOF = '{"proof":"example-proof"}'


def make_submission(**overrides):
    values = {
        "proof": PROOF,
        "circle_id": "circle_1",
        "action": "CORROBORATE",
        "request_id": "request_1",
        "request_hash": HASH,
        "challenge_id": "challenge_1",
        "challenge_commitment": COMMITMENT,
        "policy_version": 1,
        "response": "SUPPORTS_REQUEST",
    }
    values.update(overrides)
    return MidnightProofSubmission(**values)


def make_binding(**overrides):
    values = {
        "circle_id": "circle_1",
        "action": "CORROBORATE",
        "request_id": "request_1",
        "request_hash": HASH,
        "member_id": "member_1",
        "device_id": "device_1",
        "challenge_id": "challenge_1",
        "challenge_commitment": COMMITMENT,
        "policy_version": 1,
        "response": "SUPPORTS_REQUEST",
    }
    values.update(overrides)
    return ProofContextBinding(**values)


def make_verified_result(submission=None, binding=None, **overrides):
    submission = submission or make_submission()
    binding = binding or make_binding()

    values = {
        "status": VERIFIED,
        "reason_code": None,
        "proof_ref": "proof_ref_1",
        "verification_mode": "REAL_MIDNIGHT",
        "verified_at": NOW,
    }
    values.update(overrides)

    return issue_result(
        submission=submission,
        binding=binding,
        **values,
    )


# ---------
# proof_digest
# ---------

def test_proof_digest_matches_sha256_of_exact_utf8_string():
    proof = '{"a": 1}'

    expected = hashlib.sha256(proof.encode("utf-8")).hexdigest()

    assert proof_digest(proof) == expected


def test_proof_digest_preserves_whitespace():
    first = '{"a":1}'
    second = '{ "a": 1 }'

    assert proof_digest(first) != proof_digest(second)


def test_proof_digest_preserves_unicode():
    proof = '{"message":"café"}'

    expected = hashlib.sha256(proof.encode("utf-8")).hexdigest()

    assert proof_digest(proof) == expected


@pytest.mark.parametrize("value", ["", " ", "\n", None, 123, b"proof"])
def test_proof_digest_rejects_empty_or_non_string_input(value):
    with pytest.raises(ValueError):
        proof_digest(value)


# ---------
# MidnightProofSubmission
# ---------

def test_submission_accepts_valid_context():
    submission = make_submission()

    assert submission.proof == PROOF
    assert submission.action == "CORROBORATE"
    assert submission.policy_version == 1


@pytest.mark.parametrize(
    "response",
    [
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ],
)
def test_submission_accepts_both_supported_responses(response):
    submission = make_submission(response=response)

    assert submission.response == response


@pytest.mark.parametrize(
    "field,value",
    [
        ("proof", ""),
        ("proof", " "),
        ("circle_id", ""),
        ("circle_id", None),
        ("action", ""),
        ("action", None),
        ("request_id", ""),
        ("request_id", None),
        ("challenge_id", ""),
        ("challenge_id", None),
        ("request_hash", ""),
        ("challenge_commitment", ""),
    ],
)
def test_submission_rejects_missing_required_values(field, value):
    with pytest.raises(ValueError):
        make_submission(**{field: value})


def test_submission_rejects_non_corroboration_action():
    with pytest.raises(ValueError, match="only supported for CORROBORATE"):
        make_submission(action="DIRECT_SENDER_RESPONSE")


@pytest.mark.parametrize(
    "response",
    [
        None,
        "",
        "INVALID_RESPONSE",
        123,
        True,
        [],
        {},
    ],
)
def test_submission_rejects_invalid_response(response):
    with pytest.raises(ValueError):
        make_submission(response=response)


@pytest.mark.parametrize("field", ["request_id", "request_hash", "challenge_id",
                                   "challenge_commitment", "policy_version"])
def test_submission_requires_all_context_fields(field):
    with pytest.raises(ValueError):
        make_submission(**{field: None})


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_hash", "A" * 64),
        ("request_hash", "a" * 63),
        ("request_hash", "g" * 64),
        ("challenge_commitment", "C" * 64),
        ("challenge_commitment", "c" * 63),
        ("challenge_commitment", "z" * 64),
    ],
)
def test_submission_rejects_invalid_hash_fields(field, value):
    with pytest.raises(ValueError):
        make_submission(**{field: value})


@pytest.mark.parametrize("version", [0, -1, True, 1.0, "1"])
def test_submission_rejects_invalid_policy_version(version):
    with pytest.raises(ValueError):
        make_submission(policy_version=version)


def test_submission_does_not_restrict_proof_encoding():
    unusual_proof = "not-json\n<arbitrary proof bytes>  "

    submission = make_submission(proof=unusual_proof)

    assert submission.proof == unusual_proof


def test_submission_is_immutable():
    submission = make_submission()

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(submission, "proof", "changed")


# ---------
# ProofContextBinding
# ---------

def test_context_binding_accepts_valid_values():
    binding = make_binding()

    assert binding.circle_id == "circle_1"
    assert binding.member_id == "member_1"
    assert binding.device_id == "device_1"
    assert binding.policy_version == 1


@pytest.mark.parametrize(
    "response",
    [
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ],
)
def test_binding_accepts_both_supported_responses(response):
    binding = make_binding(response=response)

    assert binding.response == response


@pytest.mark.parametrize(
    "field,value",
    [
        ("circle_id", ""),
        ("action", ""),
        ("request_id", ""),
        ("request_hash", ""),
        ("member_id", ""),
        ("device_id", ""),
        ("challenge_id", ""),
        ("challenge_commitment", ""),
    ],
)
def test_binding_rejects_empty_required_fields(field, value):
    with pytest.raises(ValueError):
        make_binding(**{field: value})


@pytest.mark.parametrize(
    "field",
    [
        "circle_id",
        "action",
        "request_id",
        "request_hash",
        "member_id",
        "device_id",
        "challenge_id",
        "challenge_commitment",
        "policy_version",
        "response",
    ],
)
def test_binding_rejects_none_required_fields(field):
    with pytest.raises(ValueError):
        make_binding(**{field: None})


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_hash", "g" * 64),
        ("request_hash", "a" * 63),
        ("request_hash", "A" * 64),
        ("challenge_commitment", "z" * 64),
        ("challenge_commitment", "c" * 63),
        ("challenge_commitment", "C" * 64),
    ],
)
def test_binding_rejects_malformed_hash_values(field, value):
    with pytest.raises(ValueError):
        make_binding(**{field: value})


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_hash", "A" * 64),
        ("request_hash", "a" * 63),
        ("challenge_commitment", "C" * 64),
        ("challenge_commitment", "c" * 63),
    ],
)
def test_binding_rejects_invalid_hashes(field, value):
    with pytest.raises(ValueError):
        make_binding(**{field: value})


@pytest.mark.parametrize("action", ["SELECT_EXPECTED_SENDER",
                                    "DIRECT_SENDER_RESPONSE",
                                    "CANCEL_REQUEST",
                                    "UNKNOWN"])
def test_binding_rejects_unsupported_action(action):
    with pytest.raises(ValueError):
        make_binding(action=action)

@pytest.mark.parametrize(
    "response",
    [
        None,
        "",
        "INVALID_RESPONSE",
        123,
        True,
        [],
        {},
    ],
)
def test_binding_rejects_invalid_response(response):
    with pytest.raises(ValueError):
        make_binding(response=response)

@pytest.mark.parametrize("version", [0, -1, True, 1.0, "1"])
def test_binding_rejects_invalid_policy_version(version):
    with pytest.raises(ValueError):
        make_binding(policy_version=version)


def test_binding_is_immutable():
    binding = make_binding()

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(binding, "member_id", "another_member")


# ---------
# ProofVerificationResult issuance
# ---------

def test_result_cannot_be_constructed_directly():
    binding = make_binding()

    with pytest.raises(TypeError, match="only be created by a verifier"):
        ProofVerificationResult(
            status=VERIFIED,
            reason_code=None,
            proof_ref="proof_ref_1",
            verification_mode="REAL_MIDNIGHT",
            context_binding=binding,
            proof_digest=proof_digest(PROOF),
            verified_at=NOW,
        )


def test_issue_result_creates_verified_result():
    submission = make_submission()
    binding = make_binding()

    result = make_verified_result(submission, binding)

    assert result.status == VERIFIED
    assert result.reason_code is None
    assert result.proof_ref == "proof_ref_1"
    assert result.context_binding == binding
    assert result.proof_digest == proof_digest(PROOF)
    assert result.policy_version == 1


def test_issue_result_accepts_raises_concern_when_bound():
    submission = make_submission(response="RAISES_CONCERN")
    binding = make_binding(response="RAISES_CONCERN")

    result = make_verified_result(submission, binding)

    assert result.status == VERIFIED
    assert result.context_binding.response == "RAISES_CONCERN"

def test_verification_result_is_immutable():
    result = make_verified_result()

    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(result, "proof_ref", "changed")

def test_issue_result_preserves_member_and_device_binding():
    submission = make_submission()
    binding = make_binding(
        member_id="member_2",
        device_id="device_2",
    )

    result = make_verified_result(submission, binding)

    assert result.context_binding.member_id == "member_2"
    assert result.context_binding.device_id == "device_2"

def test_issue_result_rejects_wrong_submission_type():
    with pytest.raises(TypeError):
        issue_result(
            status=VERIFIED,
            reason_code=None,
            submission=cast(Any, "not a submission"),
            binding=make_binding(),
            verification_mode="REAL_MIDNIGHT",
            verified_at=NOW,
            proof_ref="proof_ref_1",
        )


def test_issue_result_rejects_wrong_binding_type():
    with pytest.raises(TypeError):
        issue_result(
            status=VERIFIED,
            reason_code=None,
            submission=make_submission(),
            binding=cast(Any, "not a binding"),
            verification_mode="REAL_MIDNIGHT",
            verified_at=NOW,
            proof_ref="proof_ref_1",
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("circle_id", "another_circle"),
        ("request_id", "another_request"),
        ("request_hash", "ef" * 32),
        ("challenge_id", "another_challenge"),
        ("challenge_commitment", "ef" * 32),
        ("policy_version", 2),
        ("response", "RAISES_CONCERN"),
    ],
)
def test_issue_result_rejects_submission_context_mismatch(field, value):
    submission = make_submission(**{field: value})

    with pytest.raises(ValueError, match="does not match binding"):
        make_verified_result(submission=submission)

def test_issue_result_rejects_submission_action_mismatch():
    # Both models only permit CORROBORATE.
    # Therefore, a different action is rejected during submission
    # construction before the binding comparison can take place.
    with pytest.raises(ValueError):
        make_submission(action="DIRECT_SENDER_RESPONSE")




def test_issue_result_accepts_authoritative_device_binding():
    submission = make_submission()
    binding = make_binding(device_id="another_device")

    result = make_verified_result(
        submission=submission,
        binding=binding,
    )

    assert result.context_binding.device_id == "another_device"

@pytest.mark.parametrize(
    "status,reason_code,proof_ref",
    [
        (REJECTED, "INVALID_PROOF", None),
        (UNAVAILABLE, "VERIFIER_UNAVAILABLE", None),
    ],
)
def test_issue_result_supports_non_verified_statuses(
    status, reason_code, proof_ref
):
    result = issue_result(
        status=status,
        reason_code=reason_code,
        submission=make_submission(),
        binding=make_binding(),
        verification_mode="REAL_MIDNIGHT",
        verified_at=NOW,
        proof_ref=proof_ref,
    )

    assert result.status == status
    assert result.reason_code == reason_code


@pytest.mark.parametrize(
    "status,reason_code,proof_ref",
    [
        (VERIFIED, "SHOULD_NOT_EXIST", "proof_ref_1"),
        (VERIFIED, None, None),
        (REJECTED, None, None),
        (UNAVAILABLE, "", None),
        ("UNKNOWN", "ERROR", None),
    ],
)
def test_issue_result_enforces_status_specific_fields(
    status, reason_code, proof_ref
):
    with pytest.raises(ValueError):
        issue_result(
            status=status,
            reason_code=reason_code,
            submission=make_submission(),
            binding=make_binding(),
            verification_mode="REAL_MIDNIGHT",
            verified_at=NOW,
            proof_ref=proof_ref,
        )


def test_issue_result_rejects_empty_verification_mode():
    with pytest.raises(ValueError):
        issue_result(
            status=VERIFIED,
            reason_code=None,
            submission=make_submission(),
            binding=make_binding(),
            verification_mode=" ",
            verified_at=NOW,
            proof_ref="proof_ref_1",
        )


def test_issue_result_rejects_naive_verified_at():
    with pytest.raises(ValueError):
        issue_result(
            status=VERIFIED,
            reason_code=None,
            submission=make_submission(),
            binding=make_binding(),
            verification_mode="REAL_MIDNIGHT",
            verified_at=datetime(2026, 11, 28, 12, 0),
            proof_ref="proof_ref_1",
        )


def test_issue_result_rejects_non_utc_verified_at():
    from datetime import timedelta

    non_utc = datetime(
        2026, 11, 28, 12, 0,
        tzinfo=timezone(timedelta(hours=5, minutes=30)),
    )

    with pytest.raises(ValueError, match="UTC"):
        issue_result(
            status=VERIFIED,
            reason_code=None,
            submission=make_submission(),
            binding=make_binding(),
            verification_mode="REAL_MIDNIGHT",
            verified_at=non_utc,
            proof_ref="proof_ref_1",
        )

#
# validate_verification_result
#

def test_validate_result_accepts_matching_result():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    validate_verification_result(result, submission, binding)


def test_validate_result_rejects_wrong_result_type():
    with pytest.raises(TypeError):
        validate_verification_result(
            cast(Any, object()), make_submission(), make_binding()
        )


def test_validate_result_rejects_wrong_submission_type():
    result = make_verified_result()

    with pytest.raises(TypeError):
        validate_verification_result(
            result, cast(Any, "not a submission"), make_binding()
        )


def test_validate_result_rejects_wrong_binding_type():
    result = make_verified_result()

    with pytest.raises(TypeError):
        validate_verification_result(
            result, make_submission(), cast(Any, "not a binding")
        )


def test_validate_result_rejects_different_context_binding():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    other_binding = make_binding(member_id="another_member")

    with pytest.raises(ValueError, match="unexpected context binding"):
        validate_verification_result(result, submission, other_binding)

def test_validate_result_rejects_tampered_member_binding():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    tampered_result = replace(
        result,
        context_binding=make_binding(member_id="another_member"),
    )

    with pytest.raises(ValueError, match="unexpected context binding"):
        validate_verification_result(
            tampered_result,
            submission,
            binding,
        )


def test_validate_result_rejects_tampered_device_binding():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    tampered_result = replace(
        result,
        context_binding=make_binding(device_id="another_device"),
    )

    with pytest.raises(ValueError, match="unexpected context binding"):
        validate_verification_result(
            tampered_result,
            submission,
            binding,
        )


def test_validate_result_rejects_tampered_proof_digest():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    tampered_result = replace(
        result,
        proof_digest="ff" * 32,
    )

    with pytest.raises(ValueError, match="different proof"):
        validate_verification_result(
            tampered_result,
            submission,
            binding,
        )

def test_validate_result_rejects_changed_binding_response():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    altered_binding = make_binding(response="RAISES_CONCERN")

    with pytest.raises(
        ValueError,
        match="proof submission does not match binding: response",
    ):
        validate_verification_result(
            result,
            submission,
            altered_binding,
        )

@pytest.mark.parametrize(
    "field,value",
    [
        ("circle_id", "another_circle"),
        ("request_id", "another_request"),
        ("request_hash", "ef" * 32),
        ("challenge_id", "another_challenge"),
        ("challenge_commitment", "ef" * 32),
        ("policy_version", 2),
        ("response", "RAISES_CONCERN"),
    ],
)
def test_validate_result_rejects_every_changed_shared_context_field(
    field,
    value,
):
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    altered_binding = make_binding(**{field: value})

    with pytest.raises(ValueError):
        validate_verification_result(
            result,
            submission,
            altered_binding,
        )

def test_validate_result_rejects_different_proof():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    other_submission = make_submission(proof="a different proof")

    with pytest.raises(ValueError, match="different proof"):
        validate_verification_result(result, other_submission, binding)


def test_validate_result_rejects_different_response():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    other_submission = make_submission(response="RAISES_CONCERN")

    with pytest.raises(ValueError):
        validate_verification_result(
            result,
            other_submission,
            binding,
        )


def test_validate_result_rejects_policy_version_mismatch():
    submission = make_submission()
    binding = make_binding()
    result = make_verified_result(submission, binding)

    altered_binding = make_binding(policy_version=2)

    with pytest.raises(ValueError):
        validate_verification_result(result, submission, altered_binding)