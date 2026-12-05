import json
from pathlib import Path

import pytest

from policy.midnight.authoritative_context import build_context
from policy.midnight.context import context_digest


@pytest.fixture
def records():
    path = (
        Path(__file__).resolve().parents[1]
        / "midnight/test_vectors/context-v1.json"
    )

    vector = json.loads(path.read_text())
    context = vector["context"]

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
        "memberId": context["corroboratorId"],
        "userId": "dilini",
        "circleId": context["circleId"],
        "status": "ACTIVE",
    }

    credential = {
        "memberId": member["memberId"],
        "credentialId": context["credentialId"],
        "commitmentVersion": context["commitmentVersion"],
        "credentialVersion": context["credentialVersion"],
        "status": "ACTIVE",
    }

    return vector, {
        "request": request,
        "member": member,
        "credential": credential,
        "device_id": context["deviceId"],
        "response": context["response"],
    }


def test_exact_context_vector(records):
    vector, args = records

    context = build_context(**args)

    assert context == vector["context"]
    assert context_digest(context) == vector["contextDigest"]


@pytest.mark.parametrize(
    "record,key,value",
    [
        ("member", "status", "SUSPENDED"),
        ("member", "circleId", "wrong_circle"),
        ("credential", "memberId", "wrong_member"),
        ("credential", "status", "REVOKED"),
        ("credential", "commitmentVersion", 2),
        ("credential", "credentialVersion", 0),
        ("request", "requestHash", "invalid"),
        ("request", "challengeCommitment", "invalid"),
        ("request", "expiresAt", "invalid"),
        ("request", "policyVersion", 0),
    ],
)
def test_invalid_records_rejected(
    records, record, key, value
):
    _, args = records

    args[record][key] = value

    with pytest.raises(ValueError):
        build_context(**args)


@pytest.mark.parametrize(
    "field",
    ["requesterId", "expectedSenderId"],
)
def test_excluded_participants(records, field):
    _, args = records

    args["request"][field] = args["member"]["userId"]

    with pytest.raises(ValueError):
        build_context(**args)


def test_invalid_response(records):
    _, args = records

    args["response"] = "CONFIRMED"

    with pytest.raises(ValueError):
        build_context(**args)


def test_response_binding(records):
    _, args = records

    original = context_digest(build_context(**args))

    args["response"] = "RAISES_CONCERN"

    assert context_digest(
        build_context(**args)
    ) != original


def test_missing_user_identity_rejected(records):
    _, args = records

    del args["member"]["userId"]

    with pytest.raises(ValueError):
        build_context(**args)


def test_membership_identity_preserved(records):
    _, args = records

    context = build_context(**args)

    assert context["corroboratorId"] == args["member"]["memberId"]
    assert context["corroboratorId"] != args["member"]["userId"]


@pytest.mark.parametrize("user_id", ["", " ", None, 123])
def test_invalid_user_identity(records, user_id):
    _, args = records

    args["member"]["userId"] = user_id

    with pytest.raises(ValueError):
        build_context(**args)
