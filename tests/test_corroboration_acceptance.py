import base64
import json

from app.corroboration_service import (
    _build_corroboration_acceptance_result,
)
import inspect
from datetime import datetime, timezone, timedelta
from uuid import uuid4

import pytest

from app.corroboration_service import (
    accept_corroboration,
    CorroborationError,
    CorroborationDependencyError,
)
from api.error_handlers import convert_service_error


@pytest.fixture
def submission():
    return {
        "submission_id": f"sub_{uuid4()}",
        "received_at": datetime(
            2026, 11, 29, 12, 0, 0,
            tzinfo=timezone.utc,
        ),
        "authenticated_user_id": "mum",
        "authenticated_device_id": "device_mum_01",
        "request_id": f"req_{uuid4()}",
        "response": "SUPPORTS_REQUEST",
        "proof": object(),
    }


def test_acceptance_function_signature():
    parameters = inspect.signature(
        accept_corroboration
    ).parameters

    assert list(parameters) == [
        "submission_id",
        "received_at",
        "authenticated_user_id",
        "authenticated_device_id",
        "request_id",
        "response",
        "proof",
    ]

    for parameter in parameters.values():
        assert (
            parameter.kind
            == inspect.Parameter.KEYWORD_ONLY
        )
        assert (
            parameter.default
            == inspect.Parameter.empty
        )


@pytest.mark.parametrize(
    "submission_id",
    [
        None,
        "",
        "invalid",
        "sub_invalid",
        str(uuid4()),
        f"sub_{str(uuid4()).upper()}",
        "sub_00000000-0000-0000-0000-000000000000",
    ],
)
def test_invalid_submission_id(
    submission, submission_id
):
    submission["submission_id"] = submission_id

    with pytest.raises(CorroborationError) as exc:
        accept_corroboration(**submission)

    assert exc.value.code == "INVALID_REQUEST"
    assert convert_service_error(
        exc.value
    ).status_code == 400


@pytest.mark.parametrize(
    "received_at",
    [
        None,
        "2026-11-29T12:00:00Z",
        datetime(2026, 11, 29, 12, 0, 0),
        datetime(
            2026, 11, 29, 12, 0, 0,
            tzinfo=timezone(timedelta(hours=5)),
        ),
        datetime(
            2026, 11, 29, 12, 0, 0, 123,
            tzinfo=timezone.utc,
        ),
    ],
)
def test_invalid_received_at(
    submission, received_at
):
    submission["received_at"] = received_at

    with pytest.raises(CorroborationError) as exc:
        accept_corroboration(**submission)

    assert exc.value.code == "INVALID_SUBMITTED_TIME"
    assert convert_service_error(
        exc.value
    ).status_code == 400


@pytest.mark.parametrize(
    "field",
    [
        "authenticated_user_id",
        "authenticated_device_id",
    ],
)
@pytest.mark.parametrize("value", [None, "", " "])
def test_missing_authentication(
    submission, field, value
):
    submission[field] = value

    with pytest.raises(CorroborationError) as exc:
        accept_corroboration(**submission)

    assert exc.value.code == "UNAUTHENTICATED"
    assert convert_service_error(
        exc.value
    ).status_code == 401


@pytest.mark.parametrize(
    "request_id",
    [None, "", " "],
)
def test_missing_request_id(
    submission, request_id
):
    submission["request_id"] = request_id

    with pytest.raises(CorroborationError) as exc:
        accept_corroboration(**submission)

    assert exc.value.code == "INVALID_REQUEST"


@pytest.mark.parametrize(
    "response",
    [
        None,
        "",
        "CONFIRMED",
        "REJECTED",
        "INVALID",
    ],
)
def test_invalid_response(submission, response):
    submission["response"] = response

    with pytest.raises(CorroborationError) as exc:
        accept_corroboration(**submission)

    assert exc.value.code == "INVALID_REQUEST"


def test_missing_proof(submission):
    submission["proof"] = None

    with pytest.raises(CorroborationError) as exc:
        accept_corroboration(**submission)

    assert exc.value.code == "PROOF_INVALID"
    assert convert_service_error(
        exc.value
    ).status_code == 403


@pytest.mark.parametrize(
    "response",
    [
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ],
)
def test_acceptance_fails_closed(
    submission, response
):
    submission["response"] = response

    with pytest.raises(CorroborationError) as exc:
        accept_corroboration(**submission)

    assert exc.value.code == "INTEGRATION_PENDING"
    assert convert_service_error(
        exc.value
    ).status_code == 503


def test_dependency_error_mapping():
    error = CorroborationDependencyError(
        "Authoritative dependency unavailable"
    )

    converted = convert_service_error(error)

    assert converted.status_code == 503
    assert (
        converted.detail["code"]
        == "DEPENDENCY_UNAVAILABLE"
    )

@pytest.fixture
def accepted_evidence(submission):
    return {
        "signedPayload": {
            "version": 1,
            "requestId": submission["request_id"],
            "requestHash": "a" * 64,
            "requesterId": "alex",
            "expectedSenderId": "mum",
            "corroboratorId": "member_perera_dilini",
            "deviceId": "device_dilini_01",
            "decision": "CORROBORATED",
            "response": "SUPPORTS_REQUEST",
            "challengeId": f"ch_{uuid4()}",
            "challengeCommitment": "b" * 64,
            "policyVersion": 1,
            "expiresAt": "2026-11-29T12:10:00Z",
            "signedAt": "2026-11-29T12:05:00Z",
        },
        "signature": base64.b64encode(
            bytes(64)
        ).decode("ascii"),
        "verified": True,
        "eligible": True,
        "receivedAt": "2026-11-29T12:05:01Z",
        "acceptedAt": "2026-11-29T12:05:02Z",
        "policyDecisionId": "policy_test_01",
    }


@pytest.mark.parametrize(
    "response",
    [
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ],
)
def test_successful_return_structure(
    submission,
    accepted_evidence,
    response,
):
    accepted_evidence["signedPayload"][
        "response"
    ] = response

    result = _build_corroboration_acceptance_result(
        submission_id=submission["submission_id"],
        accepted_evidence=accepted_evidence,
    )

    assert result == {
        "success": True,
        "submissionId": submission["submission_id"],
        "requestId": submission["request_id"],
        "decision": "CORROBORATED",
        "response": response,
        "evidence": accepted_evidence,
    }


def test_success_result_json_serializable(
    submission,
    accepted_evidence,
):
    result = _build_corroboration_acceptance_result(
        submission_id=submission["submission_id"],
        accepted_evidence=accepted_evidence,
    )

    assert json.loads(
        json.dumps(result)
    ) == result


def test_success_result_independent_copy(
    submission,
    accepted_evidence,
):
    result = _build_corroboration_acceptance_result(
        submission_id=submission["submission_id"],
        accepted_evidence=accepted_evidence,
    )

    result["evidence"]["signedPayload"][
        "deviceId"
    ] = "modified"

    assert (
        accepted_evidence["signedPayload"]["deviceId"]
        == "device_dilini_01"
    )


def test_success_result_stable_for_retry(
    submission,
    accepted_evidence,
):
    first = _build_corroboration_acceptance_result(
        submission_id=submission["submission_id"],
        accepted_evidence=accepted_evidence,
    )

    second = _build_corroboration_acceptance_result(
        submission_id=submission["submission_id"],
        accepted_evidence=accepted_evidence,
    )

    assert first == second


@pytest.mark.parametrize(
    "field",
    [
        "signedPayload",
        "signature",
        "verified",
        "eligible",
        "receivedAt",
        "acceptedAt",
        "policyDecisionId",
    ],
)
def test_success_result_missing_evidence_field(
    submission,
    accepted_evidence,
    field,
):
    del accepted_evidence[field]

    with pytest.raises(
        CorroborationDependencyError
    ):
        _build_corroboration_acceptance_result(
            submission_id=submission["submission_id"],
            accepted_evidence=accepted_evidence,
        )


@pytest.mark.parametrize(
    "field",
    ["verified", "eligible"],
)
def test_success_result_negative_acceptance_flag(
    submission,
    accepted_evidence,
    field,
):
    accepted_evidence[field] = False

    with pytest.raises(
        CorroborationDependencyError
    ):
        _build_corroboration_acceptance_result(
            submission_id=submission["submission_id"],
            accepted_evidence=accepted_evidence,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("decision", "CONFIRMED"),
        ("response", "INVALID"),
        ("requestId", ""),
        ("signedAt", "invalid"),
        ("expiresAt", "2026-11-29T12:05:02Z"),
    ],
)
def test_success_result_invalid_payload(
    submission,
    accepted_evidence,
    field,
    value,
):
    accepted_evidence["signedPayload"][
        field
    ] = value

    with pytest.raises(
        CorroborationDependencyError
    ):
        _build_corroboration_acceptance_result(
            submission_id=submission["submission_id"],
            accepted_evidence=accepted_evidence,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("signature", ""),
        ("policyDecisionId", ""),
        ("receivedAt", "invalid"),
        ("receivedAt", "2026-11-29T12:04:59Z"),
        ("acceptedAt", "2026-11-29T12:05:00Z"),
    ],
)
def test_success_result_invalid_metadata(
    submission,
    accepted_evidence,
    field,
    value,
):
    accepted_evidence[field] = value

    with pytest.raises(
        CorroborationDependencyError
    ):
        _build_corroboration_acceptance_result(
            submission_id=submission["submission_id"],
            accepted_evidence=accepted_evidence,
        )


def test_success_result_does_not_expose_proof(
    submission,
    accepted_evidence,
):
    result = _build_corroboration_acceptance_result(
        submission_id=submission["submission_id"],
        accepted_evidence=accepted_evidence,
    )

    assert "proof" not in result
    assert "proof" not in result["evidence"]
    assert "proof" not in result["evidence"]["signedPayload"]

# 67E.3F: Stage 1 preliminary validation

import sqlite3 as stage_one_sqlite
from datetime import datetime as StageOneDatetime
from datetime import timezone as stage_one_timezone
from types import SimpleNamespace as StageOneProof
from copy import deepcopy as stage_one_copy

import pytest
import app.corroboration_service as stage_one_service


@pytest.fixture
def stage_one_context():
    request = {
        "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
        "circleId": "circle_test",
        "requestHash": "a" * 64,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "policyVersion": 1,
        "createdAt": "2026-11-26T10:00:00Z",
        "status": "delivered",
        "earlyCorroborationRequestedAt": None,
    }

    challenge = {
        "challengeId": "challenge_test",
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "challengeCommitment": "b" * 64,
        "issuedAt": request["createdAt"],
        "expiresAt": "2026-11-26T10:10:00Z",
        "state": "issued",
    }

    proof = StageOneProof(
        proof="test-opaque-proof",
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge["challengeCommitment"],
        policy_version=request["policyVersion"],
        response="SUPPORTS_REQUEST",
    )

    lifecycle = {
        "requestId": request["requestId"],
        "requestStatus": "delivered",
        "challengeState": "issued",
        "serverTime": "2026-11-26T10:06:00Z",
        "expiresAt": challenge["expiresAt"],
        "corroborationAvailableAt": "2026-11-26T10:05:00Z",
        "corroborationAvailable": True,
        "earlyCorroborationRequestedAt": None,
        "policyVersion": 1,
    }

    inputs = {
        "submission_id":
            "sub_550e8400-e29b-41d4-a716-446655440000",
        "received_at": StageOneDatetime(
            2026, 11, 26, 10, 6,
            tzinfo=stage_one_timezone.utc,
        ),
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
        "request_id": request["requestId"],
        "response": "SUPPORTS_REQUEST",
        "proof": proof,
    }

    return request, challenge, proof, lifecycle, inputs


@pytest.fixture
def stage_one_connection():
    connection = stage_one_sqlite.connect(":memory:")
    connection.execute("BEGIN")

    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


@pytest.fixture
def stage_one_repositories(monkeypatch, stage_one_context):
    request, challenge, _, _, _ = stage_one_context

    monkeypatch.setattr(
        stage_one_service,
        "get_request",
        lambda **kwargs: request,
    )

    monkeypatch.setattr(
        stage_one_service,
        "get_challenge_for_request",
        lambda **kwargs: challenge,
    )


def test_stage_one_load_context(
    stage_one_context,
    stage_one_connection,
    stage_one_repositories,
):
    request, challenge, _, _, _ = stage_one_context

    result = stage_one_service._load_corroboration_context(
        request_id=request["requestId"],
        connection=stage_one_connection,
    )

    assert result == (request, challenge)
    assert stage_one_connection.in_transaction


