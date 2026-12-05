
"""Functional and security tests for corroboration services."""
import base64

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

import rfc8785

from app.corroboration_service import (
    verify_corroboration_submission,
    sign_validated_corroboration,
)
import app.corroboration_service as service

from app.corroboration_service import (
    require_eligible_corroborator,
)
import sqlite3
from datetime import timezone

import pytest

from app.corroboration_service import (
    CorroborationError,
    CorroborationDependencyError,
    parse_timestamp,
    require_corroboration_available,
)
from app.corroboration_service import (
    build_corroboration_payload,
)

REQUEST_ID = "req_550e8400-e29b-41d4-a716-446655440000"

CREATED_AT = "2026-11-26T10:00:00Z"
UNLOCK_AT = "2026-11-26T10:05:00Z"
EXPIRES_AT = "2026-11-26T10:10:00Z"


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("BEGIN IMMEDIATE")

    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.fixture(autouse=True)
def sender_decision_dependency(monkeypatch):
    """Default isolated tests to no accepted sender decision."""
    monkeypatch.setattr(
        service,
        "has_accepted_sender_decision",
        lambda **kwargs: False,
    )


def make_lifecycle(**overrides):
    status = {
        "requestId": REQUEST_ID,
        "requestStatus": "delivered",
        "challengeState": "issued",
        "serverTime": UNLOCK_AT,
        "expiresAt": EXPIRES_AT,
        "corroborationAvailableAt": UNLOCK_AT,
        "corroborationAvailable": True,
        "earlyCorroborationRequestedAt": None,
        "policyVersion": 1,
    }

    status.update(overrides)

    return status


def check_lifecycle(connection, status):

    def provider(*, request_id, connection):
        assert request_id == REQUEST_ID
        assert connection.in_transaction
        return status

    return require_corroboration_available(
        request_id=REQUEST_ID,
        lifecycle_provider=provider,
        connection=connection,
    )


# --------------------------------------------------
# Timestamp validation
# --------------------------------------------------


def test_parse_valid_utc_timestamp():
    result = parse_timestamp(CREATED_AT)

    assert result.year == 2026
    assert result.month == 11
    assert result.day == 26
    assert result.hour == 10
    assert result.tzinfo == timezone.utc


@pytest.mark.parametrize(
    "invalid_timestamp",
    [
        None,
        123,
        "",
        "2026-11-26",
        "2026-11-26T10:00:00",
        "2026-11-26T10:00:00+00:00",
        "2026-11-26T10:00:00.123Z",
        "2026-02-30T10:00:00Z",
        "2026-11-26T25:00:00Z",
        "2026-1-26T10:00:00Z",
    ],
)
def test_reject_invalid_timestamp(invalid_timestamp):
    with pytest.raises(ValueError):
        parse_timestamp(invalid_timestamp)


# --------------------------------------------------
# Lifecycle availability
# --------------------------------------------------


def test_available_at_exact_unlock_time(connection):
    status = make_lifecycle()

    assert check_lifecycle(connection, status) == status


def test_available_after_unlock(connection):
    status = make_lifecycle(
        serverTime="2026-11-26T10:06:00Z",
    )

    assert check_lifecycle(connection, status) == status


def test_locked_before_unlock(connection):
    status = make_lifecycle(
        serverTime="2026-11-26T10:04:59Z",
        corroborationAvailable=False,
    )

    with pytest.raises(CorroborationError) as error:
        check_lifecycle(connection, status)

    assert error.value.code == "CORROBORATION_LOCKED"


def test_early_unlock_available(connection):
    status = make_lifecycle(
        serverTime="2026-11-26T10:02:00Z",
        corroborationAvailableAt="2026-11-26T10:02:00Z",
        earlyCorroborationRequestedAt="2026-11-26T10:02:00Z",
    )

    assert check_lifecycle(connection, status) == status


def test_available_one_second_before_expiry(connection):
    status = make_lifecycle(
        serverTime="2026-11-26T10:09:59Z",
    )

    assert check_lifecycle(connection, status) == status


@pytest.mark.parametrize(
    "server_time",
    [
        "2026-11-26T10:10:00Z",
        "2026-11-26T10:10:01Z",
    ],
)
def test_reject_expired_request(connection, server_time):
    status = make_lifecycle(serverTime=server_time)

    with pytest.raises(CorroborationError) as error:
        check_lifecycle(connection, status)

    assert error.value.code == "REQUEST_EXPIRED"


