import base64
import copy

from datetime import datetime, timezone

import pytest
import rfc8785

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from policy.models.proof import MidnightProofSubmission

from app.corroboration_http_contract import (
    validate_acceptance_result,
)


def make_case(response):
    request_id = "req_550e8400-e29b-41d4-a716-446655440000"
    challenge_id = "ch_550e8400-e29b-41d4-a716-446655440001"
    submission_id = "sub_550e8400-e29b-41d4-a716-446655440002"

    received = datetime(
        2026, 11, 26, 10, 6,
        tzinfo=timezone.utc,
    )

    proof = MidnightProofSubmission(
        proof="Y29udHJvbGxlZA==",
        circle_id="circle_test",
        action="CORROBORATE",
        request_id=request_id,
        request_hash="a" * 64,
        challenge_id=challenge_id,
        challenge_commitment="b" * 64,
        policy_version=1,
        response=response,
    )

    payload = {
        "version": 1,
        "requestId": request_id,
        "requestHash": proof.request_hash,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "corroboratorId": "member_dilini",
        "deviceId": "device_dilini_01",
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": challenge_id,
        "challengeCommitment": proof.challenge_commitment,
        "policyVersion": 1,
        "signedAt": "2026-11-26T10:06:00Z",
        "expiresAt": "2026-11-26T10:10:00Z",
    }

    key = Ed25519PrivateKey.generate()

    signature = key.sign(rfc8785.dumps(payload))

    key.public_key().verify(
        signature,
        rfc8785.dumps(payload),
    )

    result = {
        "success": True,
        "submissionId": submission_id,
        "requestId": request_id,
        "decision": "CORROBORATED",
        "response": response,
        "evidence": {
            "signedPayload": payload,
            "signature": base64.b64encode(
                signature
            ).decode("ascii"),
            "verified": True,
            "eligible": True,
            "receivedAt": "2026-11-26T10:06:00Z",
            "acceptedAt": "2026-11-26T10:06:00Z",
            "policyDecisionId": "controlled_policy_decision",
        },
    }

    arguments = {
        "submission_id": submission_id,
        "received_at": received,
        "authenticated_device_id": payload["deviceId"],
        "request_id": request_id,
        "response": response,
        "proof": proof,
    }

    return result, arguments


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_3c20_complete_success(response):
    result, arguments = make_case(response)

    original = copy.deepcopy(result)

    assert validate_acceptance_result(
        result, **arguments
    ) is True

    assert result == original


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
@pytest.mark.parametrize(
    "mutation",
    [
        "wrong_decision",
        "wrong_submission",
        "wrong_request",
        "wrong_response",
        "missing_evidence_field",
        "extra_evidence_field",
        "invalid_verified_flag",
        "invalid_signature",
        "wrong_payload_device",
        "wrong_payload_policy",
        "invalid_timestamp_order",
    ],
)
def test_3c20_malformed_success_refused(
    response,
    mutation,
):
    result, arguments = make_case(response)

    evidence = result["evidence"]
    payload = evidence["signedPayload"]

    if mutation == "wrong_decision":
        result["decision"] = "APPROVED"

    elif mutation == "wrong_submission":
        result["submissionId"] = "different_submission"

    elif mutation == "wrong_request":
        result["requestId"] = "different_request"

    elif mutation == "wrong_response":
        result["response"] = (
            "RAISES_CONCERN"
            if response == "SUPPORTS_REQUEST"
            else "SUPPORTS_REQUEST"
        )

    elif mutation == "missing_evidence_field":
        del evidence["policyDecisionId"]

    elif mutation == "extra_evidence_field":
        evidence["unexpected"] = True

    elif mutation == "invalid_verified_flag":
        evidence["verified"] = 1

    elif mutation == "invalid_signature":
        evidence["signature"] = "YQ=="

    elif mutation == "wrong_payload_device":
        payload["deviceId"] = "different_device"

    elif mutation == "wrong_payload_policy":
        payload["policyVersion"] = 2

    elif mutation == "invalid_timestamp_order":
        evidence["acceptedAt"] = payload["expiresAt"]

    else:
        raise AssertionError(mutation)

    assert validate_acceptance_result(
        result, **arguments
    ) is False


def test_authoritative_http_member_binding():
    result, arguments = make_case("SUPPORTS_REQUEST")

    assert validate_acceptance_result(
        result,
        **arguments,
        authenticated_member_id="member_dilini",
        authenticated_user_id="dilini",
    ) is True

    assert validate_acceptance_result(
        result,
        **arguments,
        authenticated_member_id="member_other",
        authenticated_user_id="dilini",
    ) is False


@pytest.mark.parametrize("user_id", ["alex", "mum"])
def test_authoritative_http_actor_binding(user_id):
    result, arguments = make_case("SUPPORTS_REQUEST")

    assert validate_acceptance_result(
        result,
        **arguments,
        authenticated_member_id="member_dilini",
        authenticated_user_id=user_id,
    ) is False


def test_authoritative_http_separate_identity_namespaces():
    result, arguments = make_case("SUPPORTS_REQUEST")

    result["evidence"]["signedPayload"]["corroboratorId"] = "alex"

    assert validate_acceptance_result(
        result,
        **arguments,
        authenticated_member_id="alex",
        authenticated_user_id="dilini",
    ) is True


def test_authoritative_http_original_submission_context():
    from datetime import timedelta

    result, arguments = make_case("RAISES_CONCERN")

    assert validate_acceptance_result(
        result,
        **arguments,
        authenticated_member_id="member_dilini",
        authenticated_user_id="dilini",
    ) is True

    later = dict(arguments)

    later["submission_id"] = (
        "sub_550e8400-e29b-41d4-a716-446655440003"
    )

    later["received_at"] += timedelta(seconds=5)

    assert validate_acceptance_result(
        result,
        **later,
        authenticated_member_id="member_dilini",
        authenticated_user_id="dilini",
    ) is False