@pytest.mark.parametrize(
    "dependency,code",
    [
        ("get_request", "REQUEST_NOT_FOUND"),
        ("get_challenge_for_request", "CHALLENGE_NOT_FOUND"),
    ],
)
def test_stage_one_missing_context(
    monkeypatch,
    stage_one_context,
    stage_one_connection,
    stage_one_repositories,
    dependency,
    code,
):
    monkeypatch.setattr(
        stage_one_service,
        dependency,
        lambda **kwargs: None,
    )

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._load_corroboration_context(
            request_id=stage_one_context[0]["requestId"],
            connection=stage_one_connection,
        )

    assert exc.value.code == code
    assert stage_one_connection.in_transaction


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "wrong_request"),
        ("requestHash", "c" * 64),
        ("requesterId", "wrong_requester"),
        ("expectedSenderId", "wrong_sender"),
        ("issuedAt", "2026-11-26T10:01:00Z"),
        ("expiresAt", "2026-11-26T10:00:00Z"),
        ("expiresAt", "invalid_timestamp"),
    ],
)
def test_stage_one_inconsistent_context(
    stage_one_context,
    stage_one_connection,
    stage_one_repositories,
    field,
    value,
):
    request, challenge, _, _, _ = stage_one_context
    challenge[field] = value

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        stage_one_service._load_corroboration_context(
            request_id=request["requestId"],
            connection=stage_one_connection,
        )


def test_stage_one_valid_proof_context(stage_one_context):
    request, challenge, proof, _, _ = stage_one_context

    assert (
        stage_one_service._validate_corroboration_proof_context(
            proof=proof,
            request_context=request,
            challenge_context=challenge,
            expected_response="SUPPORTS_REQUEST",
        )
        is None
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("proof", ""),
        ("proof", None),
        ("circle_id", ""),
        ("request_hash", "A" * 64),
        ("challenge_commitment", "invalid"),
        ("policy_version", True),
        ("policy_version", 0),
    ],
)
def test_stage_one_invalid_proof(
    stage_one_context,
    field,
    value,
):
    request, challenge, proof, _, _ = stage_one_context
    setattr(proof, field, value)

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._validate_corroboration_proof_context(
            proof=proof,
            request_context=request,
            challenge_context=challenge,
            expected_response="SUPPORTS_REQUEST",
        )

    assert exc.value.code == "PROOF_INVALID"


@pytest.mark.parametrize(
    "field,value",
    [
        ("circle_id", "wrong_circle"),
        ("action", "DIRECT_SENDER_RESPONSE"),
        ("request_id", "wrong_request"),
        ("request_hash", "c" * 64),
        ("challenge_id", "wrong_challenge"),
        ("challenge_commitment", "d" * 64),
        ("policy_version", 2),
    ],
)
def test_stage_one_wrong_proof_context(
    stage_one_context,
    field,
    value,
):
    request, challenge, proof, _, _ = stage_one_context
    setattr(proof, field, value)

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._validate_corroboration_proof_context(
            proof=proof,
            request_context=request,
            challenge_context=challenge,
            expected_response="SUPPORTS_REQUEST",
        )

    assert exc.value.code == "PROOF_WRONG_CONTEXT"


@pytest.fixture
def stage_one_dependencies(
    monkeypatch,
    stage_one_context,
    stage_one_repositories,
):
    request, challenge, proof, lifecycle, inputs = (
        stage_one_context
    )

    connection = stage_one_sqlite.connect(":memory:")
    connection.execute(
        "CREATE TABLE write_probe (value TEXT)"
    )
    connection.commit()

    member = {
        "memberId": "member_dilini",
        "userId": "dilini",
        "circleId": request["circleId"],
    }

    def lifecycle_check(**kwargs):
        supplied = kwargs["connection"]

        assert supplied is connection
        assert supplied.in_transaction
        assert supplied.execute(
            "PRAGMA query_only"
        ).fetchone()[0] == 1

        with pytest.raises(stage_one_sqlite.OperationalError):
            supplied.execute(
                "INSERT INTO write_probe VALUES ('blocked')"
            )

        return lifecycle

    def membership_check(**kwargs):
        assert kwargs["connection"] is connection
        assert kwargs["request_context"] == request
        assert kwargs["authenticated_user_id"] == "dilini"
        assert kwargs["authenticated_device_id"] == (
            "device_dilini_01"
        )
        return member

    monkeypatch.setattr(
        stage_one_service.database,
        "get_connection",
        lambda: connection,
    )

    monkeypatch.setattr(
        stage_one_service,
        "require_corroboration_available",
        lifecycle_check,
    )

    monkeypatch.setattr(
        stage_one_service,
        "require_eligible_corroborator",
        membership_check,
    )

    yield connection, member

    connection.close()


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_stage_one_preparation_success(
    stage_one_context,
    stage_one_dependencies,
    response,
):
    request, challenge, proof, lifecycle, inputs = (
        stage_one_context
    )

    connection, member = stage_one_dependencies
    inputs["response"] = response
    proof.response = response

    result = (
        stage_one_service._prepare_corroboration_stage_one(
            **inputs
        )
    )

    assert result["submission_id"] == inputs["submission_id"]
    assert result["received_at"] is inputs["received_at"]
    assert result["response"] == response
    assert result["request_context"] == request
    assert result["challenge_context"] == challenge
    assert result["member"] == member
    assert result["lifecycle"] == lifecycle

    assert result["request_context"] is not request
    assert result["challenge_context"] is not challenge
    assert result["member"] is not member

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        connection.execute("SELECT 1")


@pytest.mark.parametrize(
    "field,value",
    [
        ("policyVersion", 2),
        ("expiresAt", "2026-11-26T10:11:00Z"),
        ("requestStatus", "confirmed"),
        ("challengeState", "used"),
        (
            "earlyCorroborationRequestedAt",
            "2026-11-26T10:01:00Z",
        ),
    ],
)
def test_stage_one_lifecycle_mismatch(
    stage_one_context,
    stage_one_dependencies,
    field,
    value,
):
    _, _, _, lifecycle, inputs = stage_one_context
    connection, _ = stage_one_dependencies

    lifecycle[field] = value

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        stage_one_service._prepare_corroboration_stage_one(
            **inputs
        )

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        connection.execute("SELECT 1")


def test_stage_one_proof_failure_closes_connection(
    stage_one_context,
    stage_one_dependencies,
):
    _, _, proof, _, inputs = stage_one_context
    connection, _ = stage_one_dependencies

    proof.action = "CANCEL_REQUEST"

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._prepare_corroboration_stage_one(
            **inputs
        )

    assert exc.value.code == "PROOF_WRONG_CONTEXT"

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        connection.execute("SELECT 1")


def test_stage_one_membership_failure_closes_connection(
    monkeypatch,
    stage_one_context,
    stage_one_dependencies,
):
    connection, _ = stage_one_dependencies

    def reject_member(**kwargs):
        raise stage_one_service.CorroborationError(
            "ACCESS_DENIED",
            "Test membership refusal",
        )

    monkeypatch.setattr(
        stage_one_service,
        "require_eligible_corroborator",
        reject_member,
    )

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._prepare_corroboration_stage_one(
            **stage_one_context[4]
        )

    assert exc.value.code == "ACCESS_DENIED"

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        connection.execute("SELECT 1")

# 67E.4G: Stage 2 transactional validation


@pytest.fixture
def stage_two_dependencies(
    monkeypatch,
    stage_one_context,
    stage_one_repositories,
):
    request, challenge, proof, lifecycle, inputs = (
        stage_one_context
    )

    connection = stage_one_sqlite.connect(":memory:")
    connection.execute("BEGIN IMMEDIATE")

    member = {
        "memberId": "member_dilini",
        "userId": "dilini",
        "circleId": request["circleId"],
    }

    prepared = {
        "submission_id": inputs["submission_id"],
        "received_at": inputs["received_at"],
        "authenticated_user_id": inputs["authenticated_user_id"],
        "authenticated_device_id": inputs["authenticated_device_id"],
        "request_context": stage_one_copy(request),
        "challenge_context": stage_one_copy(challenge),
        "lifecycle": stage_one_copy(lifecycle),
        "member": stage_one_copy(member),
        "response": inputs["response"],
    }

    def lifecycle_check(**kwargs):
        assert kwargs["connection"] is connection
        assert connection.in_transaction
        return lifecycle

    def membership_check(**kwargs):
        assert kwargs["connection"] is connection
        assert connection.in_transaction
        return member

    monkeypatch.setattr(
        stage_one_service,
        "require_corroboration_available",
        lifecycle_check,
    )

    monkeypatch.setattr(
        stage_one_service,
        "require_eligible_corroborator",
        membership_check,
    )

    monkeypatch.setattr(
        stage_one_service,
        "now",
        lambda: StageOneDatetime(
            2026, 11, 26, 10, 6,
            tzinfo=stage_one_timezone.utc,
        ),
    )

    try:
        yield connection, prepared, member
    finally:
        connection.rollback()
        connection.close()


def test_stage_two_revalidation_success(
    stage_one_context,
    stage_two_dependencies,
):
    _, _, proof, _, _ = stage_one_context
    connection, prepared, _ = stage_two_dependencies

    result = (
        stage_one_service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )
    )

    assert result == prepared
    assert result is not prepared
    assert result["request_context"] is not (
        prepared["request_context"]
    )
    assert connection.in_transaction


@pytest.mark.parametrize(
    "record,field,value",
    [
        ("request", "circleId", "different_circle"),
        ("request", "policyVersion", 2),
        ("request", "requestHash", "c" * 64),
        ("challenge", "challengeId", "different_challenge"),
        ("challenge", "challengeCommitment", "d" * 64),
        ("challenge", "expiresAt", "2026-11-26T10:11:00Z"),
    ],
)
def test_stage_two_immutable_context_changed(
    stage_one_context,
    stage_two_dependencies,
    record,
    field,
    value,
):
    request, challenge, proof, _, _ = stage_one_context
    connection, prepared, _ = stage_two_dependencies

    target = request if record == "request" else challenge
    target[field] = value

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        stage_one_service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )

    assert connection.in_transaction


def test_stage_two_member_identity_changed(
    stage_one_context,
    stage_two_dependencies,
):
    _, _, proof, _, _ = stage_one_context
    connection, prepared, member = stage_two_dependencies

    member["memberId"] = "different_member"

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        stage_one_service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )

    assert connection.in_transaction


@pytest.mark.parametrize(
    "code",
    [
        "REQUEST_CANCELLED",
        "REQUEST_EXPIRED",
        "DECISION_ALREADY_ACCEPTED",
        "CORROBORATION_LOCKED",
    ],
)
def test_stage_two_lifecycle_refusal(
    monkeypatch,
    stage_one_context,
    stage_two_dependencies,
    code,
):
    _, _, proof, _, _ = stage_one_context
    connection, prepared, _ = stage_two_dependencies

    def refuse(**kwargs):
        raise stage_one_service.CorroborationError(
            code, "Transactional lifecycle refusal"
        )

    monkeypatch.setattr(
        stage_one_service,
        "require_corroboration_available",
        refuse,
    )

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )

    assert exc.value.code == code
    assert connection.in_transaction


@pytest.mark.parametrize(
    "code",
    [
        "DEVICE_NOT_TRUSTED",
        "DUPLICATE_MEMBER",
        "MEMBER_NOT_ACTIVE",
        "ACCESS_DENIED",
    ],
)
def test_stage_two_membership_refusal(
    monkeypatch,
    stage_one_context,
    stage_two_dependencies,
    code,
):
    _, _, proof, _, _ = stage_one_context
    connection, prepared, _ = stage_two_dependencies

    def refuse(**kwargs):
        raise stage_one_service.CorroborationError(
            code, "Transactional membership refusal"
        )

    monkeypatch.setattr(
        stage_one_service,
        "require_eligible_corroborator",
        refuse,
    )

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )

    assert exc.value.code == code
    assert connection.in_transaction


def test_stage_two_proof_context_changed(
    stage_one_context,
    stage_two_dependencies,
):
    _, _, proof, _, _ = stage_one_context
    connection, prepared, _ = stage_two_dependencies

    proof.action = "CANCEL_REQUEST"

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )

    assert exc.value.code == "PROOF_WRONG_CONTEXT"


@pytest.mark.parametrize(
    "mode",
    ["inactive", "read_only"],
)
def test_stage_two_invalid_transaction(
    stage_one_context,
    stage_two_dependencies,
    mode,
):
    _, _, proof, _, _ = stage_one_context
    connection, prepared, _ = stage_two_dependencies

    if mode == "inactive":
        connection.rollback()
    else:
        connection.execute("PRAGMA query_only = ON")

    with pytest.raises(RuntimeError):
        stage_one_service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )


@pytest.mark.parametrize(
    "minute,second,expired",
    [
        (9, 59, False),
        (10, 0, True),
        (10, 1, True),
    ],
)
def test_stage_two_acceptance_deadline(
    monkeypatch,
    stage_two_dependencies,
    minute,
    second,
    expired,
):
    connection, _, _ = stage_two_dependencies

    monkeypatch.setattr(
        stage_one_service,
        "now",
        lambda: StageOneDatetime(
            2026, 11, 26, 10, minute, second,
            tzinfo=stage_one_timezone.utc,
        ),
    )

    if expired:
        with pytest.raises(
            stage_one_service.CorroborationError
        ) as exc:
            stage_one_service._require_corroboration_acceptance_deadline(
                expires_at="2026-11-26T10:10:00Z",
                connection=connection,
            )

        assert exc.value.code == "REQUEST_EXPIRED"

    else:
        result = (
            stage_one_service._require_corroboration_acceptance_deadline(
                expires_at="2026-11-26T10:10:00Z",
                connection=connection,
            )
        )

        assert result == "2026-11-26T10:09:59Z"

    assert connection.in_transaction


def test_stage_two_invalid_deadline(
    stage_two_dependencies,
):
    connection, _, _ = stage_two_dependencies

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        stage_one_service._require_corroboration_acceptance_deadline(
            expires_at="invalid_timestamp",
            connection=connection,
        )


@pytest.fixture
def stage_two_signing(
    monkeypatch,
    stage_two_dependencies,
):
    connection, prepared, member = stage_two_dependencies
    calls = []

    def sign(**kwargs):
        assert kwargs["connection"] is connection
        assert connection.in_transaction

        calls.append("sign")

        return {
            "signedPayload": {
                "requestId": prepared["request_context"]["requestId"],
                "corroboratorId": member["memberId"],
                "response": kwargs["response"],
                "signedAt": "2026-11-26T10:06:00Z",
            },
            "signature": "controlled-test-signature",
        }

    def verify(**kwargs):
        assert kwargs["connection"] is connection
        assert connection.in_transaction

        calls.append("verify")

        return {
            "signedPayload": stage_one_copy(
                kwargs["signed_payload"]
            ),
            "signature": kwargs["signature"],
            "corroboratorMemberId": member["memberId"],
            "receivedAt": kwargs["received_at"],
            "verified": True,
        }

    monkeypatch.setattr(
        stage_one_service,
        "sign_validated_corroboration",
        sign,
    )

    monkeypatch.setattr(
        stage_one_service,
        "verify_corroboration_submission",
        verify,
    )

    return calls, verify


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_stage_two_sign_and_verify(
    stage_two_dependencies,
    stage_two_signing,
    response,
):
    connection, prepared, _ = stage_two_dependencies
    calls, _ = stage_two_signing

    prepared["response"] = response

    prepared["received_at"] = StageOneDatetime(
        2026, 11, 26, 10, 5,
        tzinfo=stage_one_timezone.utc,
    )

    result = (
        stage_one_service._sign_and_verify_corroboration_stage_two(
            context=prepared,
            connection=connection,
        )
    )

    assert calls == ["sign", "verify"]
    assert result["verified"] is True
    assert result["signedPayload"]["response"] == response
    assert result["receivedAt"] == "2026-11-26T10:06:00Z"
    assert prepared["received_at"].minute == 5
    assert connection.in_transaction


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("verified", 1),
        ("corroboratorMemberId", "wrong_member"),
        ("signature", "wrong_signature"),
        ("receivedAt", "2026-11-26T10:07:00Z"),
        ("signedPayload", {}),
    ],
)
def test_stage_two_verified_evidence_mismatch(
    monkeypatch,
    stage_two_dependencies,
    stage_two_signing,
    field,
    value,
):
    connection, prepared, _ = stage_two_dependencies
    _, original_verify = stage_two_signing

    def mismatched_verify(**kwargs):
        result = original_verify(**kwargs)
        result[field] = value
        return result

    monkeypatch.setattr(
        stage_one_service,
        "verify_corroboration_submission",
        mismatched_verify,
    )

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        stage_one_service._sign_and_verify_corroboration_stage_two(
            context=prepared,
            connection=connection,
        )

    assert connection.in_transaction


def test_stage_two_expiry_before_signing(
    monkeypatch,
    stage_two_dependencies,
    stage_two_signing,
):
    connection, prepared, _ = stage_two_dependencies
    calls, _ = stage_two_signing

    monkeypatch.setattr(
        stage_one_service,
        "now",
        lambda: StageOneDatetime(
            2026, 11, 26, 10, 10,
            tzinfo=stage_one_timezone.utc,
        ),
    )

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._sign_and_verify_corroboration_stage_two(
            context=prepared,
            connection=connection,
        )

    assert exc.value.code == "REQUEST_EXPIRED"
    assert calls == []


def test_stage_two_expiry_after_verification(
    monkeypatch,
    stage_two_dependencies,
    stage_two_signing,
):
    connection, prepared, _ = stage_two_dependencies
    calls, _ = stage_two_signing

    times = iter([
        StageOneDatetime(
            2026, 11, 26, 10, 9, 58,
            tzinfo=stage_one_timezone.utc,
        ),
        StageOneDatetime(
            2026, 11, 26, 10, 9, 59,
            tzinfo=stage_one_timezone.utc,
        ),
        StageOneDatetime(
            2026, 11, 26, 10, 10,
            tzinfo=stage_one_timezone.utc,
        ),
    ])

    monkeypatch.setattr(
        stage_one_service,
        "now",
        lambda: next(times),
    )

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._sign_and_verify_corroboration_stage_two(
            context=prepared,
            connection=connection,
        )

    assert exc.value.code == "REQUEST_EXPIRED"
    assert calls == ["sign", "verify"]
    assert connection.in_transaction

# 67E.4G.3: Persistence and rollback regression

import base64 as persistence_base64

from app.corroboration_store import (
    initialize_corroboration_tables,
    get_verified_corroborations,
)


@pytest.fixture
def persistence_context(stage_one_context):
    request, challenge, proof, lifecycle, inputs = (
        stage_one_context
    )

    member_id = "member_dilini"

    context = {
        "submission_id": inputs["submission_id"],
        "received_at": inputs["received_at"],
        "authenticated_user_id": inputs["authenticated_user_id"],
        "authenticated_device_id": inputs["authenticated_device_id"],
        "request_context": stage_one_copy(request),
        "challenge_context": stage_one_copy(challenge),
        "lifecycle": stage_one_copy(lifecycle),
        "member": {
            "memberId": member_id,
            "userId": inputs["authenticated_user_id"],
            "circleId": request["circleId"],
        },
        "response": inputs["response"],
    }

    payload = {
        "version": 1,
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": member_id,
        "deviceId": inputs["authenticated_device_id"],
        "decision": "CORROBORATED",
        "response": inputs["response"],
        "challengeId": challenge["challengeId"],
        "challengeCommitment": challenge["challengeCommitment"],
        "policyVersion": request["policyVersion"],
        "expiresAt": challenge["expiresAt"],
        "signedAt": "2026-11-26T10:06:00Z",
    }

    evidence = {
        "signedPayload": payload,
        "signature": persistence_base64.b64encode(
            bytes(64)
        ).decode("ascii"),
        "corroboratorMemberId": member_id,
        "receivedAt": "2026-11-26T10:06:01Z",
        "verified": True,
    }

    return context, evidence


@pytest.fixture
def persistence_database(
    tmp_path,
    monkeypatch,
    persistence_context,
):
    context, evidence = persistence_context

    path = tmp_path / "acceptance-persistence.db"

    monkeypatch.setattr(
        stage_one_service.database,
        "DATABASE_PATH",
        path,
    )

    monkeypatch.setattr(
        stage_one_service,
        "now",
        lambda: StageOneDatetime(
            2026, 11, 26, 10, 6, 3,
            tzinfo=stage_one_timezone.utc,
        ),
    )

    with stage_one_service.database.transaction() as connection:

        # Minimal test-only foreign-key dependencies.
        connection.execute(
            "CREATE TABLE requests "
            "(requestId TEXT PRIMARY KEY)"
        )

        connection.execute(
            "CREATE TABLE circle_members "
            "(member_id TEXT PRIMARY KEY)"
        )

        connection.execute(
            "CREATE TABLE devices "
            "(id TEXT PRIMARY KEY)"
        )

        connection.execute(
            "INSERT INTO requests VALUES (?)",
            (context["request_context"]["requestId"],),
        )

        connection.execute(
            "INSERT INTO circle_members VALUES (?)",
            (context["member"]["memberId"],),
        )

        connection.execute(
            "INSERT INTO devices VALUES (?)",
            (context["authenticated_device_id"],),
        )

        # Actual Person 4 storage schema.
        initialize_corroboration_tables(connection)

        # Test-only transaction probes, not Person 5 schemas.
        connection.execute(
            "CREATE TABLE policy_transaction_probe "
            "(decision_id TEXT PRIMARY KEY)"
        )

        connection.execute(
            "CREATE TABLE durable_proof_probe "
            "(submission_id TEXT PRIMARY KEY)"
        )

        connection.execute(
            "INSERT INTO durable_proof_probe VALUES (?)",
            (context["submission_id"],),
        )

    return path


def persist_test_evidence(
    context,
    evidence,
    connection,
    policy_decision_id="policy_test_01",
    accepted_at="2026-11-26T10:06:02Z",
):
    return (
        stage_one_service
        ._persist_accepted_corroboration_stage_two(
            context=context,
            verified_evidence=evidence,
            policy_decision_id=policy_decision_id,
            accepted_at=accepted_at,
            connection=connection,
        )
    )


def persistence_counts():
    connection = stage_one_service.database.get_connection()

    try:
        return tuple(
            connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in (
                "corroborations",
                "policy_transaction_probe",
                "durable_proof_probe",
            )
        )
    finally:
        connection.close()


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_persistence_commits_evidence(
    persistence_context,
    persistence_database,
    response,
):
    context, evidence = persistence_context

    context["response"] = response
    evidence["signedPayload"]["response"] = response

    with stage_one_service.database.transaction() as connection:

        connection.execute(
            "INSERT INTO policy_transaction_probe VALUES (?)",
            ("policy_test_01",),
        )

        result = persist_test_evidence(
            context,
            evidence,
            connection,
        )

        assert connection.in_transaction
        assert result["eligible"] is True
        assert result["verified"] is True
        assert result["signedPayload"]["response"] == response
        assert result["policyDecisionId"] == "policy_test_01"

        # Separate connection must not see uncommitted writes.
        assert persistence_counts() == (0, 0, 1)

    assert persistence_counts() == (1, 1, 1)

    stored = get_verified_corroborations(
        context["request_context"]["requestId"]
    )

    assert stored == [result]


@pytest.mark.parametrize(
    "policy_id",
    [None, "", "   ", 123],
)
def test_persistence_invalid_policy_id(
    persistence_context,
    persistence_database,
    policy_id,
):
    context, evidence = persistence_context

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        with stage_one_service.database.transaction() as connection:
            persist_test_evidence(
                context,
                evidence,
                connection,
                policy_decision_id=policy_id,
            )

    assert persistence_counts() == (0, 0, 1)


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", True),
        ("requestId", "wrong_request"),
        ("requestHash", "c" * 64),
        ("requesterId", "wrong_requester"),
        ("expectedSenderId", "wrong_sender"),
        ("corroboratorId", "wrong_member"),
        ("deviceId", "wrong_device"),
        ("decision", "CONFIRMED"),
        ("response", "RAISES_CONCERN"),
        ("challengeId", "wrong_challenge"),
        ("challengeCommitment", "d" * 64),
        ("policyVersion", True),
        ("expiresAt", "2026-11-26T10:11:00Z"),
    ],
)
def test_persistence_payload_binding(
    persistence_context,
    persistence_database,
    field,
    value,
):
    context, evidence = persistence_context
    evidence["signedPayload"][field] = value

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        with stage_one_service.database.transaction() as connection:
            persist_test_evidence(
                context,
                evidence,
                connection,
            )

    assert persistence_counts() == (0, 0, 1)


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("verified", 1),
        ("corroboratorMemberId", "wrong_member"),
        ("signature", ""),
        ("signature", "invalid-base64"),
        ("signature", "YQ=="),
        ("signature", None),
        ("receivedAt", "invalid_timestamp"),
        ("receivedAt", "2026-11-26T10:05:59Z"),
    ],
)
def test_persistence_invalid_evidence(
    persistence_context,
    persistence_database,
    field,
    value,
):
    context, evidence = persistence_context
    evidence[field] = value

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        with stage_one_service.database.transaction() as connection:
            persist_test_evidence(
                context,
                evidence,
                connection,
            )

    assert persistence_counts() == (0, 0, 1)