@pytest.mark.parametrize(
    "request_status",
    [
        "created",
        "finalised",
        "expired",
    ],
)
def test_reject_non_active_request(
    connection,
    request_status,
):
    status = make_lifecycle(
        requestStatus=request_status,
    )

    with pytest.raises(CorroborationError) as error:
        check_lifecycle(connection, status)

    assert error.value.code == "INVALID_REQUEST_STATUS"


@pytest.mark.parametrize(
    "challenge_state",
    [
        "consumed",
        "expired",
    ],
)
def test_reject_non_active_challenge(
    connection,
    challenge_state,
):
    status = make_lifecycle(
        challengeState=challenge_state,
    )

    with pytest.raises(CorroborationError) as error:
        check_lifecycle(connection, status)

    assert error.value.code == "INVALID_REQUEST_STATUS"


def test_authoritative_availability_refusal(connection):
    status = make_lifecycle(
        corroborationAvailable=False,
    )

    with pytest.raises(CorroborationError) as error:
        check_lifecycle(connection, status)

    assert error.value.code == "ACCESS_DENIED"


# --------------------------------------------------
# Dependency failure handling
# --------------------------------------------------


def test_reject_incomplete_lifecycle(connection):
    status = make_lifecycle()
    del status["expiresAt"]

    with pytest.raises(CorroborationDependencyError):
        check_lifecycle(connection, status)


def test_reject_wrong_request_identity(connection):
    status = make_lifecycle(
        requestId="req_wrong",
    )

    with pytest.raises(CorroborationDependencyError):
        check_lifecycle(connection, status)


@pytest.mark.parametrize(
    "invalid_availability",
    [1, "true", None],
)
def test_reject_invalid_availability_type(
    connection,
    invalid_availability,
):
    status = make_lifecycle(
        corroborationAvailable=invalid_availability,
    )

    with pytest.raises(CorroborationDependencyError):
        check_lifecycle(connection, status)


def test_reject_invalid_lifecycle_timestamp(connection):
    status = make_lifecycle(
        serverTime="invalid-timestamp",
    )

    with pytest.raises(CorroborationDependencyError):
        check_lifecycle(connection, status)


@pytest.mark.parametrize(
    "unlock_at",
    [
        "2026-11-26T10:10:00Z",
        "2026-11-26T10:11:00Z",
    ],
)
def test_reject_unlock_at_or_after_expiry(
    connection,
    unlock_at,
):
    status = make_lifecycle(
        corroborationAvailableAt=unlock_at,
    )

    with pytest.raises(CorroborationDependencyError):
        check_lifecycle(connection, status)


def test_requires_active_transaction(connection):
    connection.rollback()

    with pytest.raises(RuntimeError):
        check_lifecycle(connection, make_lifecycle())



# --------------------------------------------------
# Corroborator eligibility validation
# --------------------------------------------------


@pytest.fixture
def request_context():
    return {
        "requestId": REQUEST_ID,
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
    }


@pytest.fixture
def eligible_member():
    return {
        "memberId": "member_perera_dilini",
        "circleId": "circle_perera",
        "userId": "dilini",
        "status": "ACTIVE",
        "roles": ["MEMBER"],
        "permissions": ["CORROBORATE_REQUEST"],
    }


@pytest.fixture
def eligibility_dependencies(
    monkeypatch,
    eligible_member,
):
    monkeypatch.setattr(
        service,
        "get_circle_member",
        lambda **kwargs: eligible_member,
    )

    monkeypatch.setattr(
        service,
        "device_belongs_to_user",
        lambda **kwargs: True,
    )

    monkeypatch.setattr(
        service,
        "is_device_trusted_now",
        lambda **kwargs: True,
    )

    monkeypatch.setattr(
        service,
        "has_accepted_corroboration",
        lambda **kwargs: False,
    )


def check_eligibility(
    connection,
    request_context,
    user_id="dilini",
    device_id="device_dilini_01",
):
    return require_eligible_corroborator(
        request_context=request_context,
        authenticated_user_id=user_id,
        authenticated_device_id=device_id,
        connection=connection,
    )


def test_accept_eligible_corroborator(
    connection,
    request_context,
    eligible_member,
    eligibility_dependencies,
):
    result = check_eligibility(
        connection,
        request_context,
    )

    assert result == eligible_member
    assert result["memberId"] == "member_perera_dilini"


@pytest.mark.parametrize(
    "user_id",
    ["alex", "mum"],
)
def test_reject_excluded_participants(
    connection,
    request_context,
    eligibility_dependencies,
    user_id,
):
    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
            user_id=user_id,
        )

    assert error.value.code == "ACCESS_DENIED"


