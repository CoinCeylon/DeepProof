from datetime import datetime, timedelta, timezone
from typing import Any, cast
from typing import Any, cast

import pytest

from policy.models.proof import (
    REJECTED, UNAVAILABLE, VERIFIED, MidnightProofSubmission, ProofContextBinding,
    ProofVerificationResult, issue_result, proof_digest, validate_verification_result,
)

HASH, COMMIT = "ab" * 32, "cd" * 32
AT = datetime(2026, 11, 24, 12, 0, 0, tzinfo=timezone.utc)


def pair(proof="p", response="SUPPORTS_REQUEST", **binding_overrides):
    sub = MidnightProofSubmission(
        proof=proof,
        circle_id="c",
        action="CORROBORATE",
        request_id="r",
        request_hash=HASH,
        challenge_id="ch",
        challenge_commitment=COMMIT,
        policy_version=1,
        response=response,
    )

    values = dict(
        circle_id="c",
        action="CORROBORATE",
        request_id="r",
        request_hash=HASH,
        member_id="m",
        device_id="d",
        challenge_id="ch",
        challenge_commitment=COMMIT,
        policy_version=1,
        response=response,
    )
    values.update(binding_overrides)

    return sub, ProofContextBinding(**cast(Any, values))


def test_digest_is_deterministic_and_exact():
    assert proof_digest("a") == proof_digest("a")
    assert proof_digest(" a ") != proof_digest("a")  # never normalised
    assert len(proof_digest("é中")) == 64
    for bad in ("", "  ", None, b"x"):
        with pytest.raises(ValueError):
            proof_digest(cast(Any, bad))


@pytest.mark.parametrize("bad", [
    dict(action="CANCEL_REQUEST"), dict(response="MAYBE"),
    dict(request_hash="A" * 64), dict(challenge_commitment="c" * 63),
    dict(policy_version=0), dict(member_id=""), dict(device_id=" "),
])
def test_binding_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        pair(**bad)


def test_issue_result_checks_submission_matches_binding():
    sub, _ = pair()
    _, other = pair(request_id="different")
    with pytest.raises(ValueError, match="request_id"):
        issue_result(VERIFIED, None, sub, other, "TEST_FAKE", AT, "ref")


@pytest.mark.parametrize("status,reason,ref,at", [
    (VERIFIED, None, None, AT),
    (VERIFIED, "X", "ref", AT),
    (REJECTED, None, None, AT),
    (UNAVAILABLE, None, None, AT),
    ("MAYBE", "X", None, AT),
    (VERIFIED, None, "ref", datetime(2026, 11, 24, 12, 0, 0)),
    (VERIFIED, None, "ref", AT.replace(microsecond=5)),
    (VERIFIED, None, "ref", AT.astimezone(timezone(timedelta(hours=5)))),
])
def test_result_validation(status, reason, ref, at):
    sub, b = pair()
    with pytest.raises(ValueError):
        issue_result(status, reason, sub, b, "TEST_FAKE", at, ref)


def test_valid_results():
    sub, b = pair()
    ok = issue_result(VERIFIED, None, sub, b, "TEST_FAKE", AT, "ref")
    assert ok.proof_digest == proof_digest("p") and ok.policy_version == 1
    assert issue_result(REJECTED, "PROOF_INVALID", sub, b, "TEST_FAKE", AT).proof_ref is None


def test_results_cannot_be_constructed_directly():
    sub, b = pair()
    with pytest.raises(TypeError):
        ProofVerificationResult(VERIFIED, None, "ref", "TEST_FAKE", b,
                                proof_digest("p"), AT)


def test_validate_result_detects_substitution():
    sub, b = pair()
    result = issue_result(VERIFIED, None, sub, b, "TEST_FAKE", AT, "ref")
    validate_verification_result(result, sub, b)  # consistent: no error

    other_sub, _ = pair(proof="other")
    with pytest.raises(ValueError, match="different proof"):
        validate_verification_result(result, other_sub, b)

    _, other_binding = pair(member_id="someone_else")
    with pytest.raises(ValueError, match="binding"):
        validate_verification_result(result, sub, other_binding)

    with pytest.raises(TypeError):
        validate_verification_result(cast(Any, "not a result"), sub, b)