@pytest.mark.parametrize(
    "accepted_at,code",
    [
        (
            "2026-11-26T10:06:00Z",
            "DEPENDENCY_UNAVAILABLE",
        ),
        (
            "2026-11-26T10:06:04Z",
            "DEPENDENCY_UNAVAILABLE",
        ),
        (
            "2026-11-26T10:10:00Z",
            "REQUEST_EXPIRED",
        ),
        (
            "invalid_timestamp",
            "DEPENDENCY_UNAVAILABLE",
        ),
    ],
)
def test_persistence_acceptance_timestamp(
    persistence_context,
    persistence_database,
    accepted_at,
    code,
):
    context, evidence = persistence_context

    with pytest.raises(
        (
            stage_one_service.CorroborationError,
            stage_one_service.CorroborationDependencyError,
        )
    ) as exc:

        with stage_one_service.database.transaction() as connection:
            persist_test_evidence(
                context,
                evidence,
                connection,
                accepted_at=accepted_at,
            )

    assert exc.value.code == code
    assert persistence_counts() == (0, 0, 1)


def test_persistence_duplicate_member_rollback(
    persistence_context,
    persistence_database,
):
    context, evidence = persistence_context

    with stage_one_service.database.transaction() as connection:
        persist_test_evidence(
            context,
            evidence,
            connection,
        )

    assert persistence_counts() == (1, 0, 1)

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:

        with stage_one_service.database.transaction() as connection:

            connection.execute(
                "INSERT INTO policy_transaction_probe VALUES (?)",
                ("policy_test_02",),
            )

            persist_test_evidence(
                context,
                evidence,
                connection,
                policy_decision_id="policy_test_02",
            )

    assert exc.value.code == "DUPLICATE_MEMBER"
    assert persistence_counts() == (1, 0, 1)


def test_persistence_database_failure_rollback(
    persistence_context,
    persistence_database,
):
    context, evidence = persistence_context

    # Force an actual foreign-key failure during evidence insertion.
    with stage_one_service.database.transaction() as connection:
        connection.execute("DELETE FROM devices")

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        with stage_one_service.database.transaction() as connection:

            connection.execute(
                "INSERT INTO policy_transaction_probe VALUES (?)",
                ("policy_test_01",),
            )

            persist_test_evidence(
                context,
                evidence,
                connection,
            )

    assert persistence_counts() == (0, 0, 1)


def test_persistence_failure_after_insert_rollback(
    persistence_context,
    persistence_database,
):
    context, evidence = persistence_context

    with pytest.raises(RuntimeError, match="Controlled failure"):

        with stage_one_service.database.transaction() as connection:

            connection.execute(
                "INSERT INTO policy_transaction_probe VALUES (?)",
                ("policy_test_01",),
            )

            persist_test_evidence(
                context,
                evidence,
                connection,
            )

            assert connection.execute(
                "SELECT COUNT(*) FROM corroborations"
            ).fetchone()[0] == 1

            raise RuntimeError("Controlled failure")

    assert persistence_counts() == (0, 0, 1)


@pytest.mark.parametrize(
    "after_insert",
    [False, True],
)
def test_persistence_expiry_rollback(
    monkeypatch,
    persistence_context,
    persistence_database,
    after_insert,
):
    context, evidence = persistence_context

    valid_time = StageOneDatetime(
        2026, 11, 26, 10, 6, 3,
        tzinfo=stage_one_timezone.utc,
    )

    expired_time = StageOneDatetime(
        2026, 11, 26, 10, 10,
        tzinfo=stage_one_timezone.utc,
    )

    times = iter(
        [valid_time, expired_time]
        if after_insert
        else [expired_time]
    )

    monkeypatch.setattr(
        stage_one_service,
        "now",
        lambda: next(times),
    )

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:

        with stage_one_service.database.transaction() as connection:

            connection.execute(
                "INSERT INTO policy_transaction_probe VALUES (?)",
                ("policy_test_01",),
            )

            persist_test_evidence(
                context,
                evidence,
                connection,
            )

    assert exc.value.code == "REQUEST_EXPIRED"
    assert persistence_counts() == (0, 0, 1)


@pytest.mark.parametrize(
    "mode",
    ["inactive", "read_only"],
)
def test_persistence_invalid_transaction(
    persistence_context,
    persistence_database,
    mode,
):
    context, evidence = persistence_context

    connection = stage_one_service.database.get_connection()

    try:
        if mode == "read_only":
            connection.execute("PRAGMA query_only = ON")
            connection.execute("BEGIN")

        with pytest.raises(RuntimeError):
            persist_test_evidence(
                context,
                evidence,
                connection,
            )

    finally:
        if connection.in_transaction:
            connection.rollback()
        connection.close()

    assert persistence_counts() == (0, 0, 1)

# 67E.5G: Accepted submission retry regression

from app.corroboration_store import (
    get_corroboration_by_policy_decision_id,
)


@pytest.fixture
def accepted_retry(
    persistence_context,
    persistence_database,
    stage_one_context,
    monkeypatch,
):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )
    from shared.signatures import sign_with_test_key

    context, evidence = persistence_context

    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    evidence["signature"] = sign_with_test_key(
        evidence["signedPayload"],
        private_key,
    )

    def original_public_key(*, device_id, connection):
        assert connection.in_transaction
        assert device_id == context["authenticated_device_id"]
        return public_key

    monkeypatch.setattr(
        stage_one_service,
        "get_device_public_key",
        original_public_key,
    )
    _, _, proof, _, _ = stage_one_context

    with stage_one_service.database.transaction() as connection:

        connection.execute(
            "INSERT INTO policy_transaction_probe VALUES (?)",
            ("policy_test_01",),
        )

        accepted = persist_test_evidence(
            context,
            evidence,
            connection,
        )

    inputs = {
        "submission_id": context["submission_id"],
        "received_at": context["received_at"],
        "authenticated_user_id": context["authenticated_user_id"],
        "authenticated_device_id": context["authenticated_device_id"],
        "request_id": context["request_context"]["requestId"],
        "response": context["response"],
        "proof": proof,
        "policy_decision_id": "policy_test_01",
        "original_received_at": context["received_at"],
        "original_accepted_at": accepted["acceptedAt"],
        "original_member_id": context["member"]["memberId"],
        "original_user_id": context["authenticated_user_id"],
        "original_device_id": context["authenticated_device_id"],
        "original_response": context["response"],
        "original_request_context": stage_one_copy(
            context["request_context"]
        ),
        "original_challenge_context": stage_one_copy(
            context["challenge_context"]
        ),
    }

    expected = (
        stage_one_service
        ._build_corroboration_acceptance_result(
            submission_id=context["submission_id"],
            accepted_evidence=accepted,
        )
    )

    return inputs, expected


def execute_test_retry(inputs):
    connection = stage_one_service.database.get_connection()

    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("BEGIN")

        result = (
            stage_one_service
            ._build_corroboration_retry_result(
                **inputs,
                connection=connection,
            )
        )

        assert connection.in_transaction

        return result

    finally:
        if connection.in_transaction:
            connection.rollback()
        connection.close()


def test_retry_storage_lookup(accepted_retry):
    _, expected = accepted_retry

    result = get_corroboration_by_policy_decision_id(
        "policy_test_01"
    )

    assert result == expected["evidence"]
    assert persistence_counts() == (1, 1, 1)


def test_retry_storage_missing(accepted_retry):
    assert get_corroboration_by_policy_decision_id(
        "missing_policy"
    ) is None


@pytest.mark.parametrize(
    "policy_id",
    [None, "", "   ", 123],
)
def test_retry_storage_invalid_identifier(
    accepted_retry,
    policy_id,
):
    with pytest.raises(ValueError):
        get_corroboration_by_policy_decision_id(
            policy_id
        )


def test_retry_storage_caller_connection(accepted_retry):
    _, expected = accepted_retry

    connection = stage_one_service.database.get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        result = get_corroboration_by_policy_decision_id(
            "policy_test_01",
            connection=connection,
        )

        assert result == expected["evidence"]
        assert connection.in_transaction

        connection.rollback()

        assert connection.execute(
            "SELECT 1"
        ).fetchone()[0] == 1

    finally:
        connection.close()


@pytest.mark.parametrize(
    "column,value",
    [
        ("request_id", "wrong_request"),
        ("corroborator_member_id", "wrong_member"),
        ("device_id", "wrong_device"),
        ("signed_payload_json", "invalid-json"),
        ("signed_payload_json", "[]"),
    ],
)
def test_retry_storage_corrupted_record(
    accepted_retry,
    column,
    value,
):
    connection = stage_one_service.database.get_connection()

    try:
        # Deliberately corrupt only the isolated test database.
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            f"UPDATE corroborations SET {column} = ?",
            (value,),
        )

        with pytest.raises(ValueError):
            get_corroboration_by_policy_decision_id(
                "policy_test_01",
                connection=connection,
            )

        assert connection.in_transaction

    finally:
        connection.rollback()
        connection.close()


def test_retry_storage_database_failure(accepted_retry):
    with stage_one_service.database.transaction() as connection:
        connection.execute("DROP TABLE corroborations")

    with pytest.raises(stage_one_sqlite.OperationalError):
        get_corroboration_by_policy_decision_id(
            "policy_test_01"
        )


def test_retry_returns_original_acceptance(accepted_retry):
    inputs, expected = accepted_retry

    result = execute_test_retry(inputs)

    assert result == expected
    assert persistence_counts() == (1, 1, 1)


def test_retry_repeated_result_is_stable(accepted_retry):
    inputs, expected = accepted_retry

    for _ in range(3):
        assert execute_test_retry(inputs) == expected

    assert persistence_counts() == (1, 1, 1)


def test_retry_after_expiry(
    monkeypatch,
    accepted_retry,
):
    inputs, expected = accepted_retry

    monkeypatch.setattr(
        stage_one_service,
        "now",
        lambda: StageOneDatetime(
            2026, 11, 27, 12, 0,
            tzinfo=stage_one_timezone.utc,
        ),
    )

    assert execute_test_retry(inputs) == expected
    assert persistence_counts() == (1, 1, 1)


def test_retry_does_not_repeat_acceptance(
    monkeypatch,
    accepted_retry,
):
    inputs, expected = accepted_retry

    def forbidden(*args, **kwargs):
        pytest.fail(
            "Historical retry repeated acceptance processing"
        )

    for name in (
        "require_corroboration_available",
        "require_eligible_corroborator",
        "sign_validated_corroboration",
        "verify_corroboration_submission",
        "save_accepted_corroboration",
        "_require_corroboration_acceptance_deadline",
        "now",
    ):
        monkeypatch.setattr(
            stage_one_service,
            name,
            forbidden,
        )

    assert execute_test_retry(inputs) == expected
    assert persistence_counts() == (1, 1, 1)


def test_retry_result_is_independent(accepted_retry):
    inputs, expected = accepted_retry

    first = execute_test_retry(inputs)

    first["evidence"]["signedPayload"]["response"] = (
        "RAISES_CONCERN"
    )

    second = execute_test_retry(inputs)

    assert second == expected
    assert persistence_counts() == (1, 1, 1)


@pytest.mark.parametrize(
    "field,value,code",
    [
        (
            "authenticated_user_id",
            "wrong_user",
            "ACCESS_DENIED",
        ),
        (
            "authenticated_device_id",
            "wrong_device",
            "ACCESS_DENIED",
        ),
        (
            "received_at",
            StageOneDatetime(
                2026, 11, 26, 10, 6, 1,
                tzinfo=stage_one_timezone.utc,
            ),
            "INVALID_REQUEST",
        ),
        (
            "request_id",
            "wrong_request",
            "INVALID_REQUEST",
        ),
        (
            "response",
            "RAISES_CONCERN",
            "INVALID_REQUEST",
        ),
    ],
)
def test_retry_conflicting_submission(
    accepted_retry,
    field,
    value,
    code,
):
    inputs, _ = accepted_retry

    inputs[field] = value

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        execute_test_retry(inputs)

    assert exc.value.code == code
    assert persistence_counts() == (1, 1, 1)


@pytest.mark.parametrize(
    "field,value",
    [
        ("action", "CANCEL_REQUEST"),
        ("circle_id", "wrong_circle"),
        ("request_id", "wrong_request"),
        ("request_hash", "c" * 64),
        ("challenge_id", "wrong_challenge"),
        ("challenge_commitment", "d" * 64),
        ("policy_version", 2),
    ],
)
def test_retry_conflicting_proof_context(
    accepted_retry,
    field,
    value,
):
    inputs, _ = accepted_retry

    setattr(inputs["proof"], field, value)

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        execute_test_retry(inputs)

    assert exc.value.code == "PROOF_WRONG_CONTEXT"
    assert persistence_counts() == (1, 1, 1)


def test_retry_missing_accepted_evidence(accepted_retry):
    inputs, _ = accepted_retry

    inputs["policy_decision_id"] = "missing_policy"

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        execute_test_retry(inputs)

    assert persistence_counts() == (1, 1, 1)