@pytest.mark.parametrize(
    "user_id,device_id",
    [
        ("", "device_dilini_01"),
        (None, "device_dilini_01"),
        ("dilini", ""),
        ("dilini", None),
    ],
)
def test_reject_missing_authentication(
    connection,
    request_context,
    eligibility_dependencies,
    user_id,
    device_id,
):
    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
            user_id=user_id,
            device_id=device_id,
        )

    assert error.value.code == "UNAUTHENTICATED"


def test_reject_non_circle_member(
    connection,
    request_context,
    eligibility_dependencies,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "get_circle_member",
        lambda **kwargs: None,
    )

    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
        )

    assert error.value.code == "NOT_A_MEMBER"


@pytest.mark.parametrize(
    "membership_status",
    [
        "INVITED",
        "INVITATION_ACCEPTED",
        "PENDING_APPROVAL",
        "SUSPENDED",
        "REMOVED",
        "INVITATION_EXPIRED",
    ],
)
def test_reject_inactive_membership(
    connection,
    request_context,
    eligible_member,
    eligibility_dependencies,
    membership_status,
):
    eligible_member["status"] = membership_status

    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
        )

    assert error.value.code == "MEMBER_NOT_ACTIVE"


def test_reject_missing_corroborator_role(
    connection,
    request_context,
    eligible_member,
    eligibility_dependencies,
):
    eligible_member["roles"] = []

    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
        )

    assert error.value.code == "ACCESS_DENIED"


def test_reject_missing_corroboration_permission(
    connection,
    request_context,
    eligible_member,
    eligibility_dependencies,
):
    eligible_member["permissions"] = []

    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
        )

    assert (
        error.value.code
        == "ACCESS_DENIED"
    )


def test_reject_incorrect_device_ownership(
    connection,
    request_context,
    eligibility_dependencies,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "device_belongs_to_user",
        lambda **kwargs: False,
    )

    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
        )

    assert error.value.code == "ACCESS_DENIED"


def test_reject_untrusted_device(
    connection,
    request_context,
    eligibility_dependencies,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "is_device_trusted_now",
        lambda **kwargs: False,
    )

    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
        )

    assert error.value.code == "DEVICE_NOT_TRUSTED"


def test_reject_duplicate_corroborator(
    connection,
    request_context,
    eligibility_dependencies,
    monkeypatch,
):
    def already_accepted(**kwargs):
        assert kwargs["request_id"] == REQUEST_ID

        assert (
            kwargs["corroborator_member_id"]
            == "member_perera_dilini"
        )

        assert kwargs["connection"] is connection

        return True

    monkeypatch.setattr(
        service,
        "has_accepted_corroboration",
        already_accepted,
    )

    with pytest.raises(CorroborationError) as error:
        check_eligibility(
            connection,
            request_context,
        )

    assert error.value.code == "DUPLICATE_MEMBER"


@pytest.mark.parametrize(
    "field,value",
    [
        ("circleId", "circle_other"),
        ("userId", "kamal"),
    ],
)
def test_reject_inconsistent_membership_identity(
    connection,
    request_context,
    eligible_member,
    eligibility_dependencies,
    field,
    value,
):
    eligible_member[field] = value

    with pytest.raises(CorroborationDependencyError):
        check_eligibility(
            connection,
            request_context,
        )


@pytest.mark.parametrize(
    "missing_field",
    [
        "requestId",
        "circleId",
        "requesterId",
        "expectedSenderId",
    ],
)
def test_reject_incomplete_request_context(
    connection,
    request_context,
    eligibility_dependencies,
    missing_field,
):
    del request_context[missing_field]

    with pytest.raises(CorroborationDependencyError):
        check_eligibility(
            connection,
            request_context,
        )


@pytest.mark.parametrize(
    "invalid_value",
    ["", None, 123],
)
def test_reject_invalid_request_identifier(
    connection,
    request_context,
    eligibility_dependencies,
    invalid_value,
):
    request_context["requestId"] = invalid_value

    with pytest.raises(CorroborationDependencyError):
        check_eligibility(
            connection,
            request_context,
        )


def test_eligibility_requires_active_transaction(
    connection,
    request_context,
    eligibility_dependencies,
):
    connection.rollback()

    with pytest.raises(RuntimeError):
        check_eligibility(
            connection,
            request_context,
        )


def test_eligibility_propagates_database_failure(
    connection,
    request_context,
    eligibility_dependencies,
    monkeypatch,
):
    def database_failure(**kwargs):
        raise sqlite3.OperationalError(
            "Database unavailable"
        )

    monkeypatch.setattr(
        service,
        "get_circle_member",
        database_failure,
    )

    with pytest.raises(sqlite3.OperationalError):
        check_eligibility(
            connection,
            request_context,
        )



# --------------------------------------------------
# Canonical corroboration payload construction
# --------------------------------------------------

CHALLENGE_ID = (
    "ch_550e8400-e29b-41d4-a716-446655440002"
)

REQUEST_HASH = "a" * 64
CHALLENGE_COMMITMENT = "b" * 64

SIGNED_AT = "2026-11-26T10:05:00Z"


@pytest.fixture
def signing_request_context(request_context):
    return {
        **request_context,
        "requestHash": REQUEST_HASH,
        "policyVersion": 1,
        "createdAt": CREATED_AT,
        "expiresAt": EXPIRES_AT,
    }


@pytest.fixture
def signing_challenge_context():
    return {
        "requestId": REQUEST_ID,
        "requestHash": REQUEST_HASH,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "challengeId": CHALLENGE_ID,
        "challengeCommitment": CHALLENGE_COMMITMENT,
        "expiresAt": EXPIRES_AT,
    }


def make_signed_payload(
    signing_request_context,
    signing_challenge_context,
    **overrides,
):
    arguments = {
        "request_context": signing_request_context,
        "challenge_context": signing_challenge_context,
        "corroborator_member_id": "member_perera_dilini",
        "device_id": "device_dilini_01",
        "response": "SUPPORTS_REQUEST",
        "signed_at": SIGNED_AT,
    }

    arguments.update(overrides)

    return build_corroboration_payload(**arguments)


def test_exact_signed_payload_contract(
    signing_request_context,
    signing_challenge_context,
):
    payload = make_signed_payload(
        signing_request_context,
        signing_challenge_context,
    )

    expected = {
        "version": 1,
        "requestId": REQUEST_ID,
        "requestHash": REQUEST_HASH,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "corroboratorId": "member_perera_dilini",
        "deviceId": "device_dilini_01",
        "decision": "CORROBORATED",
        "response": "SUPPORTS_REQUEST",
        "challengeId": CHALLENGE_ID,
        "challengeCommitment": CHALLENGE_COMMITMENT,
        "policyVersion": 1,
        "expiresAt": EXPIRES_AT,
        "signedAt": SIGNED_AT,
    }

    assert len(payload) == 14
    assert payload == expected


@pytest.mark.parametrize(
    "response",
    [
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ],
)
def test_valid_corroboration_responses(
    signing_request_context,
    signing_challenge_context,
    response,
):
    payload = make_signed_payload(
        signing_request_context,
        signing_challenge_context,
        response=response,
    )

    assert payload["response"] == response
    assert payload["decision"] == "CORROBORATED"


@pytest.mark.parametrize(
    "response",
    [
        "CONFIRMED",
        "REJECTED",
        "AUTHORISED",
        "CORROBORATED",
        "",
        None,
    ],
)
def test_reject_invalid_corroboration_response(
    signing_request_context,
    signing_challenge_context,
    response,
):
    with pytest.raises(CorroborationError) as error:
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
            response=response,
        )

    assert (
        error.value.code
        == "INVALID_CORROBORATION_RESPONSE"
    )


@pytest.mark.parametrize(
    "field",
    [
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "policyVersion",
    ],
)
def test_reject_missing_signing_request_field(
    signing_request_context,
    signing_challenge_context,
    field,
):
    del signing_request_context[field]

    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
        )


@pytest.mark.parametrize(
    "field",
    [
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "challengeId",
        "challengeCommitment",
        "expiresAt",
    ],
)
def test_reject_missing_signing_challenge_field(
    signing_request_context,
    signing_challenge_context,
    field,
):
    del signing_challenge_context[field]

    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "req_other"),
        ("requestHash", "c" * 64),
        ("requesterId", "kamal"),
        ("expectedSenderId", "dilini"),
    ],
)
def test_reject_request_challenge_mismatch(
    signing_request_context,
    signing_challenge_context,
    field,
    value,
):
    signing_challenge_context[field] = value

    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
        )


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        "",
    ],
)
def test_reject_invalid_request_hash(
    signing_request_context,
    signing_challenge_context,
    invalid_hash,
):
    signing_request_context["requestHash"] = invalid_hash
    signing_challenge_context["requestHash"] = invalid_hash

    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
        )