@pytest.mark.parametrize(
    "field,value",
    [
        ("original_member_id", "wrong_member"),
        (
            "original_accepted_at",
            "2026-11-26T10:06:03Z",
        ),
        ("original_response", "invalid_response"),
        ("original_received_at", "invalid_timestamp"),
        ("original_user_id", ""),
        ("original_device_id", ""),
    ],
)
def test_retry_invalid_original_acceptance(
    accepted_retry,
    field,
    value,
):
    inputs, _ = accepted_retry

    inputs[field] = value

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        execute_test_retry(inputs)

    assert persistence_counts() == (1, 1, 1)


@pytest.mark.parametrize(
    "column,value",
    [
        ("signature", "invalid-base64"),
        ("signature", "YQ=="),
        ("received_at", "2026-11-26T10:05:59Z"),
        ("accepted_at", "2026-11-26T10:06:03Z"),
    ],
)
def test_retry_corrupted_evidence(
    accepted_retry,
    column,
    value,
):
    inputs, _ = accepted_retry

    with stage_one_service.database.transaction() as connection:
        connection.execute(
            f"UPDATE corroborations SET {column} = ?",
            (value,),
        )

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        execute_test_retry(inputs)

    assert persistence_counts() == (1, 1, 1)


def test_retry_retrieval_dependency_failure(
    monkeypatch,
    accepted_retry,
):
    inputs, _ = accepted_retry

    def fail(*args, **kwargs):
        raise stage_one_sqlite.OperationalError(
            "Controlled retrieval failure"
        )

    monkeypatch.setattr(
        stage_one_service,
        "get_corroboration_by_policy_decision_id",
        fail,
    )

    with pytest.raises(
        stage_one_service.CorroborationDependencyError
    ):
        execute_test_retry(inputs)

    assert persistence_counts() == (1, 1, 1)


def test_retry_requires_active_transaction(accepted_retry):
    inputs, _ = accepted_retry

    connection = stage_one_service.database.get_connection()

    try:
        with pytest.raises(RuntimeError):
            stage_one_service._build_corroboration_retry_result(
                **inputs,
                connection=connection,
            )
    finally:
        connection.close()


# 67H: Historical retry integrity hardening

@pytest.fixture
def historical_retry_context():
    request = {
        "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
        "circleId": "circle_test",
        "requestHash": "a" * 64,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "policyVersion": 1,
        "createdAt": "2026-11-26T10:00:00Z",
    }

    challenge = {
        "challengeId": "challenge_test",
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "challengeCommitment": "b" * 64,
        "issuedAt": request["createdAt"],
        "expiresAt": "2026-11-26T10:10:00Z",
    }

    return request, challenge


def validate_historical_retry_context(request, challenge):
    from app import corroboration_service as svc

    return svc._validate_original_retry_context(
        request_context=request,
        challenge_context=challenge,
    )


def test_67h_valid_historical_context(
    historical_retry_context,
):
    validate_historical_retry_context(
        *historical_retry_context
    )


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("invalid", [None, [], "invalid", 1])
def test_67h_malformed_historical_record(
    historical_retry_context,
    side,
    invalid,
):
    from app.corroboration_service import (
        CorroborationDependencyError,
    )

    records = list(historical_retry_context)
    records[side] = invalid

    with pytest.raises(CorroborationDependencyError):
        validate_historical_retry_context(*records)


@pytest.mark.parametrize(
    "side,field",
    [
        (0, "requestId"),
        (0, "circleId"),
        (0, "requestHash"),
        (0, "requesterId"),
        (0, "expectedSenderId"),
        (0, "createdAt"),
        (0, "policyVersion"),
        (1, "challengeId"),
        (1, "requestId"),
        (1, "requestHash"),
        (1, "requesterId"),
        (1, "expectedSenderId"),
        (1, "challengeCommitment"),
        (1, "issuedAt"),
        (1, "expiresAt"),
    ],
)
def test_67h_missing_historical_field(
    historical_retry_context,
    side,
    field,
):
    from app.corroboration_service import (
        CorroborationDependencyError,
    )

    del historical_retry_context[side][field]

    with pytest.raises(CorroborationDependencyError):
        validate_historical_retry_context(
            *historical_retry_context
        )


@pytest.mark.parametrize(
    "version",
    [None, True, 0, -1, "1", 9007199254740992],
)
def test_67h_invalid_historical_policy_version(
    historical_retry_context,
    version,
):
    from app.corroboration_service import (
        CorroborationDependencyError,
    )

    historical_retry_context[0]["policyVersion"] = version

    with pytest.raises(CorroborationDependencyError):
        validate_historical_retry_context(
            *historical_retry_context
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "different_request"),
        ("requestHash", "c" * 64),
        ("requesterId", "different_requester"),
        ("expectedSenderId", "different_sender"),
        ("challengeCommitment", "invalid"),
        ("issuedAt", "2026-11-26T10:01:00Z"),
        ("expiresAt", "2026-11-26T10:00:00Z"),
        ("expiresAt", "2026-11-26T09:59:00Z"),
        ("expiresAt", "invalid"),
    ],
)
def test_67h_inconsistent_historical_challenge(
    historical_retry_context,
    field,
    value,
):
    from app.corroboration_service import (
        CorroborationDependencyError,
    )

    historical_retry_context[1][field] = value

    with pytest.raises(CorroborationDependencyError):
        validate_historical_retry_context(
            *historical_retry_context
        )


@pytest.fixture
def historical_evidence_shape():
    return {
        "signedPayload": {},
        "signature": "test_signature",
        "verified": True,
        "eligible": True,
        "receivedAt": "2026-11-26T10:06:01Z",
        "acceptedAt": "2026-11-26T10:06:02Z",
        "policyDecisionId": "policy_test_01",
    }


def test_67h_valid_evidence_shape(
    historical_evidence_shape,
):
    from app.corroboration_service import (
        _validate_original_retry_evidence_shape,
    )

    _validate_original_retry_evidence_shape(
        historical_evidence_shape
    )


@pytest.mark.parametrize(
    "invalid",
    [None, [], {}, "invalid", 1],
)
def test_67h_malformed_evidence(invalid):
    from app.corroboration_service import (
        CorroborationDependencyError,
        _validate_original_retry_evidence_shape,
    )

    with pytest.raises(CorroborationDependencyError):
        _validate_original_retry_evidence_shape(invalid)


@pytest.mark.parametrize(
    "field",
    [
        "signedPayload",
        "signature",
        "verified",
        "eligible",
        "receivedAt",
        "acceptedAt",
        "policyDecisionId",
    ],
)
def test_67h_missing_evidence_field(
    historical_evidence_shape,
    field,
):
    from app.corroboration_service import (
        CorroborationDependencyError,
        _validate_original_retry_evidence_shape,
    )

    del historical_evidence_shape[field]

    with pytest.raises(CorroborationDependencyError):
        _validate_original_retry_evidence_shape(
            historical_evidence_shape
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("signedPayload", None),
        ("signedPayload", []),
        ("signedPayload", "invalid"),
        ("verified", False),
        ("verified", 1),
        ("eligible", False),
        ("eligible", 1),
        ("signature", ""),
        ("signature", None),
        ("receivedAt", 123),
        ("acceptedAt", ""),
        ("policyDecisionId", " "),
        ("unexpected", True),
    ],
)
def test_67h_invalid_evidence_field(
    historical_evidence_shape,
    field,
    value,
):
    from app.corroboration_service import (
        CorroborationDependencyError,
        _validate_original_retry_evidence_shape,
    )

    historical_evidence_shape[field] = value

    with pytest.raises(CorroborationDependencyError):
        _validate_original_retry_evidence_shape(
            historical_evidence_shape
        )


# 77.12E.1: Durable proof regression

from types import SimpleNamespace
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
import app.corroboration_service as p4_service


@pytest.fixture
def durable_proof_case():
    received_at = datetime(
        2026, 11, 26, 10, 6,
        tzinfo=timezone.utc,
    )

    submission_id = (
        "sub_550e8400-e29b-41d4-a716-446655440000"
    )

    proof = SimpleNamespace(
        proof="test-opaque-proof",
    )

    stored = SimpleNamespace(
        submission_id=submission_id,
        proof_ref="proof_test",
        received_at=received_at,
        submitted_proof=proof,
        proof_digest="a" * 64,
        verification_result={"verified": True},
        context_binding={"request_id": "req_test"},
    )

    return {
        "submission_id": submission_id,
        "received_at": received_at,
        "submitted_proof": proof,
        "stored_proof": stored,
    }


def test_7712_valid_stored_proof(durable_proof_case):
    result = (
        p4_service._validate_stored_corroboration_proof(
            **durable_proof_case
        )
    )

    assert result is durable_proof_case["stored_proof"]


@pytest.mark.parametrize(
    "field",
    [
        "submission_id",
        "proof_ref",
        "received_at",
        "submitted_proof",
        "proof_digest",
        "verification_result",
        "context_binding",
    ],
)
def test_7712_missing_stored_proof_field(
    durable_proof_case,
    field,
):
    delattr(
        durable_proof_case["stored_proof"],
        field,
    )

    with pytest.raises(
        p4_service.CorroborationDependencyError
    ):
        p4_service._validate_stored_corroboration_proof(
            **durable_proof_case
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("submission_id", "sub_wrong"),
        ("proof_ref", ""),
        ("proof_ref", None),
        ("proof_digest", "invalid"),
        ("proof_digest", "A" * 64),
        ("proof_digest", None),
        ("verification_result", None),
        ("context_binding", None),
    ],
)
def test_7712_invalid_stored_proof_record(
    durable_proof_case,
    field,
    value,
):
    setattr(
        durable_proof_case["stored_proof"],
        field,
        value,
    )

    with pytest.raises(
        p4_service.CorroborationDependencyError
    ):
        p4_service._validate_stored_corroboration_proof(
            **durable_proof_case
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("received_at", None),
        ("submitted_proof", "different-proof"),
    ],
)
def test_7712_conflicting_proof_reuse(
    durable_proof_case,
    field,
    value,
):
    setattr(
        durable_proof_case["stored_proof"],
        field,
        value,
    )

    with pytest.raises(
        p4_service.CorroborationError
    ) as error:
        p4_service._validate_stored_corroboration_proof(
            **durable_proof_case
        )

    assert error.value.code == "INVALID_REQUEST"


@pytest.fixture
def durable_proof_adapters(durable_proof_case):
    case = durable_proof_case
    stored = case["stored_proof"]

    return {
        "dependencies": {
            "get_proof_by_submission_id": Mock(
                side_effect=[None, stored]
            ),
        },
        "prepared": {
            "submission_id": case["submission_id"],
            "received_at": case["received_at"],
        },
        "submitted_proof": case["submitted_proof"],
        "verify_stage_one": Mock(
            return_value=stored.verification_result
        ),
        "persist_verified_proof": Mock(
            return_value=stored
        ),
        "validate_stored_context": Mock(
            return_value=True
        ),
    }


def test_7712_new_proof_preparation(
    durable_proof_case,
    durable_proof_adapters,
):
    adapters = durable_proof_adapters

    result = (
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )
    )

    assert result is durable_proof_case["stored_proof"]

    adapters["verify_stage_one"].assert_called_once()

    adapters[
        "persist_verified_proof"
    ].assert_called_once_with(
        submission_id=durable_proof_case["submission_id"],
        received_at=durable_proof_case["received_at"],
        submitted_proof=durable_proof_case["submitted_proof"],
        verification_result=result.verification_result,
        prepared=adapters["prepared"],
    )

    assert adapters["dependencies"][
        "get_proof_by_submission_id"
    ].call_count == 2


def test_7712_existing_proof_reused(
    durable_proof_case,
    durable_proof_adapters,
):
    adapters = durable_proof_adapters
    stored = durable_proof_case["stored_proof"]

    adapters["dependencies"][
        "get_proof_by_submission_id"
    ] = Mock(return_value=stored)

    result = (
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )
    )

    assert result is stored

    adapters["verify_stage_one"].assert_not_called()
    adapters["persist_verified_proof"].assert_not_called()


def test_7712_stage_one_failure_prevents_persistence(
    durable_proof_adapters,
):
    adapters = durable_proof_adapters

    adapters["verify_stage_one"].side_effect = (
        p4_service.CorroborationError(
            "PROOF_INVALID",
            "Proof verification failed",
        )
    )

    with pytest.raises(
        p4_service.CorroborationError
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )

    adapters["persist_verified_proof"].assert_not_called()


def test_7712_missing_verification_result(
    durable_proof_adapters,
):
    adapters = durable_proof_adapters

    adapters["verify_stage_one"].return_value = None

    with pytest.raises(
        p4_service.CorroborationDependencyError
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )

    adapters["persist_verified_proof"].assert_not_called()


def test_7712_proof_persistence_failure(
    durable_proof_adapters,
):
    adapters = durable_proof_adapters

    adapters["persist_verified_proof"].side_effect = (
        RuntimeError("Proof storage unavailable")
    )

    with pytest.raises(
        RuntimeError,
        match="Proof storage unavailable",
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )


def test_7712_proof_not_durably_retrievable(
    durable_proof_adapters,
):
    adapters = durable_proof_adapters

    adapters["dependencies"][
        "get_proof_by_submission_id"
    ] = Mock(return_value=None)

    with pytest.raises(
        p4_service.CorroborationDependencyError,
        match="not independently retrievable",
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )


@pytest.mark.parametrize(
    "context_result",
    [False, None, 1, "true"],
)
def test_7712_invalid_stored_context(
    durable_proof_adapters,
    context_result,
):
    adapters = durable_proof_adapters

    adapters[
        "validate_stored_context"
    ].return_value = context_result

    with pytest.raises(
        p4_service.CorroborationDependencyError
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("proof_ref", "proof_different"),
        ("proof_digest", "b" * 64),
        ("context_binding", {"request_id": "wrong"}),
        ("verification_result", {"verified": False}),
    ],
)
def test_7712_inconsistent_durable_proof(
    durable_proof_case,
    durable_proof_adapters,
    field,
    value,
):
    adapters = durable_proof_adapters

    changed = SimpleNamespace(
        **vars(durable_proof_case["stored_proof"])
    )

    setattr(changed, field, value)

    adapters["dependencies"][
        "get_proof_by_submission_id"
    ] = Mock(side_effect=[None, changed])

    with pytest.raises(
        p4_service.CorroborationDependencyError,
        match="identity is inconsistent",
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )



# 77.12E.2-E.3: Acceptance orchestration regression

import sqlite3


@pytest.fixture
def orchestration_case(
    tmp_path,
    monkeypatch,
    durable_proof_case,
):
    db_path = tmp_path / "orchestration.sqlite3"

    def connect():
        connection = sqlite3.connect(db_path)
        connection.row_factory = sqlite3.Row
        return connection

    connection = connect()

    try:
        connection.executescript("""
            CREATE TABLE proof_probe (
                submission_id TEXT PRIMARY KEY
            );

            CREATE TABLE policy_probe (
                decision_id TEXT PRIMARY KEY
            );

            CREATE TABLE evidence_probe (
                decision_id TEXT PRIMARY KEY,
                FOREIGN KEY (decision_id)
                    REFERENCES policy_probe(decision_id)
            );
        """)
        connection.commit()
    finally:
        connection.close()

    def connect_with_foreign_keys():
        connection = connect()
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    monkeypatch.setattr(
        p4_service.database,
        "get_connection",
        connect_with_foreign_keys,
    )

    case = durable_proof_case
    stored = case["stored_proof"]
    events = []

    inputs = {
        "submission_id": case["submission_id"],
        "received_at": case["received_at"],
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
        "request_id":
            "req_550e8400-e29b-41d4-a716-446655440000",
        "response": "SUPPORTS_REQUEST",
        "proof": case["submitted_proof"],
    }

    prepared = {
        "submission_id": inputs["submission_id"],
        "received_at": inputs["received_at"],
        "authenticated_user_id":
            inputs["authenticated_user_id"],
        "authenticated_device_id":
            inputs["authenticated_device_id"],
        "response": inputs["response"],
        "challenge_context": {
            "expiresAt": "2026-11-26T10:10:00Z",
        },
    }

    expected_result = {
        "success": True,
        "submissionId": inputs["submission_id"],
        "requestId": inputs["request_id"],
        "decision": "CORROBORATED",
        "response": inputs["response"],
        "evidence": {
            "policyDecisionId": "policy_test",
        },
    }

    def read_counts():
        connection = connect()

        try:
            return tuple(
                connection.execute(
                    "SELECT COUNT(*) FROM " + table
                ).fetchone()[0]
                for table in (
                    "proof_probe",
                    "policy_probe",
                    "evidence_probe",
                )
            )
        finally:
            connection.close()

    def lookup_proof(submission_id):
        connection = connect()

        try:
            row = connection.execute(
                """
                SELECT submission_id
                FROM proof_probe
                WHERE submission_id = ?
                """,
                (submission_id,),
            ).fetchone()

            return stored if row is not None else None

        finally:
            connection.close()

    def persist_proof(**kwargs):
        events.append("persist_proof")

        assert kwargs["submission_id"] == inputs["submission_id"]
        assert kwargs["received_at"] == inputs["received_at"]
        assert kwargs["submitted_proof"] is inputs["proof"]

        connection = connect()

        try:
            connection.execute(
                "INSERT INTO proof_probe VALUES (?)",
                (kwargs["submission_id"],),
            )
            connection.commit()
        finally:
            connection.close()

        return stored

    def stage_two(**kwargs):
        events.append("stage_two")

        assert kwargs["connection"].in_transaction
        assert kwargs["require_preverified_proof"] is True
        assert kwargs["stored_proof"] is stored

        # Proof must already be independently committed.
        assert read_counts() == (1, 0, 0)

        return {"eligible": True}

    def persist_policy(**kwargs):
        events.append("persist_policy")

        connection = kwargs["connection"]

        assert connection.in_transaction
        assert kwargs["stored_proof"] is stored
        assert kwargs["eligibility"]["eligible"] is True

        connection.execute(
            "INSERT INTO policy_probe VALUES (?)",
            ("policy_test",),
        )

        return "policy_test"

    def persist_evidence(**kwargs):
        events.append("persist_evidence")

        connection = kwargs["connection"]

        assert connection.in_transaction
        assert kwargs["policy_decision_id"] == "policy_test"

        row = connection.execute(
            """
            SELECT decision_id
            FROM policy_probe
            WHERE decision_id = ?
            """,
            ("policy_test",),
        ).fetchone()

        assert row is not None

        connection.execute(
            "INSERT INTO evidence_probe VALUES (?)",
            ("policy_test",),
        )

        return expected_result["evidence"]

    def deadline(**kwargs):
        assert kwargs["connection"].in_transaction
        return "2026-11-26T10:06:01Z"

    prepare_mock = Mock(return_value=prepared)
    revalidate_mock = Mock(return_value=prepared)
    sign_mock = Mock(return_value={"verified": True})
    evidence_mock = Mock(side_effect=persist_evidence)
    deadline_mock = Mock(side_effect=deadline)

    monkeypatch.setattr(
        p4_service,
        "_prepare_corroboration_stage_one",
        prepare_mock,
    )

    monkeypatch.setattr(
        p4_service,
        "_revalidate_corroboration_stage_two",
        revalidate_mock,
    )

    monkeypatch.setattr(
        p4_service,
        "_sign_and_verify_corroboration_stage_two",
        sign_mock,
    )

    monkeypatch.setattr(
        p4_service,
        "_persist_accepted_corroboration_stage_two",
        evidence_mock,
    )

    monkeypatch.setattr(
        p4_service,
        "_require_corroboration_acceptance_deadline",
        deadline_mock,
    )

    monkeypatch.setattr(
        p4_service,
        "_build_corroboration_acceptance_result",
        Mock(return_value=expected_result),
    )

    arguments = {
        **inputs,
        "dependencies": {
            "get_proof_by_submission_id": lookup_proof,
        },
        "verify_stage_one": Mock(
            return_value=stored.verification_result
        ),
        "persist_verified_proof": Mock(
            side_effect=persist_proof
        ),
        "validate_stored_context": Mock(
            return_value=True
        ),
        "verify_stage_two": Mock(
            side_effect=stage_two
        ),
        "persist_policy_acceptance": Mock(
            side_effect=persist_policy
        ),
        "resolve_accepted_retry": Mock(
            return_value=None
        ),
    }

    return {
        "arguments": arguments,
        "expected_result": expected_result,
        "read_counts": read_counts,
        "events": events,
        "prepare": prepare_mock,
        "revalidate": revalidate_mock,
        "sign": sign_mock,
        "evidence": evidence_mock,
        "deadline": deadline_mock,
    }


def test_7712_atomic_acceptance_success(orchestration_case):
    case = orchestration_case

    result = p4_service._execute_corroboration_acceptance(
        **case["arguments"]
    )

    assert result == case["expected_result"]
    assert case["read_counts"]() == (1, 1, 1)

    assert case["events"] == [
        "persist_proof",
        "stage_two",
        "persist_policy",
        "persist_evidence",
    ]

    assert case["arguments"][
        "resolve_accepted_retry"
    ].call_count == 2

    case["sign"].assert_called_once()


@pytest.mark.parametrize(
    "failure_stage",
    [
        "stage_two",
        "sign",
        "policy",
        "evidence",
        "final_deadline",
    ],
)
def test_7712_acceptance_rollback_preserves_proof(
    orchestration_case,
    failure_stage,
):
    case = orchestration_case
    arguments = case["arguments"]

    failure = p4_service.CorroborationError(
        "REQUEST_EXPIRED",
        "Acceptance interrupted",
    )

    if failure_stage == "stage_two":
        arguments["verify_stage_two"].side_effect = failure

    elif failure_stage == "sign":
        case["sign"].side_effect = failure

    elif failure_stage == "policy":
        original = arguments[
            "persist_policy_acceptance"
        ].side_effect

        def fail_after_policy(**kwargs):
            original(**kwargs)
            raise failure

        arguments[
            "persist_policy_acceptance"
        ].side_effect = fail_after_policy

    elif failure_stage == "evidence":
        original = case["evidence"].side_effect

        def fail_after_evidence(**kwargs):
            original(**kwargs)
            raise failure

        case["evidence"].side_effect = fail_after_evidence

    else:
        case["deadline"].side_effect = [
            "2026-11-26T10:06:01Z",
            failure,
        ]

    with pytest.raises(
        p4_service.CorroborationError
    ) as error:
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    assert error.value.code == "REQUEST_EXPIRED"

    # Durable proof survives. Acceptance records do not.
    assert case["read_counts"]() == (1, 0, 0)


def test_7712_existing_acceptance_bypasses_new_work(
    orchestration_case,
):
    case = orchestration_case
    arguments = case["arguments"]

    arguments[
        "resolve_accepted_retry"
    ].return_value = case["expected_result"]

    result = p4_service._execute_corroboration_acceptance(
        **arguments
    )

    assert result == case["expected_result"]
    assert result is not case["expected_result"]

    case["prepare"].assert_not_called()
    case["sign"].assert_not_called()

    arguments["verify_stage_one"].assert_not_called()
    arguments["persist_verified_proof"].assert_not_called()
    arguments["verify_stage_two"].assert_not_called()
    arguments["persist_policy_acceptance"].assert_not_called()

    assert case["read_counts"]() == (0, 0, 0)


def test_7712_transactional_retry_recheck(
    orchestration_case,
):
    case = orchestration_case
    arguments = case["arguments"]

    arguments[
        "resolve_accepted_retry"
    ].side_effect = [
        None,
        case["expected_result"],
    ]

    result = p4_service._execute_corroboration_acceptance(
        **arguments
    )

    assert result == case["expected_result"]

    case["revalidate"].assert_not_called()
    case["sign"].assert_not_called()

    arguments["verify_stage_two"].assert_not_called()
    arguments["persist_policy_acceptance"].assert_not_called()

    assert case["read_counts"]() == (1, 0, 0)


def test_7712_retry_lookup_failure_is_not_missing(
    orchestration_case,
):
    case = orchestration_case
    arguments = case["arguments"]

    arguments[
        "resolve_accepted_retry"
    ].side_effect = sqlite3.OperationalError(
        "Accepted policy lookup unavailable"
    )

    with pytest.raises(sqlite3.OperationalError):
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    case["prepare"].assert_not_called()
    arguments["persist_verified_proof"].assert_not_called()

    assert case["read_counts"]() == (0, 0, 0)


def test_7712_retry_preserves_original_submission(
    orchestration_case,
):
    case = orchestration_case
    arguments = case["arguments"]

    p4_service._execute_corroboration_acceptance(
        **arguments
    )

    calls = arguments[
        "resolve_accepted_retry"
    ].call_args_list

    assert len(calls) == 2

    for call in calls:
        for field in (
            "submission_id",
            "received_at",
            "authenticated_user_id",
            "authenticated_device_id",
            "request_id",
            "response",
            "proof",
        ):
            assert call.kwargs[field] == arguments[field]


def test_7712_retry_after_rollback_reuses_proof(
    orchestration_case,
):
    case = orchestration_case
    arguments = case["arguments"]

    original = arguments["verify_stage_two"].side_effect

    arguments["verify_stage_two"].side_effect = (
        p4_service.CorroborationError(
            "ACCESS_DENIED",
            "Acceptance refused",
        )
    )

    with pytest.raises(
        p4_service.CorroborationError
    ):
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    assert case["read_counts"]() == (1, 0, 0)

    arguments["verify_stage_two"].side_effect = original

    result = p4_service._execute_corroboration_acceptance(
        **arguments
    )

    assert result == case["expected_result"]
    assert case["read_counts"]() == (1, 1, 1)

    arguments["verify_stage_one"].assert_called_once()
    arguments["persist_verified_proof"].assert_called_once()