@pytest.mark.parametrize(
    "invalid_commitment",
    [
        "b" * 63,
        "b" * 65,
        "B" * 64,
        "z" * 64,
    ],
)
def test_reject_invalid_challenge_commitment(
    signing_request_context,
    signing_challenge_context,
    invalid_commitment,
):
    signing_challenge_context[
        "challengeCommitment"
    ] = invalid_commitment

    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
        )


@pytest.mark.parametrize(
    "invalid_version",
    [
        0,
        -1,
        True,
        1.0,
        "1",
        None,
        9007199254740992,
    ],
)
def test_reject_invalid_policy_version(
    signing_request_context,
    signing_challenge_context,
    invalid_version,
):
    signing_request_context[
        "policyVersion"
    ] = invalid_version

    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
        )


@pytest.mark.parametrize(
    "invalid_request_id",
    [
        "request_123",
        "req_invalid",
        "req_550E8400-e29b-41d4-a716-446655440000",
    ],
)
def test_reject_invalid_request_id(
    signing_request_context,
    signing_challenge_context,
    invalid_request_id,
):
    signing_request_context[
        "requestId"
    ] = invalid_request_id

    signing_challenge_context[
        "requestId"
    ] = invalid_request_id

    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
        )


@pytest.mark.parametrize(
    "invalid_challenge_id",
    [
        "challenge_123",
        "ch_invalid",
        "ch_550E8400-e29b-41d4-a716-446655440002",
    ],
)
def test_reject_invalid_challenge_id(
    signing_request_context,
    signing_challenge_context,
    invalid_challenge_id,
):
    signing_challenge_context[
        "challengeId"
    ] = invalid_challenge_id

    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
        )


@pytest.mark.parametrize(
    "signed_at",
    [
        EXPIRES_AT,
        "2026-11-26T10:10:01Z",
    ],
)
def test_reject_signing_at_or_after_expiry(
    signing_request_context,
    signing_challenge_context,
    signed_at,
):
    with pytest.raises(CorroborationError) as error:
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
            signed_at=signed_at,
        )

    assert error.value.code == "REQUEST_EXPIRED"


def test_allow_signing_before_expiry(
    signing_request_context,
    signing_challenge_context,
):
    payload = make_signed_payload(
        signing_request_context,
        signing_challenge_context,
        signed_at="2026-11-26T10:09:59Z",
    )

    assert (
        payload["signedAt"]
        == "2026-11-26T10:09:59Z"
    )


@pytest.mark.parametrize(
    "signed_at",
    [
        "invalid",
        "2026-11-26T10:05:00",
        "2026-11-26T10:05:00.123Z",
    ],
)
def test_reject_invalid_signed_timestamp(
    signing_request_context,
    signing_challenge_context,
    signed_at,
):
    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
            signed_at=signed_at,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("corroborator_member_id", ""),
        ("corroborator_member_id", None),
        ("device_id", ""),
        ("device_id", None),
    ],
)
def test_reject_missing_signing_identity(
    signing_request_context,
    signing_challenge_context,
    field,
    value,
):
    with pytest.raises(CorroborationDependencyError):
        make_signed_payload(
            signing_request_context,
            signing_challenge_context,
            **{field: value},
        )


def test_payload_construction_preserves_inputs(
    signing_request_context,
    signing_challenge_context,
):
    original_request = dict(signing_request_context)
    original_challenge = dict(signing_challenge_context)

    first = make_signed_payload(
        signing_request_context,
        signing_challenge_context,
    )

    second = make_signed_payload(
        signing_request_context,
        signing_challenge_context,
    )

    assert first == second
    assert first is not second

    assert signing_request_context == original_request
    assert signing_challenge_context == original_challenge



# --------------------------------------------------
# Cryptographic signing and verification
# --------------------------------------------------

RECEIVED_AT = "2026-11-26T10:05:01Z"
VERIFICATION_AT = "2026-11-26T10:05:02Z"


@pytest.fixture
def signing_key():
    return Ed25519PrivateKey.generate()


def create_test_signature(payload, private_key):
    canonical_bytes = rfc8785.dumps(payload)

    signature = private_key.sign(canonical_bytes)

    return base64.b64encode(signature).decode("ascii")


@pytest.fixture
def crypto_dependencies(
    monkeypatch,
    eligible_member,
    eligibility_dependencies,
    signing_key,
):
    monkeypatch.setattr(
        service,
        "get_device_public_key",
        lambda **kwargs: signing_key.public_key(),
    )

    monkeypatch.setattr(
        service,
        "is_device_trusted_at",
        lambda **kwargs: True,
    )

    monkeypatch.setattr(
        service,
        "get_membership_at",
        lambda **kwargs: eligible_member,
    )


@pytest.fixture
def signed_evidence(
    signing_request_context,
    signing_challenge_context,
    signing_key,
):
    payload = make_signed_payload(
        signing_request_context,
        signing_challenge_context,
    )

    return {
        "signedPayload": payload,
        "signature": create_test_signature(
            payload,
            signing_key,
        ),
    }


def verification_provider(*, request_id, connection):
    assert request_id == REQUEST_ID
    assert connection.in_transaction

    return make_lifecycle(
        serverTime=VERIFICATION_AT,
    )


def check_signed_evidence(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    **overrides,
):
    arguments = {
        "signed_payload": signed_evidence["signedPayload"],
        "signature": signed_evidence["signature"],
        "request_context": signing_request_context,
        "challenge_context": signing_challenge_context,
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
        "received_at": RECEIVED_AT,
        "lifecycle_provider": verification_provider,
        "connection": connection,
    }

    arguments.update(overrides)

    return verify_corroboration_submission(**arguments)


def test_verify_valid_signature(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
):
    result = check_signed_evidence(
        connection,
        signing_request_context,
        signing_challenge_context,
        signed_evidence,
    )

    assert result["verified"] is True

    assert (
        result["corroboratorMemberId"]
        == "member_perera_dilini"
    )

    assert (
        result["signedPayload"]
        == signed_evidence["signedPayload"]
    )

    assert result["signature"] == signed_evidence["signature"]
    assert result["receivedAt"] == RECEIVED_AT


def test_verify_valid_concern_response(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    signing_key,
):
    payload = signed_evidence["signedPayload"]

    payload["response"] = "RAISES_CONCERN"

    signed_evidence["signature"] = create_test_signature(
        payload,
        signing_key,
    )

    result = check_signed_evidence(
        connection,
        signing_request_context,
        signing_challenge_context,
        signed_evidence,
    )

    assert result["verified"] is True

    assert (
        result["signedPayload"]["response"]
        == "RAISES_CONCERN"
    )


def test_reject_tampered_response(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
):
    signed_evidence["signedPayload"][
        "response"
    ] = "RAISES_CONCERN"

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert error.value.code == "INVALID_SIGNATURE"


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId",
         "req_550e8400-e29b-41d4-a716-446655440099"),
        ("requestHash", "c" * 64),
        ("requesterId", "kamal"),
        ("expectedSenderId", "kamal"),
        ("corroboratorId", "member_perera_kamal"),
        ("deviceId", "device_kamal_01"),
        ("decision", "CONFIRMED"),
        ("challengeId",
         "ch_550e8400-e29b-41d4-a716-446655440099"),
        ("challengeCommitment", "d" * 64),
        ("policyVersion", 2),
        ("expiresAt", "2026-11-26T10:20:00Z"),
    ],
)
def test_reject_modified_binding(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    signing_key,
    field,
    value,
):
    payload = signed_evidence["signedPayload"]

    payload[field] = value

    # Even a cryptographically valid signature must not
    # override authoritative request binding.

    signed_evidence["signature"] = create_test_signature(
        payload,
        signing_key,
    )

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert (
        error.value.code
        == "CORROBORATION_BINDING_MISMATCH"
    )


def test_reject_signature_from_wrong_key(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
):
    wrong_key = Ed25519PrivateKey.generate()

    signed_evidence["signature"] = create_test_signature(
        signed_evidence["signedPayload"],
        wrong_key,
    )

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert error.value.code == "INVALID_SIGNATURE"


@pytest.mark.parametrize(
    "invalid_signature",
    [
        None,
        123,
        "",
        "not-valid-base64!",
        base64.b64encode(b"x" * 63).decode("ascii"),
        base64.b64encode(b"x" * 65).decode("ascii"),
        base64.b64encode(b"x" * 64).decode("ascii"),
    ],
)
def test_reject_invalid_signature(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    invalid_signature,
):
    signed_evidence["signature"] = invalid_signature

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert error.value.code == "INVALID_SIGNATURE"