def test_7712_missing_stage_two_result_rolls_back(
    orchestration_case,
):
    case = orchestration_case
    arguments = case["arguments"]

    arguments["verify_stage_two"].side_effect = None
    arguments["verify_stage_two"].return_value = None

    with pytest.raises(
        p4_service.CorroborationDependencyError
    ):
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    case["sign"].assert_not_called()

    assert case["read_counts"]() == (1, 0, 0)



# 77.13A: Cancellation HTTP regression

@pytest.mark.parametrize(
    "code,expected_status",
    [
        ("REQUEST_CANCELLED", 409),
        ("DECISION_ALREADY_ACCEPTED", 409),
        ("DUPLICATE_MEMBER", 409),
        ("CORROBORATION_LOCKED", 409),
        ("REQUEST_EXPIRED", 410),
        ("ACCESS_DENIED", 403),
        ("PROOF_INVALID", 403),
        ("PROOF_WRONG_CONTEXT", 403),
        ("VERIFIER_UNAVAILABLE", 503),
        ("INTEGRATION_PENDING", 503),
    ],
)
def test_7713_corroboration_http_error_mapping(
    code,
    expected_status,
):
    from api.error_handlers import convert_service_error

    error = p4_service.CorroborationError(
        code,
        "Test corroboration refusal",
    )

    result = convert_service_error(error)

    assert result.status_code == expected_status
    assert result.detail["code"] == code


def test_7713_dependency_error_http_mapping():
    from api.error_handlers import convert_service_error

    error = p4_service.CorroborationDependencyError(
        "Authoritative dependency unavailable"
    )

    result = convert_service_error(error)

    assert result.status_code == 503
    assert result.detail["code"] == "DEPENDENCY_UNAVAILABLE"




# 77.14A-C: Acceptance integrity safeguards

@pytest.mark.parametrize(
    "verification",
    [
        False,
        True,
        {},
        {"verified": False},
        {"verified": 1},
        {"status": "REJECTED"},
        {"status": "UNAVAILABLE"},
        {"status": "UNKNOWN"},
    ],
)
def test_7714_unsuccessful_stage_one_refused(
    durable_proof_adapters,
    verification,
):
    adapters = durable_proof_adapters

    adapters["verify_stage_one"].return_value = verification

    with pytest.raises(
        p4_service.CorroborationDependencyError,
        match="successful proof verification",
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )

    adapters["persist_verified_proof"].assert_not_called()


@pytest.mark.parametrize(
    "verification",
    [
        {"verified": False},
        {"status": "REJECTED"},
        {"status": "UNAVAILABLE"},
    ],
)
def test_7714_unsuccessful_stored_proof_refused(
    durable_proof_case,
    durable_proof_adapters,
    verification,
):
    stored = durable_proof_case["stored_proof"]
    stored.verification_result = verification

    adapters = durable_proof_adapters

    adapters["dependencies"][
        "get_proof_by_submission_id"
    ] = Mock(return_value=stored)

    with pytest.raises(
        p4_service.CorroborationDependencyError,
        match="successful proof verification",
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )

    adapters["verify_stage_one"].assert_not_called()
    adapters["persist_verified_proof"].assert_not_called()


def test_7714_verification_substitution_refused(
    durable_proof_case,
    durable_proof_adapters,
):
    original = durable_proof_case["stored_proof"]

    substituted = SimpleNamespace(**vars(original))

    substituted.verification_result = {
        "verified": True,
        "different_result": True,
    }

    adapters = durable_proof_adapters

    adapters["persist_verified_proof"].return_value = substituted

    with pytest.raises(
        p4_service.CorroborationDependencyError,
        match="differs from trusted Stage one result",
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )


def test_7714_verification_mutation_refused(
    durable_proof_case,
    durable_proof_adapters,
):
    stored = durable_proof_case["stored_proof"]

    def mutate_verification(**kwargs):
        kwargs["verification_result"]["modified"] = True
        return stored

    adapters = durable_proof_adapters

    adapters["persist_verified_proof"].side_effect = (
        mutate_verification
    )

    with pytest.raises(
        p4_service.CorroborationDependencyError,
        match="differs from trusted Stage one result",
    ):
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )


@pytest.mark.parametrize(
    "eligibility",
    [
        False,
        True,
        {},
        {"eligible": False},
        {"eligible": 1},
        {"eligible": "true"},
        SimpleNamespace(eligible=False),
    ],
)
def test_7714_unsuccessful_stage_two_refused(
    orchestration_case,
    eligibility,
):
    case = orchestration_case
    arguments = case["arguments"]

    arguments["verify_stage_two"].side_effect = None
    arguments["verify_stage_two"].return_value = eligibility

    with pytest.raises(
        p4_service.CorroborationDependencyError,
        match="successful eligibility",
    ):
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    assert case["read_counts"]() == (1, 0, 0)

    case["sign"].assert_not_called()
    case["evidence"].assert_not_called()

    arguments["persist_policy_acceptance"].assert_not_called()


@pytest.mark.parametrize(
    "verification",
    [
        {"verified": True},
        {"status": "VERIFIED"},
        SimpleNamespace(status="VERIFIED"),
    ],
)
def test_7714_successful_verification_contract(
    verification,
):
    p4_service._require_successful_stage_one_verification(
        verification
    )


@pytest.mark.parametrize(
    "eligibility",
    [
        {"eligible": True},
        SimpleNamespace(eligible=True),
    ],
)
def test_7714_successful_eligibility_contract(
    eligibility,
):
    p4_service._require_successful_stage_two_eligibility(
        eligibility
    )




# 77.14D: Concurrent accepted retry protection

@pytest.mark.parametrize(
    "refusal_code",
    [
        "DUPLICATE_MEMBER",
        "REQUEST_CANCELLED",
        "REQUEST_EXPIRED",
        "DECISION_ALREADY_ACCEPTED",
        "DEVICE_NOT_TRUSTED",
        "MEMBER_NOT_ACTIVE",
    ],
)
def test_7714d_acceptance_committed_during_preliminary_check(
    orchestration_case,
    monkeypatch,
    refusal_code,
):
    case = orchestration_case
    arguments = case["arguments"]

    accepted = {
        "success": True,
        "submissionId": arguments["submission_id"],
        "requestId": arguments["request_id"],
        "decision": "CORROBORATED",
        "response": arguments["response"],
        "evidence": {
            "policyDecisionId": "policy_original",
        },
    }

    resolver = arguments["resolve_accepted_retry"]
    resolver.side_effect = [None, accepted]

    preliminary = Mock(
        side_effect=p4_service.CorroborationError(
            refusal_code,
            "Preliminary refusal",
        )
    )

    monkeypatch.setattr(
        p4_service,
        "_prepare_corroboration_stage_one",
        preliminary,
    )

    result = p4_service._execute_corroboration_acceptance(
        **arguments
    )

    assert result == accepted
    assert result is not accepted
    assert resolver.call_count == 2

    arguments["verify_stage_one"].assert_not_called()
    arguments["persist_verified_proof"].assert_not_called()
    arguments["persist_policy_acceptance"].assert_not_called()

    assert case["read_counts"]() == (0, 0, 0)


@pytest.mark.parametrize(
    "refusal_code",
    [
        "DUPLICATE_MEMBER",
        "REQUEST_CANCELLED",
        "REQUEST_EXPIRED",
        "ACCESS_DENIED",
    ],
)
def test_7714d_original_refusal_preserved_without_acceptance(
    orchestration_case,
    monkeypatch,
    refusal_code,
):
    case = orchestration_case
    arguments = case["arguments"]

    original = p4_service.CorroborationError(
        refusal_code,
        "Original preliminary refusal",
    )

    resolver = arguments["resolve_accepted_retry"]
    resolver.side_effect = [None, None]

    monkeypatch.setattr(
        p4_service,
        "_prepare_corroboration_stage_one",
        Mock(side_effect=original),
    )

    with pytest.raises(
        p4_service.CorroborationError
    ) as captured:
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    assert captured.value is original
    assert captured.value.code == refusal_code
    assert resolver.call_count == 2

    arguments["verify_stage_one"].assert_not_called()
    arguments["persist_policy_acceptance"].assert_not_called()

    assert case["read_counts"]() == (0, 0, 0)


def test_7714d_retry_conflict_is_not_converted_to_success(
    orchestration_case,
    monkeypatch,
):
    case = orchestration_case
    arguments = case["arguments"]

    conflict = p4_service.CorroborationError(
        "INVALID_REQUEST",
        "Conflicting submission identity",
    )

    arguments["resolve_accepted_retry"].side_effect = [
        None,
        conflict,
    ]

    monkeypatch.setattr(
        p4_service,
        "_prepare_corroboration_stage_one",
        Mock(
            side_effect=p4_service.CorroborationError(
                "DUPLICATE_MEMBER",
                "Duplicate member",
            )
        ),
    )

    with pytest.raises(
        p4_service.CorroborationError
    ) as captured:
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    assert captured.value is conflict

    arguments["persist_policy_acceptance"].assert_not_called()

    assert case["read_counts"]() == (0, 0, 0)


def test_7714d_dependency_failure_remains_fail_closed(
    orchestration_case,
    monkeypatch,
):
    case = orchestration_case
    arguments = case["arguments"]

    failure = p4_service.CorroborationDependencyError(
        "Authoritative dependency unavailable"
    )

    arguments["resolve_accepted_retry"].side_effect = [
        None,
        failure,
    ]

    monkeypatch.setattr(
        p4_service,
        "_prepare_corroboration_stage_one",
        Mock(
            side_effect=p4_service.CorroborationError(
                "DUPLICATE_MEMBER",
                "Duplicate member",
            )
        ),
    )

    with pytest.raises(
        p4_service.CorroborationDependencyError
    ) as captured:
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    assert captured.value is failure

    arguments["persist_policy_acceptance"].assert_not_called()

    assert case["read_counts"]() == (0, 0, 0)




# 77.14E-F: Historical acceptance integrity

def test_7714ef_original_signature_valid(accepted_retry):
    inputs, expected = accepted_retry

    assert execute_test_retry(inputs) == expected
    assert persistence_counts() == (1, 1, 1)


def test_7714ef_canonical_but_invalid_signature(
    accepted_retry,
):
    inputs, _ = accepted_retry

    invalid_signature = persistence_base64.b64encode(
        bytes(64)
    ).decode("ascii")

    with stage_one_service.database.transaction() as connection:
        connection.execute(
            "UPDATE corroborations SET signature = ?",
            (invalid_signature,),
        )

    with pytest.raises(
        stage_one_service.CorroborationDependencyError,
        match="signature could not be verified",
    ):
        execute_test_retry(inputs)

    assert persistence_counts() == (1, 1, 1)


def test_7714ef_wrong_public_key(
    accepted_retry,
    monkeypatch,
):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    inputs, _ = accepted_retry

    wrong_key = Ed25519PrivateKey.generate().public_key()

    monkeypatch.setattr(
        stage_one_service,
        "get_device_public_key",
        Mock(return_value=wrong_key),
    )

    with pytest.raises(
        stage_one_service.CorroborationDependencyError,
        match="signature could not be verified",
    ):
        execute_test_retry(inputs)


def test_7714ef_missing_public_key(
    accepted_retry,
    monkeypatch,
):
    inputs, _ = accepted_retry

    monkeypatch.setattr(
        stage_one_service,
        "get_device_public_key",
        Mock(return_value=None),
    )

    with pytest.raises(
        stage_one_service.CorroborationDependencyError,
        match="signature could not be verified",
    ):
        execute_test_retry(inputs)


def test_7714ef_public_key_dependency_failure(
    accepted_retry,
    monkeypatch,
):
    inputs, _ = accepted_retry

    monkeypatch.setattr(
        stage_one_service,
        "get_device_public_key",
        Mock(
            side_effect=stage_one_sqlite.OperationalError(
                "Controlled public key lookup failure"
            )
        ),
    )

    with pytest.raises(
        stage_one_service.CorroborationDependencyError,
        match="signature could not be verified",
    ):
        execute_test_retry(inputs)


@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-11-26T09:59:59Z",
        "2026-11-26T10:06:01Z",
        "2026-11-26T10:10:00Z",
    ],
)
def test_7714ef_invalid_original_submission_time(
    accepted_retry,
    timestamp,
):
    inputs, _ = accepted_retry

    invalid_time = stage_one_service.parse_timestamp(
        timestamp
    )

    inputs["received_at"] = invalid_time
    inputs["original_received_at"] = invalid_time

    with pytest.raises(
        stage_one_service.CorroborationDependencyError,
    ):
        execute_test_retry(inputs)

    assert persistence_counts() == (1, 1, 1)