@pytest.mark.parametrize(
    "field",
    [
        "requestId",
        "requestHash",
        "corroboratorId",
        "response",
        "challengeCommitment",
        "signedAt",
    ],
)
def test_reject_missing_signed_field(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    field,
):
    del signed_evidence["signedPayload"][field]

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert error.value.code == "INVALID_SIGNED_PAYLOAD"


def test_reject_additional_signed_field(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
):
    signed_evidence["signedPayload"]["extra"] = True

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert error.value.code == "INVALID_SIGNED_PAYLOAD"


@pytest.mark.parametrize(
    "signed_at",
    [
        "2026-11-26T10:04:59Z",
        "2026-11-26T10:05:03Z",
        EXPIRES_AT,
        "invalid-timestamp",
    ],
)
def test_reject_invalid_signing_time(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    signing_key,
    signed_at,
):
    payload = signed_evidence["signedPayload"]

    payload["signedAt"] = signed_at

    signed_evidence["signature"] = create_test_signature(
        payload,
        signing_key,
    )

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert (
        error.value.code
        == "INVALID_CORROBORATION_TIMESTAMP"
    )


@pytest.mark.parametrize(
    "received_at",
    [
        "2026-11-26T10:04:59Z",
        "2026-11-26T10:05:03Z",
        EXPIRES_AT,
    ],
)
def test_reject_invalid_receipt_time(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    received_at,
):
    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
            received_at=received_at,
        )

    assert (
        error.value.code
        == "INVALID_CORROBORATION_TIMESTAMP"
    )


def test_reject_missing_public_key(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "get_device_public_key",
        lambda **kwargs: None,
    )

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert (
        error.value.code
        == "DEVICE_PUBLIC_KEY_UNAVAILABLE"
    )


def test_reject_historically_untrusted_device(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    monkeypatch,
):
    def historical_trust(**kwargs):
        assert kwargs["checked_at"] == parse_timestamp(
            SIGNED_AT
        )

        assert kwargs["connection"] is connection

        return False

    monkeypatch.setattr(
        service,
        "is_device_trusted_at",
        historical_trust,
    )

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert (
        error.value.code
        == "DEVICE_NOT_TRUSTED_WHEN_SIGNED"
    )


@pytest.mark.parametrize(
    "historical_override",
    [
        None,
        {"status": "SUSPENDED"},
        {"roles": []},
        {"permissions": []},
        {"memberId": "member_perera_kamal"},
    ],
)
def test_reject_historically_ineligible_member(
    connection,
    signing_request_context,
    signing_challenge_context,
    signed_evidence,
    crypto_dependencies,
    eligible_member,
    monkeypatch,
    historical_override,
):
    historical_member = (
        None
        if historical_override is None
        else {
            **eligible_member,
            **historical_override,
        }
    )

    monkeypatch.setattr(
        service,
        "get_membership_at",
        lambda **kwargs: historical_member,
    )

    with pytest.raises(CorroborationError) as error:
        check_signed_evidence(
            connection,
            signing_request_context,
            signing_challenge_context,
            signed_evidence,
        )

    assert (
        error.value.code
        == "MEMBERSHIP_NOT_ELIGIBLE_WHEN_SIGNED"
    )


def test_canonical_signature_independent_of_key_order(
    signed_evidence,
    signing_key,
):
    payload = signed_evidence["signedPayload"]

    reordered_payload = dict(
        reversed(list(payload.items()))
    )

    first_signature = create_test_signature(
        payload,
        signing_key,
    )

    second_signature = create_test_signature(
        reordered_payload,
        signing_key,
    )

    assert first_signature == second_signature



def test_sign_and_verify_corroboration(
    connection,
    signing_request_context,
    signing_challenge_context,
    crypto_dependencies,
    signing_key,
    monkeypatch,
):
    monkeypatch.setattr(
        service,
        "now",
        lambda: parse_timestamp(SIGNED_AT),
    )

    def test_device_signer(**kwargs):
        assert (
            kwargs["authenticated_user_id"] == "dilini"
        )

        assert (
            kwargs["device_id"] == "device_dilini_01"
        )

        assert (
            kwargs["circle_id"]
            == signing_request_context["circleId"]
        )

        assert kwargs["connection"] is connection

        return create_test_signature(
            kwargs["payload"],
            signing_key,
        )

    monkeypatch.setattr(
        service,
        "sign_as_device",
        test_device_signer,
    )

    def signing_provider(*, request_id, connection):
        return make_lifecycle(
            serverTime=SIGNED_AT,
        )

    signed_evidence = sign_validated_corroboration(
        request_context=signing_request_context,
        challenge_context=signing_challenge_context,
        authenticated_user_id="dilini",
        authenticated_device_id="device_dilini_01",
        response="SUPPORTS_REQUEST",
        lifecycle_provider=signing_provider,
        connection=connection,
    )

    assert set(signed_evidence) == {
        "signedPayload",
        "signature",
    }

    result = check_signed_evidence(
        connection,
        signing_request_context,
        signing_challenge_context,
        signed_evidence,
    )

    assert result["verified"] is True


# --------------------------------------------------
# 67E.2A-C: Lifecycle and sender decision precedence
# --------------------------------------------------


@pytest.mark.parametrize(
    "server_time",
    [
        UNLOCK_AT,
        EXPIRES_AT,
        "2026-11-26T10:11:00Z",
    ],
)
def test_reject_cancelled_request(connection, server_time):
    status = make_lifecycle(
        requestStatus="cancelled",
        challengeState="cancelled",
        corroborationAvailable=False,
        serverTime=server_time,
    )

    with pytest.raises(CorroborationError) as error:
        check_lifecycle(connection, status)

    assert error.value.code == "REQUEST_CANCELLED"
    assert connection.in_transaction


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "requestStatus": "cancelled",
            "challengeState": "issued",
            "corroborationAvailable": False,
        },
        {
            "requestStatus": "delivered",
            "challengeState": "cancelled",
            "corroborationAvailable": False,
        },
        {
            "requestStatus": "cancelled",
            "challengeState": "cancelled",
            "corroborationAvailable": True,
        },
    ],
)
def test_reject_inconsistent_cancellation(
    connection,
    overrides,
):
    with pytest.raises(CorroborationDependencyError):
        check_lifecycle(
            connection,
            make_lifecycle(**overrides),
        )


@pytest.mark.parametrize(
    "request_status",
    ["confirmed", "rejected"],
)
def test_reject_accepted_direct_sender_decision(
    connection,
    monkeypatch,
    request_status,
):
    original_connection = connection

    def accepted(*, request_id, connection):
        assert request_id == REQUEST_ID
        assert connection is original_connection
        assert connection.in_transaction
        return True

    monkeypatch.setattr(
        service,
        "has_accepted_sender_decision",
        accepted,
    )

    status = make_lifecycle(
        requestStatus=request_status,
        challengeState="used",
        corroborationAvailable=False,
    )

    with pytest.raises(CorroborationError) as error:
        check_lifecycle(connection, status)

    assert error.value.code == "DECISION_ALREADY_ACCEPTED"
    assert connection.in_transaction


def test_no_accepted_sender_decision(
    connection,
    monkeypatch,
):
    original_connection = connection

    def not_accepted(*, request_id, connection):
        assert request_id == REQUEST_ID
        assert connection is original_connection
        assert connection.in_transaction
        return False

    monkeypatch.setattr(
        service,
        "has_accepted_sender_decision",
        not_accepted,
    )

    status = make_lifecycle()

    assert check_lifecycle(connection, status) == status


@pytest.mark.parametrize(
    "invalid_result",
    [None, 0, 1, "false", {}],
)
def test_reject_invalid_sender_decision_status(
    connection,
    monkeypatch,
    invalid_result,
):
    monkeypatch.setattr(
        service,
        "has_accepted_sender_decision",
        lambda **kwargs: invalid_result,
    )

    with pytest.raises(CorroborationDependencyError):
        check_lifecycle(connection, make_lifecycle())


def test_sender_decision_database_failure(
    connection,
    monkeypatch,
):
    def unavailable(**kwargs):
        raise sqlite3.OperationalError(
            "Sender decision database unavailable"
        )

    monkeypatch.setattr(
        service,
        "has_accepted_sender_decision",
        unavailable,
    )

    with pytest.raises(sqlite3.OperationalError):
        check_lifecycle(connection, make_lifecycle())

    assert connection.in_transaction


def test_cancelled_request_does_not_query_sender_decision(
    connection,
    monkeypatch,
):
    def unexpected_lookup(**kwargs):
        pytest.fail(
            "Cancelled request must not query sender decisions"
        )

    monkeypatch.setattr(
        service,
        "has_accepted_sender_decision",
        unexpected_lookup,
    )

    status = make_lifecycle(
        requestStatus="cancelled",
        challengeState="cancelled",
        corroborationAvailable=False,
    )

    with pytest.raises(CorroborationError) as error:
        check_lifecycle(connection, status)

    assert error.value.code == "REQUEST_CANCELLED"