def test_7714ef_acceptance_at_expiry_refused(
    accepted_retry,
):
    inputs, _ = accepted_retry

    expiry = inputs["original_challenge_context"]["expiresAt"]

    inputs["original_accepted_at"] = expiry

    with stage_one_service.database.transaction() as connection:
        connection.execute(
            "UPDATE corroborations SET accepted_at = ?",
            (expiry,),
        )

    with pytest.raises(
        stage_one_service.CorroborationDependencyError,
    ):
        execute_test_retry(inputs)


def test_7714ef_historical_retry_ignores_current_eligibility(
    accepted_retry,
    monkeypatch,
):
    inputs, expected = accepted_retry

    inputs["original_request_context"]["status"] = "cancelled"
    inputs["original_challenge_context"]["state"] = "cancelled"

    current_eligibility = Mock(
        side_effect=AssertionError(
            "Historical retry must not reapply current eligibility"
        )
    )

    monkeypatch.setattr(
        stage_one_service,
        "require_corroboration_available",
        current_eligibility,
    )

    monkeypatch.setattr(
        stage_one_service,
        "require_eligible_corroborator",
        current_eligibility,
    )

    monkeypatch.setattr(
        stage_one_service,
        "is_device_trusted_now",
        current_eligibility,
    )

    assert execute_test_retry(inputs) == expected

    current_eligibility.assert_not_called()

    assert persistence_counts() == (1, 1, 1)


# 77.15B.1: Historical lookup transaction cleanup

@pytest.mark.parametrize(
    "lookup_result",
    ["accepted", "missing", "dependency_error"],
)
def test_7715b1_initial_retry_rollback_failure_closes_connection(
    orchestration_case,
    monkeypatch,
    lookup_result,
):
    from unittest.mock import Mock
    import sqlite3

    case = orchestration_case
    arguments = case["arguments"]

    connection = Mock()
    connection.in_transaction = True
    connection.rollback.side_effect = sqlite3.OperationalError(
        "Historical lookup rollback failed"
    )

    monkeypatch.setattr(
        p4_service.database,
        "get_connection",
        lambda: connection,
    )

    resolver = arguments["resolve_accepted_retry"]
    resolver.side_effect = None

    if lookup_result == "accepted":
        resolver.return_value = {"success": True}
    elif lookup_result == "missing":
        resolver.return_value = None
    else:
        resolver.side_effect = sqlite3.OperationalError(
            "Historical lookup unavailable"
        )

    with pytest.raises(
        sqlite3.OperationalError,
        match="Historical lookup rollback failed",
    ):
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    connection.rollback.assert_called_once_with()
    connection.close.assert_called_once_with()

    resolver.assert_called_once()
    case["prepare"].assert_not_called()
    arguments["persist_verified_proof"].assert_not_called()
    arguments["persist_policy_acceptance"].assert_not_called()


# 77.15B.2: Nine-field proof response binding

@pytest.mark.parametrize(
    "expected_response,proof_response,expected_code",
    [
        ("SUPPORTS_REQUEST", "SUPPORTS_REQUEST", None),
        ("RAISES_CONCERN", "RAISES_CONCERN", None),
        ("SUPPORTS_REQUEST", "RAISES_CONCERN", "PROOF_WRONG_CONTEXT"),
        ("RAISES_CONCERN", "SUPPORTS_REQUEST", "PROOF_WRONG_CONTEXT"),
        ("SUPPORTS_REQUEST", "", "PROOF_INVALID"),
        ("SUPPORTS_REQUEST", None, "PROOF_INVALID"),
        ("SUPPORTS_REQUEST", True, "PROOF_INVALID"),
        ("SUPPORTS_REQUEST", 1, "PROOF_INVALID"),
        ("SUPPORTS_REQUEST", "UNKNOWN", "PROOF_INVALID"),
        ("SUPPORTS_REQUEST", " SUPPORTS_REQUEST ", "PROOF_INVALID"),
    ],
)
def test_7715b2_proof_response_binding(
    stage_one_context,
    expected_response,
    proof_response,
    expected_code,
):
    request, challenge, proof, _, _ = stage_one_context
    proof.response = proof_response

    arguments = {
        "proof": proof,
        "request_context": request,
        "challenge_context": challenge,
        "expected_response": expected_response,
    }

    if expected_code is None:
        assert (
            stage_one_service._validate_corroboration_proof_context(
                **arguments
            )
            is None
        )
    else:
        with pytest.raises(
            stage_one_service.CorroborationError
        ) as exc:
            stage_one_service._validate_corroboration_proof_context(
                **arguments
            )

        assert exc.value.code == expected_code


def test_7715b2_missing_proof_response(stage_one_context):
    request, challenge, proof, _, _ = stage_one_context
    del proof.response

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._validate_corroboration_proof_context(
            proof=proof,
            request_context=request,
            challenge_context=challenge,
            expected_response="SUPPORTS_REQUEST",
        )

    assert exc.value.code == "PROOF_INVALID"


def test_7715b2_stage_two_response_mismatch(
    stage_one_context,
    stage_two_dependencies,
):
    _, _, proof, _, _ = stage_one_context
    connection, prepared, _ = stage_two_dependencies

    proof.response = "RAISES_CONCERN"

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        stage_one_service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )

    assert exc.value.code == "PROOF_WRONG_CONTEXT"


# 77.15B.2H: Historical and durable proof response integrity

def test_7715b2h_historical_response_conflict(
    accepted_retry,
):
    inputs, _ = accepted_retry

    original_response = inputs["original_response"]

    inputs["proof"].response = (
        "RAISES_CONCERN"
        if original_response == "SUPPORTS_REQUEST"
        else "SUPPORTS_REQUEST"
    )

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        execute_test_retry(inputs)

    assert exc.value.code == "PROOF_WRONG_CONTEXT"
    assert persistence_counts() == (1, 1, 1)


def test_7715b2h_historical_response_missing(
    accepted_retry,
):
    inputs, _ = accepted_retry

    del inputs["proof"].response

    with pytest.raises(
        stage_one_service.CorroborationError
    ) as exc:
        execute_test_retry(inputs)

    assert exc.value.code == "PROOF_INVALID"
    assert persistence_counts() == (1, 1, 1)


def test_7715b2h_durable_response_conflict(
    durable_proof_case,
    durable_proof_adapters,
):
    from copy import deepcopy

    case = durable_proof_case
    adapters = durable_proof_adapters
    stored = case["stored_proof"]

    original_proof = deepcopy(case["submitted_proof"])
    original_proof.response = "SUPPORTS_REQUEST"

    conflicting_proof = deepcopy(original_proof)
    conflicting_proof.response = "RAISES_CONCERN"

    stored.submitted_proof = original_proof

    adapters["submitted_proof"] = conflicting_proof

    adapters["dependencies"][
        "get_proof_by_submission_id"
    ] = Mock(return_value=stored)

    with pytest.raises(
        p4_service.CorroborationError
    ) as exc:
        p4_service._prepare_durable_corroboration_proof(
            **adapters
        )

    assert exc.value.code == "INVALID_REQUEST"

    adapters["verify_stage_one"].assert_not_called()
    adapters["persist_verified_proof"].assert_not_called()

    assert stored.submitted_proof.response == "SUPPORTS_REQUEST"


# 77.15B.3: Lifecycle refusal after durable proof persistence

@pytest.mark.parametrize(
    "refusal_code",
    [
        "REQUEST_CANCELLED",
        "REQUEST_EXPIRED",
        "DUPLICATE_MEMBER",
        "ACCESS_DENIED",
    ],
)
def test_7715b3_lifecycle_refusal_after_durable_proof(
    orchestration_case,
    refusal_code,
):
    case = orchestration_case
    arguments = case["arguments"]

    original_error = p4_service.CorroborationError(
        refusal_code,
        "Transactional lifecycle refusal",
    )

    def refuse_after_proof(**kwargs):
        connection = kwargs["connection"]

        assert connection.in_transaction

        # Proof is already committed independently.
        # No policy acceptance or evidence exists.
        assert case["read_counts"]() == (1, 0, 0)

        raise original_error

    case["revalidate"].side_effect = refuse_after_proof

    with pytest.raises(
        p4_service.CorroborationError
    ) as captured:
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    assert captured.value is original_error
    assert captured.value.code == refusal_code

    # The original proof survives the refusal.
    assert case["read_counts"]() == (1, 0, 0)

    arguments["verify_stage_one"].assert_called_once()
    arguments["persist_verified_proof"].assert_called_once()

    assert arguments["resolve_accepted_retry"].call_count == 2

    case["revalidate"].assert_called_once()

    # No downstream acceptance operation may execute.
    arguments["verify_stage_two"].assert_not_called()
    case["sign"].assert_not_called()
    arguments["persist_policy_acceptance"].assert_not_called()
    case["evidence"].assert_not_called()
    case["deadline"].assert_not_called()

    assert case["events"] == ["persist_proof"]


# 77.15B.3D: Durable proof concurrency and failure isolation

def test_7715b3d_committed_acceptance_during_proof_preparation(
    orchestration_case,
):
    case = orchestration_case
    arguments = case["arguments"]

    original_persist = (
        arguments["persist_verified_proof"].side_effect
    )

    def persist_and_commit_competing_acceptance(**kwargs):
        stored = original_persist(**kwargs)

        assert case["read_counts"]() == (1, 0, 0)

        # Simulate another execution committing acceptance
        # after the proof has been independently persisted.
        with p4_service.database.transaction() as connection:
            connection.execute(
                "INSERT INTO policy_probe VALUES (?)",
                ("policy_test",),
            )
            connection.execute(
                "INSERT INTO evidence_probe VALUES (?)",
                ("policy_test",),
            )

        assert case["read_counts"]() == (1, 1, 1)

        return stored

    def resolve_committed_acceptance(**kwargs):
        connection = kwargs["connection"]

        assert connection.in_transaction

        policy = connection.execute(
            "SELECT decision_id FROM policy_probe"
        ).fetchone()

        evidence = connection.execute(
            "SELECT decision_id FROM evidence_probe"
        ).fetchone()

        if policy is None and evidence is None:
            return None

        assert policy is not None
        assert evidence is not None

        assert policy["decision_id"] == "policy_test"
        assert evidence["decision_id"] == "policy_test"

        return case["expected_result"]

    arguments["persist_verified_proof"].side_effect = (
        persist_and_commit_competing_acceptance
    )

    arguments["resolve_accepted_retry"].side_effect = (
        resolve_committed_acceptance
    )

    result = p4_service._execute_corroboration_acceptance(
        **arguments
    )

    assert result == case["expected_result"]
    assert result is not case["expected_result"]

    assert case["read_counts"]() == (1, 1, 1)

    assert arguments["resolve_accepted_retry"].call_count == 2

    arguments["verify_stage_one"].assert_called_once()
    arguments["persist_verified_proof"].assert_called_once()

    case["revalidate"].assert_not_called()
    case["sign"].assert_not_called()
    case["evidence"].assert_not_called()
    case["deadline"].assert_not_called()

    arguments["verify_stage_two"].assert_not_called()
    arguments["persist_policy_acceptance"].assert_not_called()

    assert case["events"] == ["persist_proof"]


@pytest.mark.parametrize(
    "failure_type",
    [
        "proof_conflict",
        "dependency_failure",
        "database_failure",
    ],
)
def test_7715b3d_durable_preparation_failure_remains_fail_closed(
    orchestration_case,
    monkeypatch,
    failure_type,
):
    case = orchestration_case
    arguments = case["arguments"]

    if failure_type == "proof_conflict":
        failure = p4_service.CorroborationError(
            "INVALID_REQUEST",
            "Conflicting durable proof",
        )
    elif failure_type == "dependency_failure":
        failure = p4_service.CorroborationDependencyError(
            "Trusted proof verification unavailable"
        )
    else:
        failure = sqlite3.OperationalError(
            "Durable proof storage unavailable"
        )

    prepare_durable = Mock(side_effect=failure)

    monkeypatch.setattr(
        p4_service,
        "_prepare_durable_corroboration_proof",
        prepare_durable,
    )

    # A later resolver call would report success.
    # The preparation failure must not be concealed.
    arguments["resolve_accepted_retry"].side_effect = [
        None,
        case["expected_result"],
    ]

    with pytest.raises(type(failure)) as captured:
        p4_service._execute_corroboration_acceptance(
            **arguments
        )

    assert captured.value is failure

    prepare_durable.assert_called_once()
    arguments["resolve_accepted_retry"].assert_called_once()

    case["revalidate"].assert_not_called()
    case["sign"].assert_not_called()
    case["evidence"].assert_not_called()
    case["deadline"].assert_not_called()

    arguments["verify_stage_two"].assert_not_called()
    arguments["persist_policy_acceptance"].assert_not_called()

    assert case["read_counts"]() == (0, 0, 0)
    assert case["events"] == []
