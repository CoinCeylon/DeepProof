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
import app.corroboration_service as corroboration_service


@pytest.fixture
def durable_proof_case(authoritative_durable_proof_case):
    return authoritative_durable_proof_case



@pytest.fixture
def authoritative_durable_proof_case():
    from policy.models.proof import (
        MidnightProofSubmission,
        ProofContextBinding,
        bound_proof_digest,
    )
    from policy.models.policy_models import StoredProofRecord

    received_at = datetime(
        2026, 11, 26, 10, 6,
        tzinfo=timezone.utc,
    )

    submission_id = (
        "sub_550e8400-e29b-41d4-a716-446655440000"
    )

    proof = MidnightProofSubmission(
        proof="test-opaque-proof",
        circle_id="circle_test",
        action="CORROBORATE",
        request_id="req_test",
        request_hash="a" * 64,
        challenge_id="challenge_test",
        challenge_commitment="b" * 64,
        policy_version=1,
        response="SUPPORTS_REQUEST",
    )

    binding = ProofContextBinding(
        circle_id=proof.circle_id,
        action=proof.action,
        request_id=proof.request_id,
        request_hash=proof.request_hash,
        member_id="member_test",
        device_id="device_test",
        challenge_id=proof.challenge_id,
        challenge_commitment=proof.challenge_commitment,
        policy_version=proof.policy_version,
        response=proof.response,
    )

    stored = StoredProofRecord(
        submission_id=submission_id,
        proof_ref="proof_test",
        received_at=received_at,
        proof=proof.proof,
        proof_digest=bound_proof_digest(
            proof.proof, binding
        ),
        verification_status="VERIFIED",
        verification_mode="CONTROLLED_TEST",
        verified_at=received_at,
        context_binding=binding,
    )

    return {
        "submission_id": submission_id,
        "received_at": received_at,
        "submitted_proof": proof,
        "stored_proof": stored,
    }


def test_7712_valid_stored_proof(authoritative_durable_proof_case):
    result = (
        corroboration_service._validate_stored_corroboration_proof(
            **authoritative_durable_proof_case
        )
    )

    assert result is authoritative_durable_proof_case["stored_proof"]


@pytest.mark.parametrize(
    "field",
    [
        "submission_id",
        "proof_ref",
        "received_at",
        "proof",
        "proof_digest",
        "verification_status",
        "context_binding",
    ],
)
def test_7712_missing_stored_proof_field(
    authoritative_durable_proof_case,
    field,
):
    object.__delattr__(
        authoritative_durable_proof_case["stored_proof"],
        field,
    )

    with pytest.raises(
        corroboration_service.CorroborationDependencyError
    ):
        corroboration_service._validate_stored_corroboration_proof(
            **authoritative_durable_proof_case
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
        ("verification_status", None),
        ("context_binding", None),
    ],
)
def test_7712_invalid_stored_proof_record(
    authoritative_durable_proof_case,
    field,
    value,
):
    object.__setattr__(
        authoritative_durable_proof_case["stored_proof"],
        field,
        value,
    )

    with pytest.raises(
        corroboration_service.CorroborationDependencyError
    ):
        corroboration_service._validate_stored_corroboration_proof(
            **authoritative_durable_proof_case
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("received_at", None),
        ("submitted_proof", "different-proof"),
    ],
)
def test_7712_conflicting_proof_reuse(
    authoritative_durable_proof_case,
    field,
    value,
):
    from dataclasses import replace
    from datetime import timedelta

    case = authoritative_durable_proof_case
    original_record = case["stored_proof"]

    if field == "received_at":
        case["received_at"] += timedelta(seconds=1)
    else:
        case["submitted_proof"] = replace(
            case["submitted_proof"], proof=value
        )

    assert case["stored_proof"] is original_record

    with pytest.raises(
        corroboration_service.CorroborationError
    ) as error:
        corroboration_service._validate_stored_corroboration_proof(
            **authoritative_durable_proof_case
        )

    assert error.value.code == "INVALID_REQUEST"



def _controlled_live_verification(stored):
    return SimpleNamespace(
        status=stored.verification_status,
        reason_code=None,
        proof_ref=stored.proof_ref,
        proof_digest=stored.proof_digest,
        verification_mode=stored.verification_mode,
        verified_at=stored.verified_at,
        context_binding=stored.context_binding,
    )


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
            return_value=_controlled_live_verification(stored)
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
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )
    )

    durable, live = result
    assert durable is durable_proof_case["stored_proof"]
    assert live is adapters["verify_stage_one"].return_value

    adapters["verify_stage_one"].assert_called_once()

    adapters[
        "persist_verified_proof"
    ].assert_called_once_with(
        submission_id=durable_proof_case["submission_id"],
        received_at=durable_proof_case["received_at"],
        submitted_proof=durable_proof_case["submitted_proof"],
        verification_result=live,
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
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )
    )

    durable, live = result
    assert durable is stored
    assert live is adapters["verify_stage_one"].return_value
    assert durable.verified_at == stored.verified_at
    assert durable.received_at == stored.received_at

    adapters["verify_stage_one"].assert_called_once()
    adapters["persist_verified_proof"].assert_called_once()


def test_7712_stage_one_failure_prevents_persistence(
    durable_proof_adapters,
):
    adapters = durable_proof_adapters

    adapters["verify_stage_one"].side_effect = (
        corroboration_service.CorroborationError(
            "PROOF_INVALID",
            "Proof verification failed",
        )
    )

    with pytest.raises(
        corroboration_service.CorroborationError
    ):
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )

    adapters["persist_verified_proof"].assert_not_called()


def test_7712_missing_verification_result(
    durable_proof_adapters,
):
    adapters = durable_proof_adapters

    adapters["verify_stage_one"].return_value = None

    with pytest.raises(
        corroboration_service.CorroborationDependencyError
    ):
        corroboration_service._prepare_durable_corroboration_proof(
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
        corroboration_service._prepare_durable_corroboration_proof(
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
        corroboration_service.CorroborationDependencyError,
        match="not independently retrievable",
    ):
        corroboration_service._prepare_durable_corroboration_proof(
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
        corroboration_service.CorroborationDependencyError
    ):
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("proof_ref", "proof_different"),
        ("proof_digest", "b" * 64),
        ("context_binding", {"request_id": "wrong"}),
        ("verification_status", "REJECTED"),
    ],
)
def test_7712_inconsistent_durable_proof(
    durable_proof_case,
    durable_proof_adapters,
    field,
    value,
):
    adapters = durable_proof_adapters

    from copy import deepcopy

    original = durable_proof_case["stored_proof"]
    changed = deepcopy(original)

    assert type(changed) is type(original)
    assert changed is not original

    object.__setattr__(changed, field, value)
    assert getattr(changed, field) != getattr(original, field)

    adapters["dependencies"][
        "get_proof_by_submission_id"
    ] = Mock(side_effect=[None, changed])

    # A valid alternate proof reference must reach the
    # independent durable identity comparison. Invalid
    # authoritative metadata must fail model validation.
    if field == "proof_ref":
        changed.__post_init__()
        expected = "identity is inconsistent"
    else:
        with pytest.raises((ValueError, TypeError, AttributeError)):
            changed.__post_init__()
        expected = None

    with pytest.raises(
        corroboration_service.CorroborationDependencyError,
        match=expected,
    ):
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )


    adapters["persist_verified_proof"].assert_called_once()
    assert adapters["dependencies"]["get_proof_by_submission_id"].call_count == 2
    assert getattr(original, field) != value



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
        corroboration_service.database,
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

        live = kwargs["verification_result"]
        assert live is arguments["verify_stage_one"].return_value
        assert live.proof_ref == stored.proof_ref
        assert live.proof_digest == stored.proof_digest
        assert live.context_binding == stored.context_binding

        connection = connect()

        try:
            connection.execute(
                "INSERT INTO proof_probe VALUES (?) "
                "ON CONFLICT(submission_id) DO NOTHING",
                (kwargs["submission_id"],),
            )
            connection.commit()
        finally:
            connection.close()

        return stored

    def stage_two(**kwargs):
        assert kwargs["live_verification"] is (
            arguments["verify_stage_one"].return_value
        )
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
        corroboration_service,
        "_prepare_corroboration_stage_one",
        prepare_mock,
    )

    monkeypatch.setattr(
        corroboration_service,
        "_revalidate_corroboration_stage_two",
        revalidate_mock,
    )

    monkeypatch.setattr(
        corroboration_service,
        "_sign_and_verify_corroboration_stage_two",
        sign_mock,
    )

    monkeypatch.setattr(
        corroboration_service,
        "_persist_accepted_corroboration_stage_two",
        evidence_mock,
    )

    monkeypatch.setattr(
        corroboration_service,
        "_require_corroboration_acceptance_deadline",
        deadline_mock,
    )

    monkeypatch.setattr(
        corroboration_service,
        "_build_corroboration_acceptance_result",
        Mock(return_value=expected_result),
    )

    arguments = {
        **inputs,
        "dependencies": {
            "get_proof_by_submission_id": lookup_proof,
        },
        "verify_stage_one": Mock(
            return_value=_controlled_live_verification(stored)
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

    result = corroboration_service._execute_corroboration_acceptance(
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

    failure = corroboration_service.CorroborationError(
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
        corroboration_service.CorroborationError
    ) as error:
        corroboration_service._execute_corroboration_acceptance(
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

    result = corroboration_service._execute_corroboration_acceptance(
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

    result = corroboration_service._execute_corroboration_acceptance(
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
        corroboration_service._execute_corroboration_acceptance(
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

    corroboration_service._execute_corroboration_acceptance(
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

    from copy import deepcopy
    from datetime import timedelta

    original = arguments["verify_stage_two"].side_effect
    original_live = arguments["verify_stage_one"].return_value

    arguments["verify_stage_two"].side_effect = (
        corroboration_service.CorroborationError(
            "ACCESS_DENIED",
            "Acceptance refused",
        )
    )

    with pytest.raises(
        corroboration_service.CorroborationError
    ):
        corroboration_service._execute_corroboration_acceptance(
            **arguments
        )

    assert case["read_counts"]() == (1, 0, 0)

    lookup = arguments["dependencies"]["get_proof_by_submission_id"]
    original_durable = lookup(arguments["submission_id"])
    original_snapshot = deepcopy(original_durable)

    fresh_live = deepcopy(original_live)
    fresh_live.verified_at += timedelta(seconds=1)
    assert fresh_live is not original_live

    arguments["verify_stage_one"].return_value = fresh_live
    arguments["verify_stage_two"].side_effect = original

    result = corroboration_service._execute_corroboration_acceptance(
        **arguments
    )

    assert result == case["expected_result"]
    assert case["read_counts"]() == (1, 1, 1)

    assert arguments["verify_stage_one"].call_count == 2
    assert arguments["persist_verified_proof"].call_count == 2

    assert arguments["persist_verified_proof"].call_args.kwargs[
        "verification_result"
    ] is fresh_live

    assert arguments["verify_stage_two"].call_args.kwargs[
        "live_verification"
    ] is fresh_live

    durable = lookup(arguments["submission_id"])
    assert durable is original_durable
    assert durable == original_snapshot
    assert durable.verified_at == original_snapshot.verified_at
    assert durable.received_at == original_snapshot.received_at
    assert durable.verified_at != fresh_live.verified_at


def test_7712_missing_stage_two_result_rolls_back(
    orchestration_case,
):
    case = orchestration_case
    arguments = case["arguments"]

    arguments["verify_stage_two"].side_effect = None
    arguments["verify_stage_two"].return_value = None

    with pytest.raises(
        corroboration_service.CorroborationDependencyError
    ):
        corroboration_service._execute_corroboration_acceptance(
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

    error = corroboration_service.CorroborationError(
        code,
        "Test corroboration refusal",
    )

    result = convert_service_error(error)

    assert result.status_code == expected_status
    assert result.detail["code"] == code


def test_7713_dependency_error_http_mapping():
    from api.error_handlers import convert_service_error

    error = corroboration_service.CorroborationDependencyError(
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
        corroboration_service.CorroborationDependencyError,
        match="successful proof verification",
    ):
        corroboration_service._prepare_durable_corroboration_proof(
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
    status = verification.get("status", "REJECTED")
    object.__setattr__(stored, "verification_status", status)

    assert stored.verification_status != "VERIFIED"

    with pytest.raises((ValueError, TypeError)):
        stored.__post_init__()

    adapters = durable_proof_adapters

    adapters["dependencies"][
        "get_proof_by_submission_id"
    ] = Mock(return_value=stored)

    with pytest.raises(
        corroboration_service.CorroborationDependencyError,
    ):
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )

    adapters["verify_stage_one"].assert_not_called()
    adapters["persist_verified_proof"].assert_not_called()


def test_7714_verification_substitution_refused(
    durable_proof_case,
    durable_proof_adapters,
):
    original = durable_proof_case["stored_proof"]

    from dataclasses import replace

    substituted = replace(
        original,
        proof_ref="proof_substituted",
    )

    assert type(substituted) is type(original)
    substituted.__post_init__()
    assert substituted.proof_ref != original.proof_ref
    assert substituted.proof_digest == original.proof_digest
    assert substituted.context_binding == original.context_binding

    adapters = durable_proof_adapters

    adapters["persist_verified_proof"].return_value = substituted

    with pytest.raises(
        corroboration_service.CorroborationDependencyError,
        match="Live and durable proof mismatch: proof_ref",
    ):
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )


    adapters["verify_stage_one"].assert_called_once()
    adapters["persist_verified_proof"].assert_called_once()
    assert original.proof_ref != substituted.proof_ref


def test_7714_verification_mutation_refused(
    durable_proof_case,
    durable_proof_adapters,
):
    stored = durable_proof_case["stored_proof"]

    def mutate_verification(**kwargs):
        live = kwargs["verification_result"]
        assert live is adapters["verify_stage_one"].return_value
        live.proof_ref = "proof_mutated_after_verification"
        return stored

    adapters = durable_proof_adapters

    adapters["persist_verified_proof"].side_effect = (
        mutate_verification
    )

    with pytest.raises(
        corroboration_service.CorroborationDependencyError,
        match="Live verification mutated during persistence",
    ):
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )


    adapters["verify_stage_one"].assert_called_once()
    adapters["persist_verified_proof"].assert_called_once()
    assert stored.proof_ref != (
        adapters["verify_stage_one"].return_value.proof_ref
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
        corroboration_service.CorroborationDependencyError,
        match="successful eligibility",
    ):
        corroboration_service._execute_corroboration_acceptance(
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
    corroboration_service._require_successful_stage_one_verification(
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
    corroboration_service._require_successful_stage_two_eligibility(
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
        side_effect=corroboration_service.CorroborationError(
            refusal_code,
            "Preliminary refusal",
        )
    )

    monkeypatch.setattr(
        corroboration_service,
        "_prepare_corroboration_stage_one",
        preliminary,
    )

    result = corroboration_service._execute_corroboration_acceptance(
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

    original = corroboration_service.CorroborationError(
        refusal_code,
        "Original preliminary refusal",
    )

    resolver = arguments["resolve_accepted_retry"]
    resolver.side_effect = [None, None]

    monkeypatch.setattr(
        corroboration_service,
        "_prepare_corroboration_stage_one",
        Mock(side_effect=original),
    )

    with pytest.raises(
        corroboration_service.CorroborationError
    ) as captured:
        corroboration_service._execute_corroboration_acceptance(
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

    conflict = corroboration_service.CorroborationError(
        "INVALID_REQUEST",
        "Conflicting submission identity",
    )

    arguments["resolve_accepted_retry"].side_effect = [
        None,
        conflict,
    ]

    monkeypatch.setattr(
        corroboration_service,
        "_prepare_corroboration_stage_one",
        Mock(
            side_effect=corroboration_service.CorroborationError(
                "DUPLICATE_MEMBER",
                "Duplicate member",
            )
        ),
    )

    with pytest.raises(
        corroboration_service.CorroborationError
    ) as captured:
        corroboration_service._execute_corroboration_acceptance(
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

    failure = corroboration_service.CorroborationDependencyError(
        "Authoritative dependency unavailable"
    )

    arguments["resolve_accepted_retry"].side_effect = [
        None,
        failure,
    ]

    monkeypatch.setattr(
        corroboration_service,
        "_prepare_corroboration_stage_one",
        Mock(
            side_effect=corroboration_service.CorroborationError(
                "DUPLICATE_MEMBER",
                "Duplicate member",
            )
        ),
    )

    with pytest.raises(
        corroboration_service.CorroborationDependencyError
    ) as captured:
        corroboration_service._execute_corroboration_acceptance(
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
        corroboration_service.database,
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
        corroboration_service._execute_corroboration_acceptance(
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
    from dataclasses import replace

    case = durable_proof_case
    adapters = durable_proof_adapters
    stored = case["stored_proof"]

    original_proof = case["submitted_proof"]
    assert original_proof.response == "SUPPORTS_REQUEST"
    assert stored.context_binding.response == original_proof.response

    conflicting_proof = replace(
        original_proof,
        response="RAISES_CONCERN",
    )

    assert conflicting_proof.proof == original_proof.proof
    assert conflicting_proof.response != original_proof.response

    adapters["submitted_proof"] = conflicting_proof

    adapters["dependencies"][
        "get_proof_by_submission_id"
    ] = Mock(return_value=stored)

    with pytest.raises(
        corroboration_service.CorroborationError
    ) as exc:
        corroboration_service._prepare_durable_corroboration_proof(
            **adapters
        )

    assert exc.value.code == "INVALID_REQUEST"

    adapters["verify_stage_one"].assert_not_called()
    adapters["persist_verified_proof"].assert_not_called()

    assert stored.context_binding.response == "SUPPORTS_REQUEST"
    assert original_proof.response == "SUPPORTS_REQUEST"
    assert stored.proof == original_proof.proof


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

    original_error = corroboration_service.CorroborationError(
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
        corroboration_service.CorroborationError
    ) as captured:
        corroboration_service._execute_corroboration_acceptance(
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
        with corroboration_service.database.transaction() as connection:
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

    result = corroboration_service._execute_corroboration_acceptance(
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
        failure = corroboration_service.CorroborationError(
            "INVALID_REQUEST",
            "Conflicting durable proof",
        )
    elif failure_type == "dependency_failure":
        failure = corroboration_service.CorroborationDependencyError(
            "Trusted proof verification unavailable"
        )
    else:
        failure = sqlite3.OperationalError(
            "Durable proof storage unavailable"
        )

    prepare_durable = Mock(side_effect=failure)

    monkeypatch.setattr(
        corroboration_service,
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
        corroboration_service._execute_corroboration_acceptance(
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



# 79.8A.3C.6B: Authoritative historical retrieval integration

@pytest.fixture
def authoritative_historical_retry_3c6b(
    accepted_retry,
    monkeypatch,
):
    import base64
    from dataclasses import replace
    from datetime import timedelta

    from policy.models.proof import (
        MidnightProofSubmission,
        ProofContextBinding,
        bound_proof_digest,
    )

    from policy.models.policy_models import (
        StoredProofRecord,
        PolicyDecisionRecord,
    )

    from policy.midnight.context import context_digest
    from policy.midnight.proof_engine import VERIFIER_KEY_SHA256

    from policy.repositories import policy_repository as repository

    service = stage_one_service

    inputs, expected = accepted_retry

    request = inputs["original_request_context"]
    challenge = inputs["original_challenge_context"]

    proof = MidnightProofSubmission(
        proof=base64.b64encode(
            b"synthetic-historical-fixture-not-a-native-proof"
        ).decode("ascii"),
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge["challengeCommitment"],
        policy_version=request["policyVersion"],
        response=inputs["response"],
    )

    binding = ProofContextBinding(
        circle_id=proof.circle_id,
        action=proof.action,
        request_id=proof.request_id,
        request_hash=proof.request_hash,
        member_id=inputs["original_member_id"],
        device_id=inputs["original_device_id"],
        challenge_id=proof.challenge_id,
        challenge_commitment=proof.challenge_commitment,
        policy_version=proof.policy_version,
        response=proof.response,
        context_version=1,
        requester_id=request["requesterId"],
        expected_sender_id=request["expectedSenderId"],
        expires_at=challenge["expiresAt"],
        credential_id="credential_historical_fixture",
        credential_commitment="c" * 64,
        commitment_version=1,
        credential_version=1,
    )

    received = inputs["received_at"]

    accepted = service.parse_timestamp(
        inputs["original_accepted_at"]
    )

    stored = StoredProofRecord(
        submission_id=inputs["submission_id"],
        proof_ref="proof_historical_fixture",
        received_at=received,
        proof=proof.proof,
        proof_digest=bound_proof_digest(
            proof.proof,
            binding,
        ),
        verification_status="VERIFIED",
        verification_mode="REAL_MIDNIGHT",
        verified_at=received,
        context_binding=binding,
        context_digest=context_digest(
            binding.as_context()
        ),
        verifier_key_sha256=VERIFIER_KEY_SHA256,
    )

    decision = PolicyDecisionRecord(
        policy_decision_id=inputs["policy_decision_id"],
        request_id=proof.request_id,
        circle_id=proof.circle_id,
        member_id=binding.member_id,
        device_id=binding.device_id,
        action="CORROBORATE",
        eligible=True,
        reason_code="ELIGIBLE_CORROBORATOR",
        policy_version=proof.policy_version,
        evaluated_at=received,
        received_at=received,
        accepted_at=accepted,
        proof_status="VERIFIED",
        verification_mode=stored.verification_mode,
        proof_ref=stored.proof_ref,
        proof_digest=stored.proof_digest,
        request_hash=proof.request_hash,
        submission_id=stored.submission_id,
        response=proof.response,
    )

    with service.database.transaction() as conn:

        # 3C21E: actual Person 1 historical credential storage.
        # Controlled fixture identity; not a genuine credential proof.
        from app import credential_registry

        credential_registry.initialize_credential_tables(conn)

        conn.execute(
            """
            INSERT INTO member_credentials (
                credential_id,
                member_id,
                credential_commitment,
                commitment_version,
                credential_version,
                status,
                created_at,
                expires_at,
                revoked_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                binding.credential_id,
                binding.member_id,
                binding.credential_commitment,
                binding.commitment_version,
                binding.credential_version,
                "ACTIVE",
                service.format_timestamp(
                    received - timedelta(days=1)
                ),
                service.format_timestamp(
                    accepted + timedelta(days=1)
                ),
                None,
            ),
        )

        assert credential_registry.is_credential_valid_at(
            binding.credential_id,
            received,
            connection=conn,
        ) is True

        assert credential_registry.is_credential_valid_at(
            binding.credential_id,
            accepted,
            connection=conn,
        ) is True

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        repository.init_policy_tables(conn)

        assert repository.save_stored_proof(
            conn,
            stored,
        ) == stored

        repository.insert_policy_decision(
            conn,
            decision,
        )

    def historical_request(*, request_id, connection):
        assert connection.in_transaction
        assert request_id == request["requestId"]
        return dict(request)

    def historical_challenge(*, request_id, connection):
        assert connection.in_transaction
        assert request_id == request["requestId"]
        return dict(challenge)

    def historical_membership(
        *,
        circle_id,
        user_id,
        checked_at,
        connection,
    ):
        assert connection.in_transaction
        assert circle_id == request["circleId"]

        if user_id != inputs["original_user_id"]:
            return None

        return {
            "memberId": binding.member_id,
            "userId": inputs["original_user_id"],
            "circleId": circle_id,
        }

    monkeypatch.setattr(
        service,
        "get_request",
        historical_request,
    )

    monkeypatch.setattr(
        service,
        "get_challenge_for_request",
        historical_challenge,
    )

    monkeypatch.setattr(
        service,
        "get_membership_at",
        historical_membership,
    )

    def forbidden(*args, **kwargs):
        raise AssertionError(
            "Historical retrieval attempted new acceptance"
        )

    monkeypatch.setattr(
        service,
        "_prepare_corroboration_stage_one",
        forbidden,
    )

    monkeypatch.setattr(
        service,
        "require_eligible_corroborator",
        forbidden,
    )

    monkeypatch.setattr(
        service,
        "sign_as_device",
        forbidden,
    )


    # Controlled resolver fixture only.
    # Production historical storage validation is tested separately.
    from app import corroboration_history_store
    from app import clock
    from copy import deepcopy

    signed = service.parse_timestamp(
        expected["evidence"]["signedPayload"]["signedAt"]
    )

    identity_reference = {
        "userId": inputs["original_user_id"],
        "memberId": binding.member_id,
        "circleId": binding.circle_id,
        "deviceId": binding.device_id,
    }

    fixture_history = {
        "signingReference": {
            **identity_reference,
            "observedAt": clock.format_internal_timestamp(signed),
        },
        "acceptanceReference": {
            **identity_reference,
            "observedAt": clock.format_internal_timestamp(accepted),
        },
        "credentialReference": {
            "memberId": binding.member_id,
            "credentialId": binding.credential_id,
            "credentialCommitment": binding.credential_commitment,
            "commitmentVersion": binding.commitment_version,
            "credentialVersion": binding.credential_version,
            "observedAt": clock.format_internal_timestamp(accepted),
        },
    }

    def controlled_history_lookup(
        *,
        policy_decision_id,
        connection,
    ):
        assert connection.in_transaction
        assert policy_decision_id == decision.policy_decision_id
        return deepcopy(fixture_history)

    def controlled_history_validation(
        *,
        policy_decision_id,
        signing_reference,
        acceptance_reference,
        credential_reference,
        connection,
    ):
        assert connection.in_transaction
        assert policy_decision_id == decision.policy_decision_id

        assert signing_reference == fixture_history["signingReference"]
        assert acceptance_reference == fixture_history["acceptanceReference"]
        assert credential_reference == fixture_history["credentialReference"]

        return True

    monkeypatch.setattr(
        corroboration_history_store,
        "get_corroboration_history",
        controlled_history_lookup,
    )

    monkeypatch.setattr(
        corroboration_history_store,
        "validate_corroboration_history",
        controlled_history_validation,
    )

    dependencies = (
        service._load_corroboration_policy_dependencies()
    )

    arguments = {
        key: inputs[key]
        for key in (
            "submission_id",
            "received_at",
            "authenticated_user_id",
            "authenticated_device_id",
            "request_id",
            "response",
        )
    }

    arguments["proof"] = proof
    arguments["dependencies"] = dependencies

    return {
        "service": service,
        "repository": repository,
        "arguments": arguments,
        "expected": expected,
        "stored": stored,
        "decision": decision,
        "request": request,
        "challenge": challenge,
    }


def _historical_snapshot_3c6b(connection):
    return {
        name: tuple(
            tuple(row)
            for row in connection.execute(
                "SELECT * FROM " + name + " ORDER BY rowid"
            )
        )
        for name in (
            "stored_proofs",
            "policy_decisions",
            "corroborations",
        )
    }


def _run_historical_retry_3c6b(case, arguments=None):
    service = case["service"]

    if arguments is None:
        arguments = case["arguments"]

    conn = service.database.get_connection()

    try:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        before = _historical_snapshot_3c6b(conn)

        result = (
            service._resolve_authoritative_accepted_corroboration_retry(
                **arguments,
                connection=conn,
            )
        )

        assert conn.in_transaction

        assert _historical_snapshot_3c6b(conn) == before

        return result

    finally:
        if conn.in_transaction:
            conn.rollback()
        conn.close()


@pytest.mark.parametrize(
    "historical_state",
    ["issued", "cancelled", "expired"],
)
def test_3c6b_positive_historical_retry(
    authoritative_historical_retry_3c6b,
    historical_state,
):
    case = authoritative_historical_retry_3c6b

    case["challenge"]["state"] = historical_state

    if historical_state == "cancelled":
        case["request"]["status"] = "cancelled"

    assert _run_historical_retry_3c6b(case) == case["expected"]


@pytest.mark.parametrize(
    "field,value,code",
    [
        (
            "authenticated_user_id",
            "different_user",
            "ACCESS_DENIED",
        ),
        (
            "authenticated_device_id",
            "different_device",
            "ACCESS_DENIED",
        ),
        (
            "response",
            "RAISES_CONCERN",
            "INVALID_REQUEST",
        ),
    ],
)
def test_3c6b_conflicting_historical_identity(
    authoritative_historical_retry_3c6b,
    field,
    value,
    code,
):
    case = authoritative_historical_retry_3c6b

    arguments = dict(case["arguments"])
    arguments[field] = value

    with pytest.raises(
        case["service"].CorroborationError
    ) as error:
        _run_historical_retry_3c6b(case, arguments)

    assert error.value.code == code


def test_3c6b_changed_original_timestamp(
    authoritative_historical_retry_3c6b,
):
    from datetime import timedelta

    case = authoritative_historical_retry_3c6b

    arguments = dict(case["arguments"])
    arguments["received_at"] += timedelta(seconds=1)

    with pytest.raises(
        case["service"].CorroborationError
    ) as error:
        _run_historical_retry_3c6b(case, arguments)

    assert error.value.code == "INVALID_REQUEST"


@pytest.mark.parametrize(
    "lookup",
    ["get_proof_by_submission_id", "get_proof_by_ref"],
)
def test_3c6b_missing_historical_proof(
    authoritative_historical_retry_3c6b,
    lookup,
):
    case = authoritative_historical_retry_3c6b

    arguments = dict(case["arguments"])
    dependencies = dict(arguments["dependencies"])

    dependencies[lookup] = lambda *a, **kw: None

    arguments["dependencies"] = dependencies

    with pytest.raises(
        case["service"].CorroborationDependencyError
    ):
        _run_historical_retry_3c6b(case, arguments)


def test_3c6b_conflicting_proof_reference(
    authoritative_historical_retry_3c6b,
):
    from dataclasses import replace

    case = authoritative_historical_retry_3c6b

    arguments = dict(case["arguments"])
    dependencies = dict(arguments["dependencies"])

    conflicting = replace(
        case["stored"],
        proof_ref="different_historical_reference",
    )

    dependencies["get_proof_by_ref"] = (
        lambda *a, **kw: conflicting
    )

    arguments["dependencies"] = dependencies

    with pytest.raises(
        case["service"].CorroborationDependencyError
    ):
        _run_historical_retry_3c6b(case, arguments)


def test_3c6b_missing_policy_cannot_conceal_evidence(
    authoritative_historical_retry_3c6b,
):
    case = authoritative_historical_retry_3c6b

    arguments = dict(case["arguments"])
    dependencies = dict(arguments["dependencies"])

    dependencies[
        "get_accepted_policy_decision_by_submission_id"
    ] = lambda *a, **kw: None

    arguments["dependencies"] = dependencies

    with pytest.raises(
        case["service"].CorroborationDependencyError,
        match="inconsistent authoritative policy acceptance",
    ):
        _run_historical_retry_3c6b(case, arguments)


@pytest.mark.parametrize("interrupt", ["commit", "rollback"])
def test_3c6b_transaction_continuity(
    authoritative_historical_retry_3c6b,
    interrupt,
):
    case = authoritative_historical_retry_3c6b

    arguments = dict(case["arguments"])
    dependencies = dict(arguments["dependencies"])

    original_lookup = dependencies[
        "get_accepted_policy_decision_by_submission_id"
    ]

    def interrupted_lookup(submission_id, *, connection):
        result = original_lookup(
            submission_id,
            connection=connection,
        )

        getattr(connection, interrupt)()

        # A replacement active transaction must not
        # be mistaken for the original transaction.
        connection.execute("BEGIN")

        return result

    dependencies[
        "get_accepted_policy_decision_by_submission_id"
    ] = interrupted_lookup

    arguments["dependencies"] = dependencies

    with pytest.raises(
        case["service"].CorroborationDependencyError,
        match="transaction was interrupted",
    ):
        _run_historical_retry_3c6b(case, arguments)


def test_3c6b_real_ed25519_invalid_signature(
    authoritative_historical_retry_3c6b,
    monkeypatch,
):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    case = authoritative_historical_retry_3c6b

    wrong_key = Ed25519PrivateKey.generate().public_key()

    # Replace only the key lookup, never the actual
    # Ed25519 verification function or historical helper.
    monkeypatch.setattr(
        case["service"],
        "get_device_public_key",
        lambda **kwargs: wrong_key,
    )

    with pytest.raises(
        case["service"].CorroborationDependencyError,
        match="Original corroboration signature",
    ):
        _run_historical_retry_3c6b(case)


def test_3c6b_authoritative_executor_historical_retry(
    authoritative_historical_retry_3c6b,
    monkeypatch,
):
    case = authoritative_historical_retry_3c6b

    arguments = dict(case["arguments"])
    del arguments["dependencies"]

    def forbidden(*args, **kwargs):
        raise AssertionError(
            "Historical retry entered new proof preparation"
        )

    monkeypatch.setattr(
        case["service"],
        "_validate_authoritative_stored_corroboration_context",
        forbidden,
    )

    result = (
        case["service"]
        ._execute_authoritative_corroboration_acceptance(
            **arguments,
        )
    )

    assert result == case["expected"]

@pytest.fixture
def authoritative_legacy_historical_retry_3c6b(accepted_retry, monkeypatch):
    import base64
    from dataclasses import replace
    from datetime import timedelta
    from policy.models.proof import MidnightProofSubmission, ProofContextBinding, bound_proof_digest
    from policy.models.policy_models import StoredProofRecord, PolicyDecisionRecord
    from policy.midnight.context import context_digest
    from policy.midnight.proof_engine import VERIFIER_KEY_SHA256
    from policy.repositories import policy_repository as repository
    service = stage_one_service
    inputs, expected = accepted_retry
    request = inputs['original_request_context']
    challenge = inputs['original_challenge_context']
    proof = MidnightProofSubmission(proof=base64.b64encode(b'synthetic-historical-fixture-not-a-native-proof').decode('ascii'), circle_id=request['circleId'], action='CORROBORATE', request_id=request['requestId'], request_hash=request['requestHash'], challenge_id=challenge['challengeId'], challenge_commitment=challenge['challengeCommitment'], policy_version=request['policyVersion'], response=inputs['response'])
    binding = ProofContextBinding(circle_id=proof.circle_id, action=proof.action, request_id=proof.request_id, request_hash=proof.request_hash, member_id=inputs['original_member_id'], device_id=inputs['original_device_id'], challenge_id=proof.challenge_id, challenge_commitment=proof.challenge_commitment, policy_version=proof.policy_version, response=proof.response, context_version=0)
    received = inputs['received_at']
    accepted = service.parse_timestamp(inputs['original_accepted_at'])
    stored = StoredProofRecord(submission_id=inputs['submission_id'], proof_ref='proof_historical_fixture', received_at=received, proof=proof.proof, proof_digest=bound_proof_digest(proof.proof, binding), verification_status='VERIFIED', verification_mode='REAL_MIDNIGHT', verified_at=received, context_binding=binding, context_digest=None, verifier_key_sha256=None)
    decision = PolicyDecisionRecord(policy_decision_id=inputs['policy_decision_id'], request_id=proof.request_id, circle_id=proof.circle_id, member_id=binding.member_id, device_id=binding.device_id, action='CORROBORATE', eligible=True, reason_code='ELIGIBLE_CORROBORATOR', policy_version=proof.policy_version, evaluated_at=received, received_at=received, accepted_at=accepted, proof_status='VERIFIED', verification_mode=stored.verification_mode, proof_ref=stored.proof_ref, proof_digest=stored.proof_digest, request_hash=proof.request_hash, submission_id=stored.submission_id, response=proof.response)
    with service.database.transaction() as conn:
        repository.init_policy_tables(conn)
        assert repository.save_stored_proof(conn, stored) == stored
        repository.insert_policy_decision(conn, decision)

    def historical_request(*, request_id, connection):
        assert connection.in_transaction
        assert request_id == request['requestId']
        return dict(request)

    def historical_challenge(*, request_id, connection):
        assert connection.in_transaction
        assert request_id == request['requestId']
        return dict(challenge)

    def historical_membership(*, circle_id, user_id, checked_at, connection):
        assert connection.in_transaction
        assert circle_id == request['circleId']
        if user_id != inputs['original_user_id']:
            return None
        return {'memberId': binding.member_id, 'userId': inputs['original_user_id'], 'circleId': circle_id}
    monkeypatch.setattr(service, 'get_request', historical_request)
    monkeypatch.setattr(service, 'get_challenge_for_request', historical_challenge)
    monkeypatch.setattr(service, 'get_membership_at', historical_membership)

    def forbidden(*args, **kwargs):
        raise AssertionError('Historical retrieval attempted new acceptance')
    monkeypatch.setattr(service, '_prepare_corroboration_stage_one', forbidden)
    monkeypatch.setattr(service, 'require_eligible_corroborator', forbidden)
    monkeypatch.setattr(service, 'sign_as_device', forbidden)
    dependencies = service._load_corroboration_policy_dependencies()
    arguments = {key: inputs[key] for key in ('submission_id', 'received_at', 'authenticated_user_id', 'authenticated_device_id', 'request_id', 'response')}
    arguments['proof'] = proof
    arguments['dependencies'] = dependencies
    return {'service': service, 'repository': repository, 'arguments': arguments, 'expected': expected, 'stored': stored, 'decision': decision, 'request': request, 'challenge': challenge}



@pytest.mark.parametrize(
    "historical_state",
    ["issued", "cancelled", "expired"],
)
def test_3c6b_legacy_authoritative_retry(
    authoritative_legacy_historical_retry_3c6b,
    historical_state,
):
    case = authoritative_legacy_historical_retry_3c6b

    stored = case["stored"]

    assert stored.context_binding.context_version == 0
    assert stored.context_digest is None
    assert stored.verifier_key_sha256 is None

    case["challenge"]["state"] = historical_state

    if historical_state == "cancelled":
        case["request"]["status"] = "cancelled"

    assert (
        _run_historical_retry_3c6b(case)
        == case["expected"]
    )


@pytest.mark.parametrize(
    "fixture_name",
    [
        "authoritative_historical_retry_3c6b",
        "authoritative_legacy_historical_retry_3c6b",
    ],
)
def test_3c6b_exact_historical_connection_identity(
    request,
    monkeypatch,
    fixture_name,
):
    case = request.getfixturevalue(fixture_name)

    service = case["service"]

    arguments = dict(case["arguments"])
    dependencies = dict(arguments["dependencies"])

    observed = []

    conn = service.database.get_connection()

    try:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        before = _historical_snapshot_3c6b(conn)

        def observe(name, original):
            def checked(*args, **kwargs):
                supplied = kwargs.get("connection")

                assert supplied is conn, (
                    f"{name} used a different connection"
                )

                assert supplied.in_transaction

                observed.append(name)

                result = original(*args, **kwargs)

                assert supplied.in_transaction

                return result

            return checked

        for name in (
            "get_accepted_policy_decision_by_submission_id",
            "get_proof_by_submission_id",
            "get_proof_by_ref",
        ):
            dependencies[name] = observe(
                name,
                dependencies[name],
            )

        evidence_name = (
            "get_corroboration_by_policy_decision_id"
        )

        monkeypatch.setattr(
            service,
            evidence_name,
            observe(
                evidence_name,
                getattr(service, evidence_name),
            ),
        )

        arguments["dependencies"] = dependencies

        result = (
            service._resolve_authoritative_accepted_corroboration_retry(
                **arguments,
                connection=conn,
            )
        )

        assert result == case["expected"]

        assert conn.in_transaction

        assert {
            "get_accepted_policy_decision_by_submission_id",
            "get_proof_by_submission_id",
            "get_proof_by_ref",
            evidence_name,
        }.issubset(observed)

        assert (
            _historical_snapshot_3c6b(conn)
            == before
        )

    finally:
        if conn.in_transaction:
            conn.rollback()
        conn.close()


def test_3c6b_legacy_executor_retry(
    authoritative_legacy_historical_retry_3c6b,
    monkeypatch,
):
    case = authoritative_legacy_historical_retry_3c6b

    arguments = dict(case["arguments"])
    del arguments["dependencies"]

    def forbidden(*args, **kwargs):
        raise AssertionError(
            "Legacy historical retry entered new proof preparation"
        )

    monkeypatch.setattr(
        case["service"],
        "_validate_authoritative_stored_corroboration_context",
        forbidden,
    )

    result = (
        case["service"]
        ._execute_authoritative_corroboration_acceptance(
            **arguments,
        )
    )

    assert result == case["expected"]



# 79.8A.3C.7: Actual prepared-context compatibility.

def _prepared_context_3c7(case):
    arguments = case["arguments"]
    binding = case["stored"].context_binding

    return {
        "submission_id": arguments["submission_id"],
        "received_at": arguments["received_at"],
        "authenticated_user_id":
            arguments["authenticated_user_id"],
        "authenticated_device_id":
            arguments["authenticated_device_id"],
        "request_context": dict(case["request"]),
        "challenge_context": dict(case["challenge"]),
        "lifecycle": {},
        "member": {
            "memberId": binding.member_id,
        },
        "response": arguments["response"],
    }


def test_3c7_actual_prepared_context_mapping(
    authoritative_historical_retry_3c6b,
):
    import inspect

    case = authoritative_historical_retry_3c6b
    service = case["service"]

    context = _prepared_context_3c7(case)

    assert "request_id" not in context

    proof = case["arguments"]["proof"]

    mapped = (
        service._authoritative_corroboration_policy_arguments(
            context=context,
            submitted_proof=proof,
        )
    )

    assert mapped["request_id"] == proof.request_id
    assert mapped["circle_id"] == proof.circle_id
    assert mapped["action"] == "CORROBORATE"

    assert mapped["member_id"] == (
        case["stored"].context_binding.member_id
    )

    assert mapped["device_id"] == (
        context["authenticated_device_id"]
    )

    assert mapped["requester_id"] == (
        context["request_context"]["requesterId"]
    )

    assert mapped["expected_sender_id"] == (
        context["request_context"]["expectedSenderId"]
    )

    assert mapped["response"] == context["response"]

    assert mapped["submission_id"] == (
        context["submission_id"]
    )

    assert mapped["received_at"] == context["received_at"]

    assert mapped["proof"] is proof

    assert mapped.get("decision") is None

    dependencies = (
        service._load_corroboration_policy_dependencies()
    )

    signature = inspect.signature(
        dependencies["check_eligibility"]
    )

    signature.bind(**mapped)


def test_3c7_conflicting_prepared_request_identity(
    authoritative_historical_retry_3c6b,
):
    case = authoritative_historical_retry_3c6b
    service = case["service"]

    context = _prepared_context_3c7(case)

    context["request_id"] = "different_request"

    with pytest.raises(
        service.CorroborationDependencyError,
        match="Prepared corroboration request identity",
    ):
        service._authoritative_corroboration_policy_arguments(
            context=context,
            submitted_proof=case["arguments"]["proof"],
        )


def test_3c7_matching_redundant_request_identity(
    authoritative_historical_retry_3c6b,
):
    case = authoritative_historical_retry_3c6b
    service = case["service"]

    context = _prepared_context_3c7(case)

    proof = case["arguments"]["proof"]

    expected = (
        service._authoritative_corroboration_policy_arguments(
            context=context,
            submitted_proof=proof,
        )
    )

    context["request_id"] = proof.request_id

    actual = (
        service._authoritative_corroboration_policy_arguments(
            context=context,
            submitted_proof=proof,
        )
    )

    assert actual == expected
    assert actual["proof"] is proof


def test_3c7_actual_stage_two_signature_binding(
    authoritative_historical_retry_3c6b,
):
    import inspect

    case = authoritative_historical_retry_3c6b
    service = case["service"]

    context = _prepared_context_3c7(case)

    mapped = (
        service._authoritative_corroboration_policy_arguments(
            context=context,
            submitted_proof=case["arguments"]["proof"],
        )
    )

    dependencies = (
        service._load_corroboration_policy_dependencies()
    )

    conn = service.database.get_connection()

    try:
        conn.execute("BEGIN")

        bound = inspect.signature(
            dependencies["check_eligibility"]
        ).bind(
            **mapped,
            verified_proof=None,
            require_preverified_proof=True,
            connection=conn,
        )

        assert bound.arguments["connection"] is conn

        assert bound.arguments[
            "require_preverified_proof"
        ] is True

        assert bound.arguments["proof"] is (
            case["arguments"]["proof"]
        )

        assert conn.in_transaction

    finally:
        conn.rollback()
        conn.close()


def test_3c7_actual_persistence_rejects_missing_verification(
    authoritative_historical_retry_3c6b,
):
    case = authoritative_historical_retry_3c6b
    service = case["service"]

    context = _prepared_context_3c7(case)

    dependencies = (
        service._load_corroboration_policy_dependencies()
    )

    conn = service.database.get_connection()

    try:
        conn.execute("BEGIN")

        before = _historical_snapshot_3c6b(conn)

    finally:
        conn.rollback()
        conn.close()

    with pytest.raises(
        (
            ValueError,
            TypeError,
            service.CorroborationDependencyError,
        )
    ):
        service._authoritative_corroboration_proof_persistence(
            dependencies=dependencies,
            submission_id=context["submission_id"],
            received_at=context["received_at"],
            submitted_proof=case["arguments"]["proof"],
            verification_result=None,
        )

    conn = service.database.get_connection()

    try:
        conn.execute("BEGIN")

        assert (
            _historical_snapshot_3c6b(conn)
            == before
        )

    finally:
        conn.rollback()
        conn.close()



# 79.8A.3C.8
# Actual authoritative adapter execution.
# No fabricated live verification provenance.

@pytest.fixture
def configured_policy_refusal_3c8(
    authoritative_historical_retry_3c6b,
    monkeypatch,
):
    from contextlib import contextmanager
    from datetime import datetime, timezone

    from policy.services import eligibility_service as policy
    from policy.services.wiring import init_policy_service
    from policy.services.verifier import UnconfiguredVerifier

    case = authoritative_historical_retry_3c6b
    service = case["service"]

    original_deps = policy._deps
    original_executor = policy._executor
    original_slots = policy._slots

    # Prevent configure() from shutting down an
    # executor belonging to another fixture.
    monkeypatch.setattr(policy, "_deps", None)
    monkeypatch.setattr(policy, "_executor", None)
    monkeypatch.setattr(policy, "_slots", None)

    context = _prepared_context_3c7(case)

    received = context["received_at"]

    if isinstance(received, str):
        received = datetime.fromisoformat(
            received.replace("Z", "+00:00")
        )

    assert isinstance(received, datetime)
    assert received.tzinfo is not None

    received = received.astimezone(timezone.utc)

    request_calls = []

    class UnavailableFoundation:

        def __getattr__(self, name):
            raise AssertionError(
                "Unexpected foundation lookup: " + name
            )

    class MissingRequestSource:

        def get_request(self, request_id, connection=None):
            assert connection is not None
            assert connection.in_transaction

            request_calls.append(request_id)

            return None

        def __getattr__(self, name):
            raise AssertionError(
                "Unexpected request lookup: " + name
            )

    @contextmanager
    def transaction():
        conn = service.database.get_connection()

        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()

        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise

        finally:
            conn.close()

    try:
        init_policy_service(
            memberships=UnavailableFoundation(),
            devices=UnavailableFoundation(),
            requests=MissingRequestSource(),
            finalisations=UnavailableFoundation(),
            now=lambda: received,
            get_connection=service.database.get_connection,
            transaction=transaction,
            verifier_mode="real",
        )

        deps = policy.get_dependencies()

        assert type(deps.verifier) is UnconfiguredVerifier

        assert deps.allowed_verification_modes == (
            frozenset({"REAL_MIDNIGHT"})
        )

        print("Actual Person 5 policy service: CONFIGURED")
        print("Native verifier: UNCONFIGURED")
        print("Simulated fallback: DISABLED")

        yield {
            "case": case,
            "request_calls": request_calls,
        }

    finally:
        executor = policy._executor

        if executor is not None:
            executor.shutdown(wait=True)

        policy._deps = original_deps
        policy._executor = original_executor
        policy._slots = original_slots


def test_3c8_actual_stage_one_refusal(
    configured_policy_refusal_3c8,
    monkeypatch,
):
    import inspect

    case = configured_policy_refusal_3c8["case"]

    service = case["service"]

    context = _prepared_context_3c7(case)

    proof = case["arguments"]["proof"]

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    original_check = dependencies["check_eligibility"]

    observed = []

    def observe_actual_check(*args, **kwargs):
        observed.append(
            ("entered", dict(kwargs))
        )

        result = original_check(*args, **kwargs)

        observed.append(
            ("returned", result)
        )

        return result

    dependencies["check_eligibility"] = (
        observe_actual_check
    )

    adapter = service._authoritative_corroboration_stage_one

    supplied = {
        "dependencies": dependencies,
        "prepared": context,
        "submitted_proof": proof,
    }

    inspect.signature(adapter).bind(**supplied)

    conn = service.database.get_connection()

    try:
        conn.execute("BEGIN")

        before = _historical_snapshot_3c6b(conn)

    finally:
        conn.rollback()
        conn.close()

    with pytest.raises(
        (
            service.CorroborationError,
            service.CorroborationDependencyError,
        )
    ) as refusal:
        adapter(**supplied)

    print(
        "Actual Stage 1 refusal:",
        type(refusal.value).__name__,
        str(refusal.value),
    )

    assert observed, (
        "Actual authoritative eligibility was not entered"
    )

    assert observed[0][0] == "entered"

    forwarded = observed[0][1]

    assert forwarded["proof"] is proof

    assert forwarded["submission_id"] == (
        context["submission_id"]
    )

    assert forwarded["received_at"] == (
        context["received_at"]
    )

    assert forwarded["request_id"] == proof.request_id

    assert forwarded["response"] == proof.response

    assert len(observed) == 2

    assert observed[1][0] == "returned"

    result = observed[1][1]

    assert result.eligible is False

    assert result.reason_code == "REQUEST_NOT_FOUND"

    assert result.verification is None

    assert configured_policy_refusal_3c8[
        "request_calls"
    ] == [proof.request_id]

    print(
        "Actual authoritative eligibility reason:",
        result.reason_code,
    )

    print("Actual Stage 1 authoritative callable entered")

    conn = service.database.get_connection()

    try:
        conn.execute("BEGIN")

        assert _historical_snapshot_3c6b(conn) == before

    finally:
        conn.rollback()
        conn.close()



def test_3c8_stage_two_missing_live_provenance(
    authoritative_historical_retry_3c6b,
):
    import inspect

    case = authoritative_historical_retry_3c6b

    service = case["service"]

    context = _prepared_context_3c7(case)

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    calls = []

    def forbidden(*args, **kwargs):
        calls.append("unexpected eligibility")
        raise AssertionError(
            "Missing live provenance reached Stage 2 eligibility"
        )

    dependencies["check_eligibility"] = forbidden

    conn = service.database.get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        before = _historical_snapshot_3c6b(conn)

        adapter = (
            service._authoritative_corroboration_stage_two
        )

        supplied = {
            "dependencies": dependencies,
            "context": context,
            "submitted_proof": case["arguments"]["proof"],
            "stored_proof": case["stored"],
            "live_verification": None,
            "require_preverified_proof": True,
            "connection": conn,
        }

        inspect.signature(adapter).bind(**supplied)

        with pytest.raises(
            service.CorroborationDependencyError,
            match="^Unexpected live verification type$",
        ):
            adapter(**supplied)

        assert calls == []

        assert conn.in_transaction

        assert _historical_snapshot_3c6b(conn) == before

    finally:
        if conn.in_transaction:
            conn.rollback()

        conn.close()


def test_3c8_durable_record_is_not_live_verification(
    authoritative_historical_retry_3c6b,
):
    import inspect

    case = authoritative_historical_retry_3c6b

    service = case["service"]

    context = _prepared_context_3c7(case)

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    calls = []

    def forbidden(*args, **kwargs):
        calls.append("unexpected eligibility")

        raise AssertionError(
            "Durable proof substituted for live verification"
        )

    dependencies["check_eligibility"] = forbidden

    conn = service.database.get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        before = _historical_snapshot_3c6b(conn)

        adapter = (
            service._authoritative_corroboration_stage_two
        )

        supplied = {
            "dependencies": dependencies,
            "context": context,
            "submitted_proof": case["arguments"]["proof"],
            "stored_proof": case["stored"],
            "live_verification": case["stored"],
            "require_preverified_proof": True,
            "connection": conn,
        }

        inspect.signature(adapter).bind(**supplied)

        with pytest.raises(
            service.CorroborationDependencyError,
            match="^Unexpected live verification type$",
        ):
            adapter(**supplied)

        assert calls == []

        assert conn.in_transaction

        assert _historical_snapshot_3c6b(conn) == before

    finally:
        if conn.in_transaction:
            conn.rollback()

        conn.close()



@pytest.mark.parametrize(
    "unconfigured",
    [True, False],
)
def test_3c8_stage_one_dependency_error_boundary(
    authoritative_historical_retry_3c6b,
    monkeypatch,
    unconfigured,
):
    from policy.services import eligibility_service as policy

    case = authoritative_historical_retry_3c6b

    service = case["service"]

    context = _prepared_context_3c7(case)

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    arguments = {
        "dependencies": dependencies,
        "prepared": context,
        "submitted_proof": case["arguments"]["proof"],
    }

    adapter = service._authoritative_corroboration_stage_one

    if unconfigured:

        monkeypatch.setattr(policy, "_deps", None)

        with pytest.raises(
            service.CorroborationDependencyError,
            match="^Authoritative policy service is not configured$",
        ) as refusal:
            adapter(**arguments)

        assert isinstance(
            refusal.value.__cause__,
            RuntimeError,
        )

        assert str(refusal.value.__cause__) == (
            "policy service is not configured; call configure() first"
        )

    else:

        def unrelated_failure(*args, **kwargs):
            raise RuntimeError("Unexpected internal failure")

        dependencies["check_eligibility"] = unrelated_failure

        with pytest.raises(
            RuntimeError,
            match="^Unexpected internal failure$",
        ):
            adapter(**arguments)



# ==================================================
# 79.8A.3C.9
# Actual preparation-to-authoritative-policy runtime
# ==================================================

@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_3c9_actual_preparation_to_policy(
    configured_new_submission_policy_3c9,
    stage_one_context,
    stage_one_dependencies,
    monkeypatch,
    response,
):
    import base64

    from policy.models.proof import MidnightProofSubmission
    from policy.services import eligibility_service as policy
    from policy.models.policy_models import EligibilityResult

    service = stage_one_service

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    connection, member = stage_one_dependencies

    # The proof is deliberately not a valid native proof.
    # This test establishes preparation and refusal
    # integration, not successful proof verification.

    proof = MidnightProofSubmission(
        proof=base64.b64encode(
            b"3c9-controlled-preparation-not-native-proof"
        ).decode("ascii"),
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge["challengeCommitment"],
        policy_version=request["policyVersion"],
        response=response,
    )

    inputs = dict(inputs)

    inputs["response"] = response
    inputs["proof"] = proof

    # Execute actual preparation.
    # Do not reconstruct the returned context.

    prepared = service._prepare_corroboration_stage_one(
        **inputs
    )

    assert prepared["submission_id"] == inputs["submission_id"]

    assert prepared["received_at"] is inputs["received_at"]

    assert prepared["authenticated_user_id"] == (
        inputs["authenticated_user_id"]
    )

    assert prepared["authenticated_device_id"] == (
        inputs["authenticated_device_id"]
    )

    assert prepared["response"] == response

    assert prepared["request_context"] == request
    assert prepared["challenge_context"] == challenge
    assert prepared["lifecycle"] == lifecycle
    assert prepared["member"] == member

    assert prepared["request_context"] is not request
    assert prepared["challenge_context"] is not challenge
    assert prepared["lifecycle"] is not lifecycle
    assert prepared["member"] is not member

    assert "request_id" not in prepared

    # Preparation must have closed its read connection.

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        connection.execute("SELECT 1")

    # The configured Person 5 service must use its own
    # valid isolated connection factory, rather than
    # the closed preparation connection.

    deps = policy.get_dependencies()

    assert deps.allowed_verification_modes == (
        frozenset({"REAL_MIDNIGHT"})
    )

    # The independent configured policy fixture owns
    # a separate isolated database connection factory.
    # Confirm it is not the closed preparation connection.

    with deps.get_connection() as policy_connection:
        assert policy_connection is not connection
        policy_connection.execute("SELECT 1").fetchone()

    policy_connection.close()

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    original_check = dependencies["check_eligibility"]

    assert original_check is policy.check_eligibility

    observed = []

    def observe_actual_check(**kwargs):
        assert kwargs["proof"] is proof

        assert kwargs["request_id"] == request["requestId"]
        assert kwargs["circle_id"] == request["circleId"]
        assert kwargs["member_id"] == member["memberId"]

        assert kwargs["requester_id"] == request["requesterId"]

        assert kwargs["expected_sender_id"] == (
            request["expectedSenderId"]
        )

        assert kwargs["device_id"] == (
            inputs["authenticated_device_id"]
        )

        assert kwargs["received_at"] is inputs["received_at"]

        assert kwargs["submission_id"] == (
            inputs["submission_id"]
        )

        assert kwargs["response"] == response
        assert kwargs["action"] == "CORROBORATE"

        result = original_check(**kwargs)

        observed.append(result)

        return result

    dependencies["check_eligibility"] = observe_actual_check

    with pytest.raises(
        service.CorroborationError,
        match="Authoritative policy refused corroboration: REQUEST_NOT_FOUND",
    ):
        service._authoritative_corroboration_stage_one(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
        )

    assert len(observed) == 1

    result = observed[0]

    assert type(result) is EligibilityResult
    assert result.eligible is False
    assert result.reason_code == "REQUEST_NOT_FOUND"
    assert result.verification is None

    assert configured_new_submission_policy_3c9[
        "request_calls"
    ] == [request["requestId"]]

    assert configured_new_submission_policy_3c9[
        "snapshot"
    ]() == configured_new_submission_policy_3c9[
        "initial_snapshot"
    ]

    print(
        "3C9 actual preparation-to-policy:",
        response,
        "PASS",
    )


@pytest.mark.parametrize(
    "response, conflicting_response",
    [
        ("SUPPORTS_REQUEST", "RAISES_CONCERN"),
        ("RAISES_CONCERN", "SUPPORTS_REQUEST"),
    ],
)
def test_3c9_actual_preparation_response_conflict(
    stage_one_context,
    stage_one_dependencies,
    response,
    conflicting_response,
):
    from policy.models.proof import MidnightProofSubmission

    service = stage_one_service

    request, challenge, _, _, inputs = stage_one_context

    connection, _ = stage_one_dependencies

    proof = MidnightProofSubmission(
        proof="controlled-conflicting-response",
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge["challengeCommitment"],
        policy_version=request["policyVersion"],
        response=conflicting_response,
    )

    inputs = dict(inputs)

    inputs["response"] = response
    inputs["proof"] = proof

    with pytest.raises(service.CorroborationError):
        service._prepare_corroboration_stage_one(
            **inputs
        )

    # Even rejected preparation must release its
    # read transaction and close the connection.

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        connection.execute("SELECT 1")

    print(
        "3C9 conflicting response rejected:",
        response,
        conflicting_response,
    )


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_3c9_actual_preparation_to_revalidation(
    stage_one_context,
    stage_one_dependencies,
    monkeypatch,
    response,
):
    from policy.models.proof import MidnightProofSubmission

    service = stage_one_service

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    read_connection, member = stage_one_dependencies

    proof = MidnightProofSubmission(
        proof="controlled-revalidation-context",
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge["challengeCommitment"],
        policy_version=request["policyVersion"],
        response=response,
    )

    inputs = dict(inputs)

    inputs["response"] = response
    inputs["proof"] = proof

    prepared = service._prepare_corroboration_stage_one(
        **inputs
    )

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        read_connection.execute("SELECT 1")

    # Use a separate caller-owned write transaction.

    connection = stage_one_sqlite.connect(":memory:")

    try:
        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            "SAVEPOINT preparation_revalidation_guard"
        )

        calls = []

        def lifecycle_check(**kwargs):
            assert kwargs["connection"] is connection
            assert connection.in_transaction

            calls.append("lifecycle")

            return lifecycle

        def membership_check(**kwargs):
            assert kwargs["connection"] is connection
            assert connection.in_transaction

            assert kwargs["authenticated_user_id"] == (
                inputs["authenticated_user_id"]
            )

            assert kwargs["authenticated_device_id"] == (
                inputs["authenticated_device_id"]
            )

            calls.append("membership")

            return member

        monkeypatch.setattr(
            service,
            "require_corroboration_available",
            lifecycle_check,
        )

        monkeypatch.setattr(
            service,
            "require_eligible_corroborator",
            membership_check,
        )

        context = service._revalidate_corroboration_stage_two(
            prepared=prepared,
            proof=proof,
            connection=connection,
        )

        assert context == prepared
        assert context is not prepared

        assert context["request_context"] is not (
            prepared["request_context"]
        )

        assert context["challenge_context"] is not (
            prepared["challenge_context"]
        )

        assert context["response"] == response

        assert context["received_at"] == inputs["received_at"]

        assert calls == ["lifecycle", "membership"]

        # A surviving savepoint establishes that the
        # original transaction was not ended and replaced.

        connection.execute(
            "RELEASE SAVEPOINT preparation_revalidation_guard"
        )

        assert connection.in_transaction

        print(
            "3C9 actual preparation-to-revalidation:",
            response,
            "PASS",
        )

    finally:
        if connection.in_transaction:
            connection.rollback()

        connection.close()

@pytest.fixture
def configured_new_submission_policy_3c9(
    tmp_path,
    monkeypatch,
    stage_one_context,
):
    import sqlite3

    from contextlib import contextmanager

    from policy.services import eligibility_service as policy
    from policy.services.wiring import init_policy_service
    from policy.services.verifier import UnconfiguredVerifier

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    received = inputs["received_at"]

    db_path = tmp_path / "3c9-new-submission-policy.sqlite3"

    assert not db_path.exists()

    original_deps = policy._deps
    original_executor = policy._executor
    original_slots = policy._slots

    monkeypatch.setattr(policy, "_deps", None)
    monkeypatch.setattr(policy, "_executor", None)
    monkeypatch.setattr(policy, "_slots", None)

    request_calls = []
    opened_connections = []

    def connect():
        connection = sqlite3.connect(db_path)

        connection.row_factory = sqlite3.Row

        connection.execute("PRAGMA foreign_keys = ON")

        opened_connections.append(connection)

        return connection

    @contextmanager
    def transaction():
        connection = connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            yield connection

            connection.commit()

        except BaseException:
            if connection.in_transaction:
                connection.rollback()

            raise

        finally:
            connection.close()

    class UnavailableFoundation:

        def __getattr__(self, name):
            raise AssertionError(
                "Unexpected foundation lookup: " + name
            )

    class MissingRequestSource:

        def get_request(
            self,
            request_id,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert any(
                connection is item
                for item in opened_connections
            )

            assert request_id == request["requestId"]

            request_calls.append(request_id)

            return None

        def __getattr__(self, name):
            raise AssertionError(
                "Unexpected request lookup: " + name
            )

    def acceptance_snapshot():
        connection = connect()

        try:
            connection.execute("BEGIN")

            return tuple(
                (
                    table,
                    tuple(
                        tuple(row)
                        for row in connection.execute(
                            "SELECT * FROM " + table
                            + " ORDER BY rowid"
                        ).fetchall()
                    ),
                )
                for table in (
                    "stored_proofs",
                    "policy_decisions",
                )
            )

        finally:
            connection.rollback()
            connection.close()

    try:
        init_policy_service(
            memberships=UnavailableFoundation(),
            devices=UnavailableFoundation(),
            requests=MissingRequestSource(),
            finalisations=UnavailableFoundation(),
            now=lambda: received,
            get_connection=connect,
            transaction=transaction,
            verifier_mode="real",
        )

        deps = policy.get_dependencies()

        assert type(deps.verifier) is UnconfiguredVerifier

        assert deps.allowed_verification_modes == (
            frozenset({"REAL_MIDNIGHT"})
        )

        initial_snapshot = acceptance_snapshot()

        assert initial_snapshot == (
            ("stored_proofs", ()),
            ("policy_decisions", ()),
        )

        print("Independent new-submission policy runtime: CONFIGURED")
        print("Historical retry fixture inheritance: NONE")
        print("Native verifier: UNCONFIGURED")
        print("Simulated fallback: DISABLED")

        yield {
            "request_calls": request_calls,
            "snapshot": acceptance_snapshot,
            "initial_snapshot": initial_snapshot,
        }

        # Refusal must not create accepted policy or
        # durable proof records.

        assert acceptance_snapshot() == initial_snapshot

        print("New-submission acceptance tables: UNCHANGED")

    finally:
        executor = policy._executor

        try:
            if executor is not None:
                executor.shutdown(wait=True)

        finally:
            policy._deps = original_deps
            policy._executor = original_executor
            policy._slots = original_slots

            for connection in opened_connections:
                connection.close()



# ==================================================
# 79.8A.3C.10
# Actual eligibility-to-verifier boundary.
# No successful proof result is manufactured.
# ==================================================

@pytest.fixture
def authoritative_eligibility_runtime_3c10(
    tmp_path,
    monkeypatch,
    stage_one_context,
):
    import dataclasses
    import importlib
    import sqlite3

    from collections.abc import Mapping
    from contextlib import contextmanager

    from policy.services import eligibility_service as policy
    from policy.services.wiring import init_policy_service
    from policy.services.verifier import UnconfiguredVerifier

    from policy.models.policy_models import MemberRecord

    from policy.repositories import policy_repository as repository

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    received = inputs["received_at"]

    db_path = tmp_path / "3c10-authoritative-policy.sqlite3"

    assert not db_path.exists()

    original_deps = policy._deps
    original_executor = policy._executor
    original_slots = policy._slots

    monkeypatch.setattr(policy, "_deps", None)
    monkeypatch.setattr(policy, "_executor", None)
    monkeypatch.setattr(policy, "_slots", None)

    opened = []
    events = []
    verification_calls = []

    controls = {
        "trusted": True,
        "accepted_ids": frozenset(),
    }

    def connect():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

        opened.append(conn)

        return conn

    @contextmanager
    def transaction():
        conn = connect()

        try:
            conn.execute("BEGIN IMMEDIATE")

            yield conn

            conn.commit()

        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise

        finally:
            conn.close()

    def check_connection(conn):
        assert conn is not None
        assert conn.in_transaction

        assert any(
            conn is item for item in opened
        )

    def check_request(request_id, connection):
        check_connection(connection)

        assert request_id == request["requestId"]

    class Requests:

        def get_request(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("request")

            return dict(request)

        def get_challenge_for_request(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("challenge")

            return dict(challenge)

        def get_waiting_timing_status(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("timing")

            return dict(lifecycle)

        def get_accepted_corroborator_ids(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("accepted_corroborators")

            return controls["accepted_ids"]

        def has_accepted_sender_decision(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("sender_decision")

            return False

    class Memberships:

        def get_member_by_id(
            self, member_id, connection=None
        ):
            check_connection(connection)

            assert member_id == "member_dilini"

            events.append("membership")

            return member_record

    class Devices:

        def device_belongs_to_user(
            self, device_id, user_id, connection=None
        ):
            check_connection(connection)

            assert device_id == inputs[
                "authenticated_device_id"
            ]

            assert user_id == inputs[
                "authenticated_user_id"
            ]

            events.append("device_ownership")

            return True

        def is_device_trusted_now(
            self, device_id, connection=None
        ):
            check_connection(connection)

            assert device_id == inputs[
                "authenticated_device_id"
            ]

            events.append("device_trust")

            return controls["trusted"]


        def is_circle_device_trusted_now(
            self, *, device_id, circle_id, connection=None
        ):
            assert circle_id == request["circleId"]
            return self.is_device_trusted_now(
                device_id, connection=connection
            )

    class Finalisations:

        def get_finalisation_record(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("finalisation")

            return None

    def snapshot():
        conn = connect()

        try:
            conn.execute("BEGIN")

            return tuple(
                (
                    table,
                    tuple(
                        tuple(row)
                        for row in conn.execute(
                            "SELECT * FROM " + table
                            + " ORDER BY rowid"
                        ).fetchall()
                    ),
                )
                for table in (
                    "policy_snapshots",
                    "policy_audit",
                    "stored_proofs",
                    "policy_decisions",
                )
            )

        finally:
            conn.rollback()
            conn.close()

    try:
        init_policy_service(
            memberships=Memberships(),
            devices=Devices(),
            requests=Requests(),
            finalisations=Finalisations(),
            now=lambda: received,
            get_connection=connect,
            transaction=transaction,
            verifier_mode="real",
        )

        deps = policy.get_dependencies()

        assert type(deps.verifier) is UnconfiguredVerifier

        assert deps.allowed_verification_modes == (
            frozenset({"REAL_MIDNIGHT"})
        )

        # Use the actual frozen policy factory.

        module = importlib.import_module(
            'policy.services.policy_config_service'
        )

        factory = getattr(
            module,
            'default_policy',
        )

        settings = factory(request["circleId"])

        if not isinstance(settings, Mapping):
            settings = settings.settings

        settings = dict(settings)

        assert settings["circle_id"] == request["circleId"]
        assert settings["policy_version"] == 1

        # Persist through the actual repository.
        # Do not replace policy lookup with a mock.

        with transaction() as conn:
            persisted = repository.save_policy_snapshot(
                conn,
                settings,
                received,
                changed_by="system",
            )

        with transaction() as conn:
            loaded = repository.get_policy_version(
                conn,
                request["circleId"],
                request["policyVersion"],
            )

            assert loaded is not None
            assert loaded.policy_version == 1
            assert loaded.settings == persisted.settings

        # Construct the actual membership model using
        # the requirements of the persisted policy.

        member_values = {
            "member_id": "member_dilini",
            "user_id": inputs["authenticated_user_id"],
            "circle_id": request["circleId"],
            "status": loaded.eligible_status,
            "roles": frozenset({loaded.required_role}),
            "permissions": frozenset({
                loaded.required_permission
            }),
        }

        required_fields = {
            field.name
            for field in dataclasses.fields(MemberRecord)
            if (
                field.init
                and field.default is dataclasses.MISSING
                and field.default_factory is dataclasses.MISSING
            )
        }

        assert required_fields.issubset(member_values), (
            "Unexpected required membership fields",
            required_fields - member_values.keys(),
        )

        member_record = MemberRecord(**member_values)

        original_verify = deps.verifier.verify

        # Observe the actual verifier without replacing
        # its result or changing its verification mode.

        def observe_verify(submission, binding):
            result = original_verify(
                submission,
                binding,
            )

            verification_calls.append(
                (submission, binding, result)
            )

            return result

        monkeypatch.setattr(
            deps.verifier,
            "verify",
            observe_verify,
        )

        initial = snapshot()

        assert initial[2:] == (
            ("stored_proofs", ()),
            ("policy_decisions", ()),
        )

        print("Actual persisted policy snapshot: VALIDATED")
        print("Actual membership model: VALIDATED")
        print("Native verifier: UNCONFIGURED")
        print("Simulated fallback: DISABLED")

        yield {
            "events": events,
            "controls": controls,
            "verification_calls": verification_calls,
            "snapshot": snapshot,
            "initial_snapshot": initial,
            "policy": loaded,
        }

        assert snapshot() == initial

    finally:
        executor = policy._executor

        try:
            if executor is not None:
                executor.shutdown(wait=True)

        finally:
            policy._deps = original_deps
            policy._executor = original_executor
            policy._slots = original_slots

            for conn in opened:
                conn.close()


@pytest.mark.parametrize(
    "response, scenario, expected_reason",
    [
        (
            "SUPPORTS_REQUEST",
            "verifier_unavailable",
            "VERIFIER_UNAVAILABLE",
        ),
        (
            "RAISES_CONCERN",
            "verifier_unavailable",
            "VERIFIER_UNAVAILABLE",
        ),
        (
            "SUPPORTS_REQUEST",
            "untrusted_device",
            "DEVICE_NOT_TRUSTED",
        ),
        (
            "RAISES_CONCERN",
            "duplicate_member",
            "DUPLICATE_MEMBER",
        ),
    ],
)
def test_3c10_actual_eligibility_verifier_boundary(
    authoritative_eligibility_runtime_3c10,
    stage_one_context,
    stage_one_dependencies,
    response,
    scenario,
    expected_reason,
):
    import base64

    from policy.models.proof import (
        MidnightProofSubmission,
        ProofVerificationResult,
    )

    from policy.models.policy_models import EligibilityResult

    from policy.services import eligibility_service as policy

    service = stage_one_service

    runtime = authoritative_eligibility_runtime_3c10

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    read_connection, member = stage_one_dependencies

    proof = MidnightProofSubmission(
        proof=base64.b64encode(
            b"3c10-verifier-boundary-not-native-proof"
        ).decode("ascii"),
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge["challengeCommitment"],
        policy_version=request["policyVersion"],
        response=response,
    )

    inputs = dict(inputs)

    inputs["response"] = response
    inputs["proof"] = proof

    # Actual Person 4 preparation, not a reconstructed
    # prepared dictionary.

    prepared = service._prepare_corroboration_stage_one(
        **inputs
    )

    assert prepared["response"] == response
    assert prepared["member"] == member

    assert prepared["received_at"] is inputs["received_at"]

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        read_connection.execute("SELECT 1")

    if scenario == "untrusted_device":
        runtime["controls"]["trusted"] = False

    if scenario == "duplicate_member":
        runtime["controls"]["accepted_ids"] = frozenset({
            member["memberId"]
        })

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    original_check = dependencies["check_eligibility"]

    assert original_check is policy.check_eligibility

    observed = []

    def observe_check(**kwargs):
        assert kwargs["proof"] is proof

        assert kwargs["response"] == response

        assert kwargs["submission_id"] == (
            inputs["submission_id"]
        )

        assert kwargs["received_at"] is inputs["received_at"]

        result = original_check(**kwargs)

        observed.append(result)

        return result

    dependencies["check_eligibility"] = observe_check

    expected_message = (
        "^Authoritative eligibility refused corroboration$"
        if scenario == "duplicate_member"
        else expected_reason
    )

    with pytest.raises(
        service.CorroborationError,
        match=expected_message,
    ) as refusal:
        service._authoritative_corroboration_stage_one(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
        )

    if scenario == "duplicate_member":
        assert refusal.value.code == (
            "DUPLICATE_MEMBER"
        )

        print(
            "3C10 structured duplicate-member code:",
            refusal.value.code,
        )

    assert len(observed) == 1

    result = observed[0]

    assert type(result) is EligibilityResult
    assert result.eligible is False
    assert result.reason_code == expected_reason

    assert runtime["events"] == [
        "request",
        "membership",
        "challenge",
        "timing",
        "accepted_corroborators",
        "sender_decision",
        "device_ownership",
        "device_trust",
    ]

    calls = runtime["verification_calls"]

    if scenario == "verifier_unavailable":

        assert len(calls) == 1

        submitted, binding, verification = calls[0]

        assert submitted is proof

        assert binding.response == response

        assert binding.request_id == request["requestId"]

        assert binding.member_id == member["memberId"]

        assert binding.device_id == inputs[
            "authenticated_device_id"
        ]

        assert binding.context_version == 0

        assert type(verification) is ProofVerificationResult

        assert verification.status == "UNAVAILABLE"

        assert verification.reason_code == (
            "MIDNIGHT_NOT_CONFIGURED"
        )

        assert verification.verification_mode == (
            "REAL_MIDNIGHT"
        )

        assert verification.proof_ref is None

        assert result.proof_status == "UNAVAILABLE"

        assert result.verification is verification

        print(
            "3C10 actual verifier boundary:",
            response,
            "UNAVAILABLE",
        )

    else:
        assert calls == []

        assert result.verification is None

        print(
            "3C10 pre-verification refusal:",
            expected_reason,
            "PASS",
        )

    assert runtime["snapshot"]() == (
        runtime["initial_snapshot"]
    )



# ==================================================
# 79.8A.3C.11
#
# Actual native policy adapter.
# Controlled credential foundation.
# Controlled proof engine.
#
# NOT genuine cryptographic proof verification.
# ==================================================

@pytest.mark.parametrize(
    "response, scenario",
    [
        ("SUPPORTS_REQUEST", "valid"),
        ("RAISES_CONCERN", "valid"),
        ("SUPPORTS_REQUEST", "missing"),
        ("RAISES_CONCERN", "invalid"),
        ("SUPPORTS_REQUEST", "inactive"),
        ("RAISES_CONCERN", "unsupported_version"),
    ],
)
def test_3c11_controlled_native_stage_one(
    authoritative_eligibility_runtime_3c10,
    stage_one_context,
    stage_one_dependencies,
    monkeypatch,
    response,
    scenario,
):
    import base64
    import hashlib

    from policy.services import eligibility_service as policy

    from policy.midnight.policy_verifier import (
        NativePolicyVerifier,
    )

    from policy.models.proof import (
        MidnightProofSubmission,
        ProofVerificationResult,
        bound_proof_digest,
    )

    from policy.midnight.context import context_digest

    service = stage_one_service

    runtime = authoritative_eligibility_runtime_3c10

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    read_connection, member = stage_one_dependencies

    received = inputs["received_at"]

    raw_proof = b"3c11-controlled-engine-not-genuine-proof"

    encoded_proof = base64.b64encode(
        raw_proof
    ).decode("ascii")

    expected_digest = hashlib.sha256(
        raw_proof
    ).hexdigest()

    proof = MidnightProofSubmission(
        proof=encoded_proof,
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge[
            "challengeCommitment"
        ],
        policy_version=request["policyVersion"],
        response=response,
    )

    inputs = dict(inputs)
    inputs["response"] = response
    inputs["proof"] = proof

    prepared = service._prepare_corroboration_stage_one(
        **inputs
    )

    assert prepared["response"] == response
    assert prepared["member"] == member
    assert prepared["received_at"] is received

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        read_connection.execute("SELECT 1")

    credential = {
        "credentialId": "credential_3c11_controlled",
        "memberId": member["memberId"],
        "credentialCommitment": "c" * 64,
        "commitmentVersion": 1,
        "credentialVersion": 2,
        "status": "ACTIVE",
    }

    if scenario == "inactive":
        credential["status"] = "REVOKED"

    if scenario == "unsupported_version":
        credential["commitmentVersion"] = 99

    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(
            self,
            member_id,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert member_id == member["memberId"]

            credential_calls.append(
                ("lookup", connection)
            )

            if scenario == "missing":
                return None

            return dict(credential)

        def is_credential_valid_at(
            self,
            credential_id,
            checked_at,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert credential_id == credential[
                "credentialId"
            ]

            assert checked_at == received

            assert credential_calls[0][1] is connection

            credential_calls.append(
                ("validity", connection)
            )

            return scenario != "invalid"

    expected_context = {
        "circleId": request["circleId"],
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": member["memberId"],
        "deviceId": inputs["authenticated_device_id"],
        "action": "CORROBORATE",
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": challenge["challengeId"],
        "challengeCommitment": challenge[
            "challengeCommitment"
        ],
        "policyVersion": request["policyVersion"],
        "expiresAt": challenge["expiresAt"],
        "credentialId": credential["credentialId"],
        "commitmentVersion": 1,
        "credentialVersion": 2,
    }

    controlled_reference = (
        "proof_3c11_controlled_" + response.lower()
    )

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(
            self,
            *,
            context,
            commitment,
            proof,
        ):
            assert scenario == "valid"

            assert context == expected_context

            assert commitment == credential[
                "credentialCommitment"
            ]

            assert proof == encoded_proof

            engine_calls.append(
                (dict(context), commitment, proof)
            )

            return controlled_reference

    deps = policy.get_dependencies()

    native = NativePolicyVerifier(
        engine=ControlledEngine(),
        now=lambda: received,
        credential_registry=ControlledRegistry(),
    )

    # Reuse the configured actual policy service.
    # Replace only its test verifier dependency.
    # Do not manufacture EligibilityResult or
    # ProofVerificationResult objects.

    monkeypatch.setattr(
        deps,
        "verifier",
        native,
    )

    assert policy.get_dependencies().verifier is native

    assert deps.allowed_verification_modes == (
        frozenset({"REAL_MIDNIGHT"})
    )

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    original_check = dependencies["check_eligibility"]

    assert original_check is policy.check_eligibility

    def observe_check(**kwargs):
        assert kwargs["proof"] is proof
        assert kwargs["response"] == response
        assert kwargs["received_at"] is received

        assert kwargs["submission_id"] == (
            inputs["submission_id"]
        )

        result = original_check(**kwargs)

        observed.append(result)

        return result

    dependencies["check_eligibility"] = observe_check

    if scenario == "valid":

        live = service._authoritative_corroboration_stage_one(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
        )

        assert len(observed) == 1

        result = observed[0]

        assert result.eligible is True
        assert result.reason_code == "ELIGIBLE_CORROBORATOR"

        assert type(live) is ProofVerificationResult

        # Exact live object returned by actual
        # authoritative eligibility execution.

        assert result.verification is live

        assert live.status == "VERIFIED"
        assert live.reason_code is None
        assert live.proof_ref == controlled_reference

        assert live.verification_mode == "REAL_MIDNIGHT"

        assert live.verified_at == received

        binding = live.context_binding

        assert binding.context_version == 1

        assert binding.as_context() == expected_context

        assert binding.credential_id == credential[
            "credentialId"
        ]

        assert binding.credential_commitment == credential[
            "credentialCommitment"
        ]

        assert binding.commitment_version == 1
        assert binding.credential_version == 2

        assert binding.response == response

        assert live.proof_digest == expected_digest

        assert bound_proof_digest(
            proof.proof,
            binding,
        ) == expected_digest

        assert live.proof_digest != hashlib.sha256(
            encoded_proof.encode("utf-8")
        ).hexdigest()

        assert context_digest(
            binding.as_context()
        ) == context_digest(expected_context)

        assert len(engine_calls) == 1

        assert [
            item[0] for item in credential_calls
        ] == ["lookup", "validity"]

        print(
            "3C11 controlled native Stage 1:",
            response,
            "PASS",
        )

    else:

        with pytest.raises(
            service.CorroborationError
        ):
            service._authoritative_corroboration_stage_one(
                dependencies=dependencies,
                prepared=prepared,
                submitted_proof=proof,
            )

        assert len(observed) == 1

        result = observed[0]

        assert result.eligible is False

        assert result.reason_code == "PROOF_INVALID"

        assert result.verification is None

        assert engine_calls == []

        expected_calls = (
            ["lookup", "validity"]
            if scenario == "invalid"
            else ["lookup"]
        )

        assert [
            item[0] for item in credential_calls
        ] == expected_calls

        print(
            "3C11 credential refusal:",
            scenario,
            "PASS",
        )

    # The 3C10 fixture independently verifies
    # accepted policy/proof table preservation.

    assert runtime["snapshot"]() == (
        runtime["initial_snapshot"]
    )

    print("Genuine cryptographic verification: NOT CLAIMED")

@pytest.mark.parametrize(
    "response, scenario",
    [
        ("SUPPORTS_REQUEST", "valid"),
        ("RAISES_CONCERN", "valid"),
    ],
)
def test_3c12_native_durable_persistence(
    authoritative_durable_runtime_3c12,
    stage_one_context,
    stage_one_dependencies,
    monkeypatch,
    response,
    scenario,
):
    import base64
    import hashlib

    from policy.services import eligibility_service as policy

    from policy.midnight.policy_verifier import (
        NativePolicyVerifier,
    )

    from policy.models.proof import (
        MidnightProofSubmission,
        ProofVerificationResult,
        bound_proof_digest,
    )

    from policy.midnight.context import context_digest

    service = stage_one_service

    runtime = authoritative_durable_runtime_3c12

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    read_connection, member = stage_one_dependencies

    received = inputs["received_at"]

    raw_proof = b"3c11-controlled-engine-not-genuine-proof"

    encoded_proof = base64.b64encode(
        raw_proof
    ).decode("ascii")

    expected_digest = hashlib.sha256(
        raw_proof
    ).hexdigest()

    proof = MidnightProofSubmission(
        proof=encoded_proof,
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge[
            "challengeCommitment"
        ],
        policy_version=request["policyVersion"],
        response=response,
    )

    inputs = dict(inputs)
    inputs["response"] = response
    inputs["proof"] = proof

    prepared = service._prepare_corroboration_stage_one(
        **inputs
    )

    assert prepared["response"] == response
    assert prepared["member"] == member
    assert prepared["received_at"] is received

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        read_connection.execute("SELECT 1")

    credential = {
        "credentialId": "credential_3c11_controlled",
        "memberId": member["memberId"],
        "credentialCommitment": "c" * 64,
        "commitmentVersion": 1,
        "credentialVersion": 2,
        "status": "ACTIVE",
    }

    if scenario == "inactive":
        credential["status"] = "REVOKED"

    if scenario == "unsupported_version":
        credential["commitmentVersion"] = 99

    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(
            self,
            member_id,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert member_id == member["memberId"]

            credential_calls.append(
                ("lookup", connection)
            )

            if scenario == "missing":
                return None

            return dict(credential)

        def is_credential_valid_at(
            self,
            credential_id,
            checked_at,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert credential_id == credential[
                "credentialId"
            ]

            assert checked_at == received

            assert credential_calls[-1][0] == "lookup"
            assert credential_calls[-1][1] is connection

            credential_calls.append(
                ("validity", connection)
            )

            return scenario != "invalid"

    expected_context = {
        "circleId": request["circleId"],
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": member["memberId"],
        "deviceId": inputs["authenticated_device_id"],
        "action": "CORROBORATE",
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": challenge["challengeId"],
        "challengeCommitment": challenge[
            "challengeCommitment"
        ],
        "policyVersion": request["policyVersion"],
        "expiresAt": challenge["expiresAt"],
        "credentialId": credential["credentialId"],
        "commitmentVersion": 1,
        "credentialVersion": 2,
    }

    controlled_reference = (
        "proof_3c11_controlled_" + response.lower()
    )

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(
            self,
            *,
            context,
            commitment,
            proof,
        ):
            assert scenario == "valid"

            assert context == expected_context

            assert commitment == credential[
                "credentialCommitment"
            ]

            assert proof == encoded_proof

            engine_calls.append(
                (dict(context), commitment, proof)
            )

            return controlled_reference

    deps = policy.get_dependencies()

    native = NativePolicyVerifier(
        engine=ControlledEngine(),
        now=lambda: received,
        credential_registry=ControlledRegistry(),
    )

    # Reuse the configured actual policy service.
    # Replace only its test verifier dependency.
    # Do not manufacture EligibilityResult or
    # ProofVerificationResult objects.

    monkeypatch.setattr(
        deps,
        "verifier",
        native,
    )

    assert policy.get_dependencies().verifier is native

    assert deps.allowed_verification_modes == (
        frozenset({"REAL_MIDNIGHT"})
    )

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    original_check = dependencies["check_eligibility"]

    assert original_check is policy.check_eligibility

    def observe_check(**kwargs):
        assert kwargs["proof"] is proof
        assert kwargs["response"] == response
        assert kwargs["received_at"] is received

        assert kwargs["submission_id"] == (
            inputs["submission_id"]
        )

        result = original_check(**kwargs)

        observed.append(result)

        return result

    dependencies["check_eligibility"] = observe_check

    if scenario == "valid":

        live = service._authoritative_corroboration_stage_one(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
        )

        assert len(observed) == 1

        result = observed[0]

        assert result.eligible is True
        assert result.reason_code == "ELIGIBLE_CORROBORATOR"

        assert type(live) is ProofVerificationResult

        # Exact live object returned by actual
        # authoritative eligibility execution.

        assert result.verification is live

        assert live.status == "VERIFIED"
        assert live.reason_code is None
        assert live.proof_ref == controlled_reference

        assert live.verification_mode == "REAL_MIDNIGHT"

        assert live.verified_at == received

        binding = live.context_binding

        assert binding.context_version == 1

        assert binding.as_context() == expected_context

        assert binding.credential_id == credential[
            "credentialId"
        ]

        assert binding.credential_commitment == credential[
            "credentialCommitment"
        ]

        assert binding.commitment_version == 1
        assert binding.credential_version == 2

        assert binding.response == response

        assert live.proof_digest == expected_digest

        assert bound_proof_digest(
            proof.proof,
            binding,
        ) == expected_digest

        assert live.proof_digest != hashlib.sha256(
            encoded_proof.encode("utf-8")
        ).hexdigest()

        assert context_digest(
            binding.as_context()
        ) == context_digest(expected_context)

        assert len(engine_calls) == 1

        assert [
            item[0] for item in credential_calls
        ] == ["lookup", "validity"]

        print(
            "3C11 controlled native Stage 1:",
            response,
            "PASS",
        )

    else:

        with pytest.raises(
            service.CorroborationError
        ):
            service._authoritative_corroboration_stage_one(
                dependencies=dependencies,
                prepared=prepared,
                submitted_proof=proof,
            )

        assert len(observed) == 1

        result = observed[0]

        assert result.eligible is False

        assert result.reason_code == "PROOF_INVALID"

        assert result.verification is None

        assert engine_calls == []

        expected_calls = (
            ["lookup", "validity"]
            if scenario == "invalid"
            else ["lookup"]
        )

        assert [
            item[0] for item in credential_calls
        ] == expected_calls

        print(
            "3C11 credential refusal:",
            scenario,
            "PASS",
        )

    # The 3C10 fixture independently verifies
    # accepted policy/proof table preservation.

    assert runtime["snapshot"]() == (
        runtime["initial_snapshot"]
    )

    # Existing Stage 1 checks above remain intact.
    # Persistence starts only after their success.

    from functools import partial

    from policy.models.policy_models import StoredProofRecord

    from policy.midnight.proof_engine import (
        VERIFIER_KEY_SHA256,
    )

    from policy.repositories import (
        policy_repository as repository,
    )

    assert scenario == "valid"

    submission_id = prepared["submission_id"]

    assert dependencies["save_proof_record"] is (
        policy.save_proof_record
    )

    assert repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    ) is None

    def policy_rows():
        connection = deps.get_connection()

        try:
            return connection.execute(
                "SELECT * FROM policy_decisions ORDER BY rowid"
            ).fetchall()
        finally:
            connection.close()

    original_policy_rows = policy_rows()

    stored = (
        service._authoritative_corroboration_proof_persistence(
            dependencies=dependencies,
            submission_id=submission_id,
            received_at=received,
            submitted_proof=proof,
            verification_result=live,
            prepared=prepared,
        )
    )

    assert type(stored) is StoredProofRecord

    assert stored.submission_id == submission_id
    assert stored.received_at == received
    assert stored.verified_at == live.verified_at
    assert stored.proof == encoded_proof
    assert stored.proof_ref == controlled_reference
    assert stored.proof_digest == expected_digest
    assert stored.verification_status == "VERIFIED"
    assert stored.verification_mode == "REAL_MIDNIGHT"

    assert stored.context_binding == live.context_binding

    assert stored.context_binding.context_version == 1

    assert stored.context_digest == context_digest(
        expected_context
    )

    assert stored.verifier_key_sha256 == VERIFIER_KEY_SHA256

    # Independent reads, not the persistence return value.

    by_submission = repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    )

    by_reference = repository.get_proof_by_ref(
        controlled_reference,
        connection=None,
    )

    assert by_submission == stored
    assert by_reference == stored

    assert service._validate_stored_corroboration_proof(
        stored_proof=by_submission,
        submission_id=submission_id,
        received_at=received,
        submitted_proof=proof,
    ) == stored

    # Stage 1 proof persistence must not create
    # an accepted policy decision.

    assert policy_rows() == original_policy_rows

    print(
        "3C12 actual durable persistence:",
        response,
        "PASS",
    )

    # --------------------------------------------------
    # PART C: Existing durable proof plus fresh live
    # verification, through the actual P4 orchestrator.
    #
    # This validator is controlled and test-only.
    # It is not the final production stored-context
    # validator.
    # --------------------------------------------------

    context_checks = []

    def validate_controlled_context(
        *,
        stored_proof,
        prepared,
    ):
        assert type(stored_proof) is StoredProofRecord

        assert prepared["submission_id"] == submission_id

        assert prepared["received_at"] == received

        assert prepared["response"] == response

        assert prepared["member"]["memberId"] == (
            expected_context["corroboratorId"]
        )

        assert prepared["authenticated_device_id"] == (
            expected_context["deviceId"]
        )

        assert stored_proof.context_binding.as_context() == (
            expected_context
        )

        assert stored_proof.context_digest == (
            context_digest(expected_context)
        )

        assert stored_proof.verifier_key_sha256 == (
            VERIFIER_KEY_SHA256
        )

        assert stored_proof.context_binding.credential_commitment == (
            credential["credentialCommitment"]
        )

        context_checks.append(stored_proof.proof_ref)

        return True

    original_identity = service._durable_proof_identity(
        stored
    )

    # Reconfigure the actual policy service.
    # Do not reconstruct the live verification object.

    policy.configure(deps)

    durable, fresh_live = (
        service._prepare_durable_corroboration_proof(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
            verify_stage_one=partial(
                service._authoritative_corroboration_stage_one,
                dependencies=dependencies,
            ),
            persist_verified_proof=partial(
                service._authoritative_corroboration_proof_persistence,
                dependencies=dependencies,
            ),
            validate_stored_context=validate_controlled_context,
        )
    )

    assert type(fresh_live) is ProofVerificationResult

    assert fresh_live is not live

    assert len(observed) == 2

    assert observed[-1].verification is fresh_live

    assert fresh_live.context_binding == live.context_binding

    assert fresh_live.proof_digest == expected_digest

    assert fresh_live.proof_ref == controlled_reference

    assert len(engine_calls) == 2

    assert [
        item[0] for item in credential_calls
    ] == [
        "lookup",
        "validity",
        "lookup",
        "validity",
    ]

    assert credential_calls[0][1] is credential_calls[1][1]

    assert credential_calls[2][1] is credential_calls[3][1]

    assert credential_calls[0][1] is not credential_calls[2][1]

    print(
        "3C12 independent verification transactions:",
        response,
        "VALIDATED",
    )

    assert len(context_checks) == 3

    assert all(
        item == controlled_reference
        for item in context_checks
    )

    assert service._durable_proof_identity(
        durable
    ) == original_identity

    assert durable == stored

    assert repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    ) == stored

    assert repository.get_proof_by_ref(
        controlled_reference,
        connection=None,
    ) == stored

    assert policy_rows() == original_policy_rows

    print(
        "3C12 fresh live reverification:",
        response,
        "PASS",
    )

    print(
        "3C12 original durable identity:",
        response,
        "PRESERVED",
    )

    print(
        "3C12 accepted policy decisions:",
        response,
        "UNCHANGED",
    )


    print("Genuine cryptographic verification: NOT CLAIMED")

    # Immutable proof storage is intentionally retained.
    # No DELETE, UPDATE, trigger removal or database reset.

    before_tables = dict(runtime["initial_snapshot"])
    after_tables = dict(runtime["snapshot"]())

    assert set(before_tables) == set(after_tables)

    assert before_tables["stored_proofs"] == ()

    assert len(after_tables["stored_proofs"]) == 1

    assert {
        key: value
        for key, value in after_tables.items()
        if key != "stored_proofs"
    } == {
        key: value
        for key, value in before_tables.items()
        if key != "stored_proofs"
    }

    # Retrieve the retained record independently again.

    retained_by_submission = (
        repository.get_proof_by_submission_id(
            submission_id,
            connection=None,
        )
    )

    retained_by_reference = (
        repository.get_proof_by_ref(
            controlled_reference,
            connection=None,
        )
    )

    assert retained_by_submission == stored
    assert retained_by_reference == stored

    assert service._durable_proof_identity(
        retained_by_submission
    ) == original_identity

    assert policy_rows() == original_policy_rows

    print(
        "3C12 immutable proof retained:",
        response,
        "PASS",
    )

    print(
        "3C12 all other monitored tables:",
        response,
        "UNCHANGED",
    )

@pytest.fixture
def authoritative_durable_runtime_3c12(
    tmp_path,
    monkeypatch,
    stage_one_context,
):
    import dataclasses
    import importlib
    import sqlite3

    from collections.abc import Mapping
    from contextlib import contextmanager

    from policy.services import eligibility_service as policy
    from policy.services.wiring import init_policy_service
    from policy.services.verifier import UnconfiguredVerifier

    from policy.models.policy_models import MemberRecord

    from policy.repositories import policy_repository as repository

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    received = inputs["received_at"]

    db_path = tmp_path / "3c10-authoritative-policy.sqlite3"

    assert not db_path.exists()

    original_deps = policy._deps
    original_executor = policy._executor
    original_slots = policy._slots

    monkeypatch.setattr(policy, "_deps", None)
    monkeypatch.setattr(policy, "_executor", None)
    monkeypatch.setattr(policy, "_slots", None)

    opened = []
    events = []
    verification_calls = []

    controls = {
        "trusted": True,
        "accepted_ids": frozenset(),
    }

    def connect():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

        opened.append(conn)

        return conn

    @contextmanager
    def transaction():
        conn = connect()

        try:
            conn.execute("BEGIN IMMEDIATE")

            yield conn

            conn.commit()

        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise

        finally:
            conn.close()

    def check_connection(conn):
        assert conn is not None
        assert conn.in_transaction

        assert any(
            conn is item for item in opened
        )

    def check_request(request_id, connection):
        check_connection(connection)

        assert request_id == request["requestId"]

    class Requests:

        def get_request(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("request")

            return dict(request)

        def get_challenge_for_request(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("challenge")

            return dict(challenge)

        def get_waiting_timing_status(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("timing")

            return dict(lifecycle)

        def get_accepted_corroborator_ids(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("accepted_corroborators")

            return controls["accepted_ids"]

        def has_accepted_sender_decision(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("sender_decision")

            return False

    class Memberships:

        def get_member_by_id(
            self, member_id, connection=None
        ):
            check_connection(connection)

            assert member_id == "member_dilini"

            events.append("membership")

            return member_record

    class Devices:

        def device_belongs_to_user(
            self, device_id, user_id, connection=None
        ):
            check_connection(connection)

            assert device_id == inputs[
                "authenticated_device_id"
            ]

            assert user_id == inputs[
                "authenticated_user_id"
            ]

            events.append("device_ownership")

            return True

        def is_device_trusted_now(
            self, device_id, connection=None
        ):
            check_connection(connection)

            assert device_id == inputs[
                "authenticated_device_id"
            ]

            events.append("device_trust")

            return controls["trusted"]


        def is_circle_device_trusted_now(
            self, *, device_id, circle_id, connection=None
        ):
            assert circle_id == request["circleId"]
            return self.is_device_trusted_now(
                device_id, connection=connection
            )

    class Finalisations:

        def get_finalisation_record(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("finalisation")

            return None

    def snapshot():
        conn = connect()

        try:
            conn.execute("BEGIN")

            return tuple(
                (
                    table,
                    tuple(
                        tuple(row)
                        for row in conn.execute(
                            "SELECT * FROM " + table
                            + " ORDER BY rowid"
                        ).fetchall()
                    ),
                )
                for table in (
                    "policy_snapshots",
                    "policy_audit",
                    "stored_proofs",
                    "policy_decisions",
                )
            )

        finally:
            conn.rollback()
            conn.close()

    try:
        init_policy_service(
            memberships=Memberships(),
            devices=Devices(),
            requests=Requests(),
            finalisations=Finalisations(),
            now=lambda: received,
            get_connection=connect,
            transaction=transaction,
            verifier_mode="real",
        )

        deps = policy.get_dependencies()

        assert type(deps.verifier) is UnconfiguredVerifier

        assert deps.allowed_verification_modes == (
            frozenset({"REAL_MIDNIGHT"})
        )

        # Use the actual frozen policy factory.

        module = importlib.import_module(
            'policy.services.policy_config_service'
        )

        factory = getattr(
            module,
            'default_policy',
        )

        settings = factory(request["circleId"])

        if not isinstance(settings, Mapping):
            settings = settings.settings

        settings = dict(settings)

        assert settings["circle_id"] == request["circleId"]
        assert settings["policy_version"] == 1

        # Persist through the actual repository.
        # Do not replace policy lookup with a mock.

        with transaction() as conn:
            persisted = repository.save_policy_snapshot(
                conn,
                settings,
                received,
                changed_by="system",
            )

        with transaction() as conn:
            loaded = repository.get_policy_version(
                conn,
                request["circleId"],
                request["policyVersion"],
            )

            assert loaded is not None
            assert loaded.policy_version == 1
            assert loaded.settings == persisted.settings

        # Construct the actual membership model using
        # the requirements of the persisted policy.

        member_values = {
            "member_id": "member_dilini",
            "user_id": inputs["authenticated_user_id"],
            "circle_id": request["circleId"],
            "status": loaded.eligible_status,
            "roles": frozenset({loaded.required_role}),
            "permissions": frozenset({
                loaded.required_permission
            }),
        }

        required_fields = {
            field.name
            for field in dataclasses.fields(MemberRecord)
            if (
                field.init
                and field.default is dataclasses.MISSING
                and field.default_factory is dataclasses.MISSING
            )
        }

        assert required_fields.issubset(member_values), (
            "Unexpected required membership fields",
            required_fields - member_values.keys(),
        )

        member_record = MemberRecord(**member_values)

        original_verify = deps.verifier.verify

        # Observe the actual verifier without replacing
        # its result or changing its verification mode.

        def observe_verify(submission, binding):
            result = original_verify(
                submission,
                binding,
            )

            verification_calls.append(
                (submission, binding, result)
            )

            return result

        monkeypatch.setattr(
            deps.verifier,
            "verify",
            observe_verify,
        )

        initial = snapshot()

        assert initial[2:] == (
            ("stored_proofs", ()),
            ("policy_decisions", ()),
        )

        print("Actual persisted policy snapshot: VALIDATED")
        print("Actual membership model: VALIDATED")
        print("Native verifier: UNCONFIGURED")
        print("Simulated fallback: DISABLED")

        yield {
            "events": events,
            "controls": controls,
            "verification_calls": verification_calls,
            "snapshot": snapshot,
            "initial_snapshot": initial,
            "policy": loaded,
            "connect": connect,
        }

        before_tables = dict(initial)
        after_tables = dict(snapshot())

        assert set(before_tables) == set(after_tables)

        assert "stored_proofs" in before_tables
        assert before_tables["stored_proofs"] == ()

        assert len(after_tables["stored_proofs"]) == 1

        assert {
            key: value
            for key, value in after_tables.items()
            if key != "stored_proofs"
        } == {
            key: value
            for key, value in before_tables.items()
            if key != "stored_proofs"
        }

        print(
            "3C12 immutable fixture teardown:",
            "ONE DURABLE PROOF PRESERVED",
        )

    finally:
        executor = policy._executor

        try:
            if executor is not None:
                executor.shutdown(wait=True)

        finally:
            policy._deps = original_deps
            policy._executor = original_executor
            policy._slots = original_slots

            for conn in opened:
                conn.close()



# ==================================================
# 79.8A.3C13: Authoritative context and transaction
# continuity. No genuine cryptographic claim.
# ==================================================

@pytest.mark.parametrize(
    "operation_kind",
    ["success", "refusal", "commit_restart", "rollback_restart"],
)
def test_3c13_transaction_continuity(operation_kind):
    service = stage_one_service
    connection = stage_one_sqlite.connect(":memory:")

    connection.execute(
        "CREATE TABLE continuity_probe (value TEXT)"
    )
    connection.commit()
    connection.execute("BEGIN IMMEDIATE")

    try:
        connection.execute(
            "INSERT INTO continuity_probe VALUES ('caller')"
        )

        def operation():
            assert connection.in_transaction

            if operation_kind == "commit_restart":
                connection.commit()
                connection.execute("BEGIN IMMEDIATE")
                return True

            if operation_kind == "rollback_restart":
                connection.rollback()
                connection.execute("BEGIN IMMEDIATE")
                return True

            connection.execute(
                "INSERT INTO continuity_probe VALUES ('operation')"
            )

            if operation_kind == "refusal":
                raise ValueError("controlled refusal")

            return "completed"

        if operation_kind == "success":
            result = (
                service._call_in_uninterrupted_corroboration_transaction(
                    connection=connection,
                    operation=operation,
                )
            )

            assert result == "completed"
            assert connection.in_transaction

            assert connection.execute(
                "SELECT value FROM continuity_probe ORDER BY rowid"
            ).fetchall() == [
                ("caller",),
                ("operation",),
            ]

            connection.rollback()

            assert connection.execute(
                "SELECT COUNT(*) FROM continuity_probe"
            ).fetchone()[0] == 0

        elif operation_kind == "refusal":
            with pytest.raises(
                ValueError,
                match="controlled refusal",
            ):
                service._call_in_uninterrupted_corroboration_transaction(
                    connection=connection,
                    operation=operation,
                )

            assert connection.in_transaction

            assert connection.execute(
                "SELECT value FROM continuity_probe"
            ).fetchall() == [("caller",)]

        else:
            with pytest.raises(
                service.CorroborationDependencyError,
                match="transaction was interrupted",
            ):
                service._call_in_uninterrupted_corroboration_transaction(
                    connection=connection,
                    operation=operation,
                )


            # Prevention must preserve the original transaction.
            assert connection.in_transaction

            assert connection.execute(
                "SELECT value FROM continuity_probe ORDER BY rowid"
            ).fetchall() == [("caller",)]

            connection.rollback()

            assert connection.execute(
                "SELECT COUNT(*) FROM continuity_probe"
            ).fetchone()[0] == 0

    finally:
        if connection.in_transaction:
            connection.rollback()

        connection.close()


@pytest.mark.parametrize(
    "response, scenario",
    [
        ("SUPPORTS_REQUEST", "valid"),
        ("RAISES_CONCERN", "valid"),
    ],
)
def test_3c13_authoritative_stored_context(
    authoritative_durable_runtime_3c12,
    stage_one_context,
    stage_one_dependencies,
    monkeypatch,
    response,
    scenario,
):
    import base64
    import hashlib

    from policy.services import eligibility_service as policy

    from policy.midnight.policy_verifier import (
        NativePolicyVerifier,
    )

    from policy.models.proof import (
        MidnightProofSubmission,
        ProofVerificationResult,
        bound_proof_digest,
    )

    from policy.midnight.context import context_digest

    service = stage_one_service

    runtime = authoritative_durable_runtime_3c12

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    read_connection, member = stage_one_dependencies

    received = inputs["received_at"]

    raw_proof = b"3c11-controlled-engine-not-genuine-proof"

    encoded_proof = base64.b64encode(
        raw_proof
    ).decode("ascii")

    expected_digest = hashlib.sha256(
        raw_proof
    ).hexdigest()

    proof = MidnightProofSubmission(
        proof=encoded_proof,
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge[
            "challengeCommitment"
        ],
        policy_version=request["policyVersion"],
        response=response,
    )

    inputs = dict(inputs)
    inputs["response"] = response
    inputs["proof"] = proof

    prepared = service._prepare_corroboration_stage_one(
        **inputs
    )

    assert prepared["response"] == response
    assert prepared["member"] == member
    assert prepared["received_at"] is received

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        read_connection.execute("SELECT 1")

    credential = {
        "credentialId": "credential_3c11_controlled",
        "memberId": member["memberId"],
        "credentialCommitment": "c" * 64,
        "commitmentVersion": 1,
        "credentialVersion": 2,
        "status": "ACTIVE",
    }

    if scenario == "inactive":
        credential["status"] = "REVOKED"

    if scenario == "unsupported_version":
        credential["commitmentVersion"] = 99

    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(
            self,
            member_id,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert member_id == member["memberId"]

            credential_calls.append(
                ("lookup", connection)
            )

            if scenario == "missing":
                return None

            return dict(credential)

        def is_credential_valid_at(
            self,
            credential_id,
            checked_at,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert credential_id == credential[
                "credentialId"
            ]

            assert checked_at == received

            assert credential_calls[-1][0] == "lookup"
            assert credential_calls[-1][1] is connection

            credential_calls.append(
                ("validity", connection)
            )

            return scenario != "invalid"

    expected_context = {
        "circleId": request["circleId"],
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": member["memberId"],
        "deviceId": inputs["authenticated_device_id"],
        "action": "CORROBORATE",
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": challenge["challengeId"],
        "challengeCommitment": challenge[
            "challengeCommitment"
        ],
        "policyVersion": request["policyVersion"],
        "expiresAt": challenge["expiresAt"],
        "credentialId": credential["credentialId"],
        "commitmentVersion": 1,
        "credentialVersion": 2,
    }

    controlled_reference = (
        "proof_3c11_controlled_" + response.lower()
    )

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(
            self,
            *,
            context,
            commitment,
            proof,
        ):
            assert scenario == "valid"

            assert context == expected_context

            assert commitment == credential[
                "credentialCommitment"
            ]

            assert proof == encoded_proof

            engine_calls.append(
                (dict(context), commitment, proof)
            )

            return controlled_reference

    deps = policy.get_dependencies()

    native = NativePolicyVerifier(
        engine=ControlledEngine(),
        now=lambda: received,
        credential_registry=ControlledRegistry(),
    )

    # Reuse the configured actual policy service.
    # Replace only its test verifier dependency.
    # Do not manufacture EligibilityResult or
    # ProofVerificationResult objects.

    monkeypatch.setattr(
        deps,
        "verifier",
        native,
    )

    assert policy.get_dependencies().verifier is native

    assert deps.allowed_verification_modes == (
        frozenset({"REAL_MIDNIGHT"})
    )

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    original_check = dependencies["check_eligibility"]

    assert original_check is policy.check_eligibility

    def observe_check(**kwargs):
        assert kwargs["proof"] is proof
        assert kwargs["response"] == response
        assert kwargs["received_at"] is received

        assert kwargs["submission_id"] == (
            inputs["submission_id"]
        )

        result = original_check(**kwargs)

        observed.append(result)

        return result

    dependencies["check_eligibility"] = observe_check

    if scenario == "valid":

        live = service._authoritative_corroboration_stage_one(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
        )

        assert len(observed) == 1

        result = observed[0]

        assert result.eligible is True
        assert result.reason_code == "ELIGIBLE_CORROBORATOR"

        assert type(live) is ProofVerificationResult

        # Exact live object returned by actual
        # authoritative eligibility execution.

        assert result.verification is live

        assert live.status == "VERIFIED"
        assert live.reason_code is None
        assert live.proof_ref == controlled_reference

        assert live.verification_mode == "REAL_MIDNIGHT"

        assert live.verified_at == received

        binding = live.context_binding

        assert binding.context_version == 1

        assert binding.as_context() == expected_context

        assert binding.credential_id == credential[
            "credentialId"
        ]

        assert binding.credential_commitment == credential[
            "credentialCommitment"
        ]

        assert binding.commitment_version == 1
        assert binding.credential_version == 2

        assert binding.response == response

        assert live.proof_digest == expected_digest

        assert bound_proof_digest(
            proof.proof,
            binding,
        ) == expected_digest

        assert live.proof_digest != hashlib.sha256(
            encoded_proof.encode("utf-8")
        ).hexdigest()

        assert context_digest(
            binding.as_context()
        ) == context_digest(expected_context)

        assert len(engine_calls) == 1

        assert [
            item[0] for item in credential_calls
        ] == ["lookup", "validity"]

        print(
            "3C11 controlled native Stage 1:",
            response,
            "PASS",
        )

    else:

        with pytest.raises(
            service.CorroborationError
        ):
            service._authoritative_corroboration_stage_one(
                dependencies=dependencies,
                prepared=prepared,
                submitted_proof=proof,
            )

        assert len(observed) == 1

        result = observed[0]

        assert result.eligible is False

        assert result.reason_code == "PROOF_INVALID"

        assert result.verification is None

        assert engine_calls == []

        expected_calls = (
            ["lookup", "validity"]
            if scenario == "invalid"
            else ["lookup"]
        )

        assert [
            item[0] for item in credential_calls
        ] == expected_calls

        print(
            "3C11 credential refusal:",
            scenario,
            "PASS",
        )

    # The 3C10 fixture independently verifies
    # accepted policy/proof table preservation.

    assert runtime["snapshot"]() == (
        runtime["initial_snapshot"]
    )

    # Existing Stage 1 checks above remain intact.
    # Persistence starts only after their success.

    from functools import partial

    from policy.models.policy_models import StoredProofRecord

    from policy.midnight.proof_engine import (
        VERIFIER_KEY_SHA256,
    )

    from policy.repositories import (
        policy_repository as repository,
    )

    assert scenario == "valid"

    submission_id = prepared["submission_id"]

    assert dependencies["save_proof_record"] is (
        policy.save_proof_record
    )

    assert repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    ) is None

    def policy_rows():
        connection = deps.get_connection()

        try:
            return connection.execute(
                "SELECT * FROM policy_decisions ORDER BY rowid"
            ).fetchall()
        finally:
            connection.close()

    original_policy_rows = policy_rows()

    stored = (
        service._authoritative_corroboration_proof_persistence(
            dependencies=dependencies,
            submission_id=submission_id,
            received_at=received,
            submitted_proof=proof,
            verification_result=live,
            prepared=prepared,
        )
    )

    assert type(stored) is StoredProofRecord

    assert stored.submission_id == submission_id
    assert stored.received_at == received
    assert stored.verified_at == live.verified_at
    assert stored.proof == encoded_proof
    assert stored.proof_ref == controlled_reference
    assert stored.proof_digest == expected_digest
    assert stored.verification_status == "VERIFIED"
    assert stored.verification_mode == "REAL_MIDNIGHT"

    assert stored.context_binding == live.context_binding

    assert stored.context_binding.context_version == 1

    assert stored.context_digest == context_digest(
        expected_context
    )

    assert stored.verifier_key_sha256 == VERIFIER_KEY_SHA256

    # Independent reads, not the persistence return value.

    by_submission = repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    )

    by_reference = repository.get_proof_by_ref(
        controlled_reference,
        connection=None,
    )

    assert by_submission == stored
    assert by_reference == stored

    assert service._validate_stored_corroboration_proof(
        stored_proof=by_submission,
        submission_id=submission_id,
        received_at=received,
        submitted_proof=proof,
    ) == stored

    # Stage 1 proof persistence must not create
    # an accepted policy decision.

    assert policy_rows() == original_policy_rows

    print(
        "3C12 actual durable persistence:",
        response,
        "PASS",
    )

    # --------------------------------------------------
    # PART C: Existing durable proof plus fresh live
    # verification, through the actual P4 orchestrator.
    #
    # This validator is controlled and test-only.
    # It is not the final production stored-context
    # validator.
    # --------------------------------------------------

    context_checks = []

    def validate_controlled_context(
        *,
        stored_proof,
        prepared,
    ):
        assert type(stored_proof) is StoredProofRecord

        assert prepared["submission_id"] == submission_id

        assert prepared["received_at"] == received

        assert prepared["response"] == response

        assert prepared["member"]["memberId"] == (
            expected_context["corroboratorId"]
        )

        assert prepared["authenticated_device_id"] == (
            expected_context["deviceId"]
        )

        assert stored_proof.context_binding.as_context() == (
            expected_context
        )

        assert stored_proof.context_digest == (
            context_digest(expected_context)
        )

        assert stored_proof.verifier_key_sha256 == (
            VERIFIER_KEY_SHA256
        )

        assert stored_proof.context_binding.credential_commitment == (
            credential["credentialCommitment"]
        )

        context_checks.append(stored_proof.proof_ref)

        return True


    def validate_combined_context(*, stored_proof, prepared):
        assert (
            service._validate_authoritative_stored_corroboration_context(
                stored_proof=stored_proof,
                prepared=prepared,
            )
            is True
        )

        return validate_controlled_context(
            stored_proof=stored_proof,
            prepared=prepared,
        )

    # Refuse altered prepared identities without modifying
    # the immutable stored record.

    import copy

    changes = (
        ("response",),
        ("authenticated_device_id",),
        ("authenticated_user_id",),
        ("submission_id",),
        ("member", "memberId"),
        ("member", "circleId"),
        ("request_context", "requestHash"),
        ("request_context", "requesterId"),
        ("request_context", "expectedSenderId"),
        ("request_context", "policyVersion"),
        ("challenge_context", "challengeId"),
        ("challenge_context", "challengeCommitment"),
        ("challenge_context", "expiresAt"),
    )

    for path in changes:
        altered = copy.deepcopy(prepared)

        target = altered

        for part in path[:-1]:
            target = target[part]

        field = path[-1]

        if field == "response":
            target[field] = (
                "RAISES_CONCERN"
                if response == "SUPPORTS_REQUEST"
                else "SUPPORTS_REQUEST"
            )

        elif field == "policyVersion":
            target[field] += 1

        else:
            target[field] = "3c13-conflicting-value"

        # Authoritative identity corruption and submitted
        # context mismatch are distinct refusal contracts.

        if path in {
            ("authenticated_user_id",),
            ("member", "circleId"),
        }:
            expected_exception = service.CorroborationDependencyError
            expected_message = "Prepared membership identity is inconsistent"

        elif path in {
            ("request_context", "requestHash"),
            ("request_context", "requesterId"),
            ("request_context", "expectedSenderId"),
        }:
            expected_exception = service.CorroborationDependencyError
            expected_message = "Prepared challenge identity is inconsistent"

        elif path == ("submission_id",):
            expected_exception = service.CorroborationError
            expected_message = "Stored corroboration submission identity mismatch"

        else:
            expected_exception = service.CorroborationError

            field_names = {
                ("response",): "response",
                ("authenticated_device_id",): "device_id",
                ("member", "memberId"): "member_id",
                ("request_context", "policyVersion"): "policy_version",
                ("challenge_context", "challengeId"): "challenge_id",
                ("challenge_context", "challengeCommitment"): "challenge_commitment",
                ("challenge_context", "expiresAt"): "expires_at",
            }

            assert path in field_names

            expected_message = (
                "Stored corroboration context mismatch: "
                + field_names[path]
            )

        with pytest.raises(
            expected_exception,
            match=expected_message,
        ) as refusal:
            service._validate_authoritative_stored_corroboration_context(
                stored_proof=stored,
                prepared=altered,
            )

        assert type(refusal.value) is expected_exception

        if expected_exception is service.CorroborationError:
            assert refusal.value.code == "INVALID_REQUEST"

        print("3C13 exact context refusal:", path, "PASS")

    assert (
        service._validate_authoritative_stored_corroboration_context(
            stored_proof=stored,
            prepared=prepared,
        )
        is True
    )

    print(
        "3C13 authoritative stored context:",
        response,
        "PASS",
    )

    original_identity = service._durable_proof_identity(
        stored
    )

    # Reconfigure the actual policy service.
    # Do not reconstruct the live verification object.

    policy.configure(deps)

    durable, fresh_live = (
        service._prepare_durable_corroboration_proof(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
            verify_stage_one=partial(
                service._authoritative_corroboration_stage_one,
                dependencies=dependencies,
            ),
            persist_verified_proof=partial(
                service._authoritative_corroboration_proof_persistence,
                dependencies=dependencies,
            ),
            validate_stored_context=validate_combined_context,
        )
    )

    assert type(fresh_live) is ProofVerificationResult

    assert fresh_live is not live

    assert len(observed) == 2

    assert observed[-1].verification is fresh_live

    assert fresh_live.context_binding == live.context_binding

    assert fresh_live.proof_digest == expected_digest

    assert fresh_live.proof_ref == controlled_reference

    assert len(engine_calls) == 2

    assert [
        item[0] for item in credential_calls
    ] == [
        "lookup",
        "validity",
        "lookup",
        "validity",
    ]

    assert credential_calls[0][1] is credential_calls[1][1]

    assert credential_calls[2][1] is credential_calls[3][1]

    assert credential_calls[0][1] is not credential_calls[2][1]

    print(
        "3C12 independent verification transactions:",
        response,
        "VALIDATED",
    )

    assert len(context_checks) == 3

    assert all(
        item == controlled_reference
        for item in context_checks
    )

    assert service._durable_proof_identity(
        durable
    ) == original_identity

    assert durable == stored

    assert repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    ) == stored

    assert repository.get_proof_by_ref(
        controlled_reference,
        connection=None,
    ) == stored

    assert policy_rows() == original_policy_rows

    print(
        "3C12 fresh live reverification:",
        response,
        "PASS",
    )

    print(
        "3C12 original durable identity:",
        response,
        "PRESERVED",
    )

    print(
        "3C12 accepted policy decisions:",
        response,
        "UNCHANGED",
    )


    print("Genuine cryptographic verification: NOT CLAIMED")


    # Use the actual Person 5 policy runtime and an independent
    # caller-owned write transaction.

    connection = runtime["connect"]()
    assert not connection.in_transaction
    assert connection.execute("PRAGMA query_only").fetchone()[0] == 0

    try:
        connection.execute("BEGIN IMMEDIATE")

        assert callable(dependencies["check_eligibility"])

        if "record_accepted_policy_decision" not in dependencies:
            dependencies["record_accepted_policy_decision"] = (
                policy.record_accepted_policy_decision
            )

        assert (
            dependencies["record_accepted_policy_decision"]
            is policy.record_accepted_policy_decision
        )

        assert callable(
            repository.get_accepted_policy_decision_by_submission_id
        )

        assert connection.in_transaction

        print("3C13 Stage 2 dependency preflight: PASS")

        eligibility = service._authoritative_corroboration_stage_two(
            dependencies=dependencies,
            context=prepared,
            submitted_proof=proof,
            stored_proof=durable,
            live_verification=fresh_live,
            require_preverified_proof=True,
            connection=connection,
        )

        assert eligibility.eligible is True
        assert eligibility.stage == "TRANSACTIONAL"
        assert eligibility.verification is fresh_live
        assert eligibility.response == response
        assert eligibility.submission_id == submission_id
        assert eligibility.proof_ref == stored.proof_ref
        assert eligibility.proof_digest == stored.proof_digest
        assert connection.in_transaction

        # Stage 2 must not invoke the engine again.
        assert len(engine_calls) == 2

        assert credential_calls[-2][1] is connection
        assert credential_calls[-1][1] is connection

        # Actual Person 5 policy persistence, followed by
        # rollback to preserve the proof-only fixture.

        decision_id = (
            service._authoritative_corroboration_policy_persistence(
                dependencies=dependencies,
                context=prepared,
                eligibility=eligibility,
                stored_proof=durable,
                accepted_at=received,
                connection=connection,
            )
        )

        record = repository.get_accepted_policy_decision_by_submission_id(
            submission_id,
            connection=connection,
        )

        assert record is not None
        assert record.policy_decision_id == decision_id
        assert record.response == response
        assert record.proof_ref == stored.proof_ref
        assert record.received_at == received
        assert record.accepted_at == received

        assert connection.in_transaction

        connection.rollback()

    finally:
        if connection.in_transaction:
            connection.rollback()

        connection.close()

    assert policy_rows() == original_policy_rows

    assert repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    ) == stored

    print(
        "3C13 actual transactional Stage 2:",
        response,
        "PASS",
    )

    print(
        "3C13 actual policy persistence and rollback:",
        response,
        "PASS",
    )

    # Immutable proof storage is intentionally retained.
    # No DELETE, UPDATE, trigger removal or database reset.

    before_tables = dict(runtime["initial_snapshot"])
    after_tables = dict(runtime["snapshot"]())

    assert set(before_tables) == set(after_tables)

    assert before_tables["stored_proofs"] == ()

    assert len(after_tables["stored_proofs"]) == 1

    assert {
        key: value
        for key, value in after_tables.items()
        if key != "stored_proofs"
    } == {
        key: value
        for key, value in before_tables.items()
        if key != "stored_proofs"
    }

    # Retrieve the retained record independently again.

    retained_by_submission = (
        repository.get_proof_by_submission_id(
            submission_id,
            connection=None,
        )
    )

    retained_by_reference = (
        repository.get_proof_by_ref(
            controlled_reference,
            connection=None,
        )
    )

    assert retained_by_submission == stored
    assert retained_by_reference == stored

    assert service._durable_proof_identity(
        retained_by_submission
    ) == original_identity

    assert policy_rows() == original_policy_rows

    print(
        "3C12 immutable proof retained:",
        response,
        "PASS",
    )

    print(
        "3C12 all other monitored tables:",
        response,
        "UNCHANGED",
    )



def test_3c14_authoritative_executor_owns_validator(monkeypatch):
    import inspect
    from unittest.mock import Mock
    from app import corroboration_service as service

    dependencies = {"controlled": object()}
    executor = Mock(return_value={"controlled": True})

    monkeypatch.setattr(
        service,
        "_load_corroboration_policy_dependencies",
        lambda: dependencies,
    )
    monkeypatch.setattr(
        service,
        "_execute_corroboration_acceptance",
        executor,
    )

    arguments = {
        "submission_id": object(),
        "received_at": object(),
        "authenticated_user_id": object(),
        "authenticated_device_id": object(),
        "request_id": object(),
        "response": object(),
        "proof": object(),
    }

    result = service._execute_authoritative_corroboration_acceptance(
        **arguments
    )

    assert result == {"controlled": True}
    executor.assert_called_once()

    forwarded = executor.call_args.kwargs

    for name, value in arguments.items():
        assert forwarded[name] is value

    assert forwarded["dependencies"] is dependencies

    assert forwarded["validate_stored_context"] is (
        service._validate_authoritative_stored_corroboration_context
    )

    expected = {
        "verify_stage_one":
            service._authoritative_corroboration_stage_one,
        "persist_verified_proof":
            service._authoritative_corroboration_proof_persistence,
        "verify_stage_two":
            service._authoritative_corroboration_stage_two,
        "persist_policy_acceptance":
            service._authoritative_corroboration_policy_persistence,
        "resolve_accepted_retry":
            service._resolve_authoritative_accepted_corroboration_retry,
    }

    for name, target in expected.items():
        assert forwarded[name].func is target
        assert forwarded[name].keywords["dependencies"] is dependencies

    assert forwarded["verify_stage_two"].keywords["submitted_proof"] is (
        arguments["proof"]
    )

    assert "validate_stored_context" not in inspect.signature(
        service._execute_authoritative_corroboration_acceptance
    ).parameters


def test_3c14_external_validator_override_refused(monkeypatch):
    from unittest.mock import Mock
    from app import corroboration_service as service

    loader = Mock()

    monkeypatch.setattr(
        service,
        "_load_corroboration_policy_dependencies",
        loader,
    )

    with pytest.raises(TypeError, match="validate_stored_context"):
        service._execute_authoritative_corroboration_acceptance(
            submission_id=None,
            received_at=None,
            authenticated_user_id=None,
            authenticated_device_id=None,
            request_id=None,
            response=None,
            proof=None,
            validate_stored_context=lambda **kwargs: True,
        )

    loader.assert_not_called()



@pytest.mark.parametrize(
    "operation_kind",
    [
        "commit",
        "rollback",
        "sql_commit",
        "sql_end",
        "sql_rollback",
        "cursor_commit",
        "cursor_rollback",
        "executescript",
        "swallowed_commit",
        "swallowed_rollback",
    ],
)
def test_3c15_transaction_prevention(operation_kind):
    service = stage_one_service
    connection = stage_one_sqlite.connect(":memory:")

    try:
        connection.execute(
            "CREATE TABLE policy_probe (id TEXT PRIMARY KEY)"
        )
        connection.execute(
            "CREATE TABLE evidence_probe (id TEXT PRIMARY KEY)"
        )
        connection.commit()

        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            "INSERT INTO policy_probe VALUES ('caller')"
        )

        def operation():
            connection.execute(
                "INSERT INTO evidence_probe VALUES ('dependency')"
            )

            operations = {
                "commit": lambda: connection.commit(),
                "rollback": lambda: connection.rollback(),
                "sql_commit": lambda: connection.execute("COMMIT"),
                "sql_end": lambda: connection.execute("END"),
                "sql_rollback": lambda: connection.execute("ROLLBACK"),
                "cursor_commit":
                    lambda: connection.cursor().execute("COMMIT"),
                "cursor_rollback":
                    lambda: connection.cursor().execute("ROLLBACK"),
                "executescript":
                    lambda: connection.executescript("COMMIT;"),
                "swallowed_commit": lambda: connection.commit(),
                "swallowed_rollback": lambda: connection.rollback(),
            }

            if operation_kind.startswith("swallowed_"):
                try:
                    operations[operation_kind]()
                except stage_one_sqlite.DatabaseError:
                    return "false success"

                raise AssertionError(
                    "Unauthorized transaction control succeeded"
                )

            return operations[operation_kind]()

        with pytest.raises(
            service.CorroborationDependencyError,
            match="unauthorized transaction control prevented",
        ):
            service._call_in_uninterrupted_corroboration_transaction(
                connection=connection,
                operation=operation,
            )

        assert connection.in_transaction

        assert connection.execute(
            "SELECT id FROM policy_probe"
        ).fetchall() == [("caller",)]

        # The existing savepoint must roll back dependency writes.
        assert connection.execute(
            "SELECT id FROM evidence_probe"
        ).fetchall() == []

        connection.rollback()

        assert not connection.in_transaction

        assert connection.execute(
            "SELECT id FROM policy_probe"
        ).fetchall() == []

    finally:
        connection.close()


def test_3c15_transaction_owner_can_commit():
    service = stage_one_service
    connection = stage_one_sqlite.connect(":memory:")

    try:
        connection.execute(
            "CREATE TABLE policy_probe (id TEXT PRIMARY KEY)"
        )
        connection.execute(
            "CREATE TABLE evidence_probe (id TEXT PRIMARY KEY)"
        )
        connection.commit()

        connection.execute("BEGIN IMMEDIATE")

        def operation():
            connection.execute("SAVEPOINT dependency_nested")

            connection.execute(
                "INSERT INTO policy_probe VALUES ('accepted')"
            )
            connection.execute(
                "INSERT INTO evidence_probe VALUES ('accepted')"
            )

            connection.execute(
                "RELEASE SAVEPOINT dependency_nested"
            )

            return "completed"

        assert (
            service._call_in_uninterrupted_corroboration_transaction(
                connection=connection,
                operation=operation,
            )
        ) == "completed"

        assert connection.in_transaction

        connection.commit()

        assert not connection.in_transaction

        for table in ("policy_probe", "evidence_probe"):
            assert connection.execute(
                "SELECT id FROM " + table
            ).fetchall() == [("accepted",)]

    finally:
        connection.close()



@pytest.mark.parametrize(
    "operation_kind",
    [
        "nested_success",
        "nested_commit",
        "nested_rollback",
        "after_nested_commit",
        "after_nested_rollback",
        "suppressed_nested_refusal",
    ],
)
def test_3c15c_nested_transaction_guard(operation_kind):
    service = stage_one_service
    connection = stage_one_sqlite.connect(":memory:")

    try:
        connection.execute(
            "CREATE TABLE boundary_probe (value TEXT)"
        )
        connection.commit()
        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            "INSERT INTO boundary_probe VALUES ('caller')"
        )

        def nested():
            connection.execute(
                "INSERT INTO boundary_probe VALUES ('nested')"
            )

            if operation_kind in {
                "nested_commit", "suppressed_nested_refusal"
            }:
                connection.commit()

            if operation_kind == "nested_rollback":
                connection.rollback()

            return "nested complete"

        def outer():
            try:
                service._call_in_uninterrupted_corroboration_transaction(
                    connection=connection,
                    operation=nested,
                )

            except service.CorroborationDependencyError:
                if operation_kind != "suppressed_nested_refusal":
                    raise

            if operation_kind == "after_nested_commit":
                connection.commit()

            if operation_kind == "after_nested_rollback":
                connection.rollback()

            return "outer complete"

        if operation_kind == "nested_success":
            assert (
                service._call_in_uninterrupted_corroboration_transaction(
                    connection=connection,
                    operation=outer,
                )
            ) == "outer complete"

            assert connection.execute(
                "SELECT value FROM boundary_probe ORDER BY rowid"
            ).fetchall() == [
                ("caller",),
                ("nested",),
            ]

            connection.commit()

        else:
            with pytest.raises(
                service.CorroborationDependencyError,
                match="unauthorized transaction control prevented",
            ):
                service._call_in_uninterrupted_corroboration_transaction(
                    connection=connection,
                    operation=outer,
                )

            assert connection.in_transaction

            assert connection.execute(
                "SELECT value FROM boundary_probe ORDER BY rowid"
            ).fetchall() == [("caller",)]

            connection.rollback()

            assert connection.execute(
                "SELECT COUNT(*) FROM boundary_probe"
            ).fetchone()[0] == 0

        assert service._corroboration_transaction_guards.get() == ()

    finally:
        connection.close()


@pytest.mark.parametrize(
    "stage",
    [
        "revalidate",
        "sign",
        "policy",
        "evidence",
        "deadline",
    ],
)
def test_3c15c_executor_boundary_prevents_commit(
    orchestration_case,
    stage,
):
    service = stage_one_service
    case = orchestration_case
    arguments = case["arguments"]

    attempted = []

    def forbidden_commit(**kwargs):
        connection = kwargs["connection"]

        assert connection.in_transaction

        attempted.append(stage)

        connection.commit()

        raise AssertionError(
            "Unauthorized acceptance commit succeeded"
        )

    if stage == "policy":
        arguments["persist_policy_acceptance"].side_effect = (
            forbidden_commit
        )

    else:
        case[stage].side_effect = forbidden_commit

    with pytest.raises(
        service.CorroborationDependencyError,
        match="unauthorized transaction control prevented",
    ):
        service._execute_corroboration_acceptance(
            **arguments
        )

    assert attempted == [stage]


@pytest.fixture
def authoritative_atomic_runtime_3c16(
    tmp_path,
    monkeypatch,
    stage_one_context,
):
    import dataclasses
    import importlib
    import sqlite3

    from collections.abc import Mapping
    from contextlib import contextmanager

    from policy.services import eligibility_service as policy
    from policy.services.wiring import init_policy_service
    from policy.services.verifier import UnconfiguredVerifier

    from policy.models.policy_models import MemberRecord

    from policy.repositories import policy_repository as repository

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    received = inputs["received_at"]

    db_path = tmp_path / "3c10-authoritative-policy.sqlite3"

    assert not db_path.exists()

    original_deps = policy._deps
    original_executor = policy._executor
    original_slots = policy._slots

    monkeypatch.setattr(policy, "_deps", None)
    monkeypatch.setattr(policy, "_executor", None)
    monkeypatch.setattr(policy, "_slots", None)

    opened = []
    events = []
    verification_calls = []

    controls = {
        "trusted": True,
        "accepted_ids": frozenset(),
    }

    def connect():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

        opened.append(conn)

        return conn

    @contextmanager
    def transaction():
        conn = connect()

        try:
            conn.execute("BEGIN IMMEDIATE")

            yield conn

            conn.commit()

        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise

        finally:
            conn.close()

    def check_connection(conn):
        assert conn is not None
        assert conn.in_transaction

        assert any(
            conn is item for item in opened
        )

    def check_request(request_id, connection):
        check_connection(connection)

        assert request_id == request["requestId"]

    class Requests:

        def get_request(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("request")

            return dict(request)

        def get_challenge_for_request(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("challenge")

            return dict(challenge)

        def get_waiting_timing_status(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("timing")

            return dict(lifecycle)

        def get_accepted_corroborator_ids(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("accepted_corroborators")

            return controls["accepted_ids"]

        def has_accepted_sender_decision(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("sender_decision")

            return False

    class Memberships:

        def get_member_by_id(
            self, member_id, connection=None
        ):
            check_connection(connection)

            assert member_id == "member_dilini"

            events.append("membership")

            return member_record

    class Devices:

        def device_belongs_to_user(
            self, device_id, user_id, connection=None
        ):
            check_connection(connection)

            assert device_id == inputs[
                "authenticated_device_id"
            ]

            assert user_id == inputs[
                "authenticated_user_id"
            ]

            events.append("device_ownership")

            return True

        def is_device_trusted_now(
            self, device_id, connection=None
        ):
            check_connection(connection)

            assert device_id == inputs[
                "authenticated_device_id"
            ]

            events.append("device_trust")

            return controls["trusted"]


        def is_circle_device_trusted_now(
            self, *, device_id, circle_id, connection=None
        ):
            assert circle_id == request["circleId"]
            return self.is_device_trusted_now(
                device_id, connection=connection
            )

    class Finalisations:

        def get_finalisation_record(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("finalisation")

            return None

    def snapshot():
        conn = connect()

        try:
            conn.execute("BEGIN")

            return tuple(
                (
                    table,
                    tuple(
                        tuple(row)
                        for row in conn.execute(
                            "SELECT * FROM " + table
                            + " ORDER BY rowid"
                        ).fetchall()
                    ),
                )
                for table in (
                    "policy_snapshots",
                    "policy_audit",
                    "stored_proofs",
                    "policy_decisions",
                )
            )

        finally:
            conn.rollback()
            conn.close()

    try:
        init_policy_service(
            memberships=Memberships(),
            devices=Devices(),
            requests=Requests(),
            finalisations=Finalisations(),
            now=lambda: received,
            get_connection=connect,
            transaction=transaction,
            verifier_mode="real",
        )

        deps = policy.get_dependencies()

        assert type(deps.verifier) is UnconfiguredVerifier

        assert deps.allowed_verification_modes == (
            frozenset({"REAL_MIDNIGHT"})
        )

        # Use the actual frozen policy factory.

        module = importlib.import_module(
            'policy.services.policy_config_service'
        )

        factory = getattr(
            module,
            'default_policy',
        )

        settings = factory(request["circleId"])

        if not isinstance(settings, Mapping):
            settings = settings.settings

        settings = dict(settings)

        assert settings["circle_id"] == request["circleId"]
        assert settings["policy_version"] == 1

        # Persist through the actual repository.
        # Do not replace policy lookup with a mock.

        with transaction() as conn:
            persisted = repository.save_policy_snapshot(
                conn,
                settings,
                received,
                changed_by="system",
            )

        with transaction() as conn:
            loaded = repository.get_policy_version(
                conn,
                request["circleId"],
                request["policyVersion"],
            )

            assert loaded is not None
            assert loaded.policy_version == 1
            assert loaded.settings == persisted.settings

        # Construct the actual membership model using
        # the requirements of the persisted policy.

        member_values = {
            "member_id": "member_dilini",
            "user_id": inputs["authenticated_user_id"],
            "circle_id": request["circleId"],
            "status": loaded.eligible_status,
            "roles": frozenset({loaded.required_role}),
            "permissions": frozenset({
                loaded.required_permission
            }),
        }

        required_fields = {
            field.name
            for field in dataclasses.fields(MemberRecord)
            if (
                field.init
                and field.default is dataclasses.MISSING
                and field.default_factory is dataclasses.MISSING
            )
        }

        assert required_fields.issubset(member_values), (
            "Unexpected required membership fields",
            required_fields - member_values.keys(),
        )

        member_record = MemberRecord(**member_values)

        original_verify = deps.verifier.verify

        # Observe the actual verifier without replacing
        # its result or changing its verification mode.

        def observe_verify(submission, binding):
            result = original_verify(
                submission,
                binding,
            )

            verification_calls.append(
                (submission, binding, result)
            )

            return result

        monkeypatch.setattr(
            deps.verifier,
            "verify",
            observe_verify,
        )

        initial = snapshot()

        assert initial[2:] == (
            ("stored_proofs", ()),
            ("policy_decisions", ()),
        )

        print("Actual persisted policy snapshot: VALIDATED")
        print("Actual membership model: VALIDATED")
        print("Native verifier: UNCONFIGURED")
        print("Simulated fallback: DISABLED")

        from app import corroboration_store as evidence_store
        with transaction() as evidence_connection:
            evidence_store.initialize_corroboration_tables(evidence_connection)
            assert evidence_connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0] == 1

            parents = (
                (
                    "requests",
                    "requestId",
                    request["requestId"],
                ),
                (
                    "circle_members",
                    "member_id",
                    "member_dilini",
                ),
                (
                    "devices",
                    "id",
                    inputs["authenticated_device_id"],
                ),
            )

            for table, column, identity in parents:
                exists = evidence_connection.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = ?",
                    (table,),
                ).fetchone()

                if exists is None:
                    evidence_connection.execute(
                        f"CREATE TABLE {table} "
                        f"({column} TEXT PRIMARY KEY)"
                    )

                    evidence_connection.execute(
                        f"INSERT INTO {table} ({column}) VALUES (?)",
                        (identity,),
                    )

                else:
                    existing = evidence_connection.execute(
                        f"SELECT 1 FROM {table} WHERE {column} = ?",
                        (identity,),
                    ).fetchone()

                    assert existing is not None, (
                        "Existing foundation table lacks fixture parent",
                        table,
                        identity,
                    )

            assert evidence_connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

            print("3C16 controlled foreign-key parents: VALIDATED")
            print("3C16 foreign-key enforcement: ENABLED")
        atomic_outcome = {'committed': False}
        yield {
            "events": events,
            "controls": controls,
            "verification_calls": verification_calls,
            "snapshot": snapshot,
            "initial_snapshot": initial,
            "policy": loaded,
            "connect": connect,
            "transaction": transaction,
            "atomic_outcome": atomic_outcome,
        }

        before_tables = dict(initial)
        after_tables = dict(snapshot())

        assert set(before_tables) == set(after_tables)

        assert "stored_proofs" in before_tables
        assert before_tables["stored_proofs"] == ()

        assert len(after_tables["stored_proofs"]) == 1

        excluded = {"stored_proofs"}

        if atomic_outcome["committed"]:
            excluded.add("policy_decisions")
            assert len(after_tables["policy_decisions"]) == 1

        assert {
            key: value
            for key, value in after_tables.items()
            if key not in excluded
        } == {
            key: value
            for key, value in before_tables.items()
            if key not in excluded
        }

        with transaction() as evidence_connection:
            count = evidence_connection.execute(
                "SELECT COUNT(*) FROM corroborations"
            ).fetchone()[0]

        assert count == int(atomic_outcome["committed"])

        print(
            "3C12 immutable fixture teardown:",
            "ONE DURABLE PROOF PRESERVED",
        )

    finally:
        executor = policy._executor

        try:
            if executor is not None:
                executor.shutdown(wait=True)

        finally:
            policy._deps = original_deps
            policy._executor = original_executor
            policy._slots = original_slots

            for conn in opened:
                conn.close()

@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
@pytest.mark.parametrize(
    "atomic_case",
    ["success", "evidence_failure", "credential_replacement"],
)
@pytest.mark.parametrize("scenario", ["valid"])
def test_3c16_actual_atomic_acceptance(
    authoritative_atomic_runtime_3c16,
    stage_one_context,
    stage_one_dependencies,
    monkeypatch,
    response,
    scenario,
    atomic_case,
):
    import base64
    import hashlib

    from policy.services import eligibility_service as policy

    from policy.midnight.policy_verifier import (
        NativePolicyVerifier,
    )

    from policy.models.proof import (
        MidnightProofSubmission,
        ProofVerificationResult,
        bound_proof_digest,
    )

    from policy.midnight.context import context_digest

    service = stage_one_service

    runtime = authoritative_atomic_runtime_3c16

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    read_connection, member = stage_one_dependencies

    received = inputs["received_at"]

    raw_proof = b"3c11-controlled-engine-not-genuine-proof"

    encoded_proof = base64.b64encode(
        raw_proof
    ).decode("ascii")

    expected_digest = hashlib.sha256(
        raw_proof
    ).hexdigest()

    proof = MidnightProofSubmission(
        proof=encoded_proof,
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge[
            "challengeCommitment"
        ],
        policy_version=request["policyVersion"],
        response=response,
    )

    inputs = dict(inputs)
    inputs["response"] = response
    inputs["proof"] = proof

    prepared = service._prepare_corroboration_stage_one(
        **inputs
    )

    assert prepared["response"] == response
    assert prepared["member"] == member
    assert prepared["received_at"] is received

    with pytest.raises(stage_one_sqlite.ProgrammingError):
        read_connection.execute("SELECT 1")

    credential = {
        "credentialId": "credential_3c11_controlled",
        "memberId": member["memberId"],
        "credentialCommitment": "c" * 64,
        "commitmentVersion": 1,
        "credentialVersion": 2,
        "status": "ACTIVE",
    }

    if scenario == "inactive":
        credential["status"] = "REVOKED"

    if scenario == "unsupported_version":
        credential["commitmentVersion"] = 99

    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(
            self,
            member_id,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert member_id == member["memberId"]

            credential_calls.append(
                ("lookup", connection)
            )

            if scenario == "missing":
                return None

            return dict(credential)

        def is_credential_valid_at(
            self,
            credential_id,
            checked_at,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert credential_id == credential[
                "credentialId"
            ]

            assert checked_at == received

            assert credential_calls[-1][0] == "lookup"
            assert credential_calls[-1][1] is connection

            credential_calls.append(
                ("validity", connection)
            )

            return scenario != "invalid"

    expected_context = {
        "circleId": request["circleId"],
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": member["memberId"],
        "deviceId": inputs["authenticated_device_id"],
        "action": "CORROBORATE",
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": challenge["challengeId"],
        "challengeCommitment": challenge[
            "challengeCommitment"
        ],
        "policyVersion": request["policyVersion"],
        "expiresAt": challenge["expiresAt"],
        "credentialId": credential["credentialId"],
        "commitmentVersion": 1,
        "credentialVersion": 2,
    }

    controlled_reference = (
        "proof_3c11_controlled_" + response.lower()
    )

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(
            self,
            *,
            context,
            commitment,
            proof,
        ):
            assert scenario == "valid"

            assert context == expected_context

            assert commitment == credential[
                "credentialCommitment"
            ]

            assert proof == encoded_proof

            engine_calls.append(
                (dict(context), commitment, proof)
            )

            return controlled_reference

    deps = policy.get_dependencies()

    native = NativePolicyVerifier(
        engine=ControlledEngine(),
        now=lambda: received,
        credential_registry=ControlledRegistry(),
    )

    # Reuse the configured actual policy service.
    # Replace only its test verifier dependency.
    # Do not manufacture EligibilityResult or
    # ProofVerificationResult objects.

    monkeypatch.setattr(
        deps,
        "verifier",
        native,
    )

    assert policy.get_dependencies().verifier is native

    assert deps.allowed_verification_modes == (
        frozenset({"REAL_MIDNIGHT"})
    )

    dependencies = dict(
        service._load_corroboration_policy_dependencies()
    )

    original_check = dependencies["check_eligibility"]

    assert original_check is policy.check_eligibility

    def observe_check(**kwargs):
        assert kwargs["proof"] is proof
        assert kwargs["response"] == response
        assert kwargs["received_at"] is received

        assert kwargs["submission_id"] == (
            inputs["submission_id"]
        )

        result = original_check(**kwargs)

        observed.append(result)

        return result

    dependencies["check_eligibility"] = observe_check

    if scenario == "valid":

        live = service._authoritative_corroboration_stage_one(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
        )

        assert len(observed) == 1

        result = observed[0]

        assert result.eligible is True
        assert result.reason_code == "ELIGIBLE_CORROBORATOR"

        assert type(live) is ProofVerificationResult

        # Exact live object returned by actual
        # authoritative eligibility execution.

        assert result.verification is live

        assert live.status == "VERIFIED"
        assert live.reason_code is None
        assert live.proof_ref == controlled_reference

        assert live.verification_mode == "REAL_MIDNIGHT"

        assert live.verified_at == received

        binding = live.context_binding

        assert binding.context_version == 1

        assert binding.as_context() == expected_context

        assert binding.credential_id == credential[
            "credentialId"
        ]

        assert binding.credential_commitment == credential[
            "credentialCommitment"
        ]

        assert binding.commitment_version == 1
        assert binding.credential_version == 2

        assert binding.response == response

        assert live.proof_digest == expected_digest

        assert bound_proof_digest(
            proof.proof,
            binding,
        ) == expected_digest

        assert live.proof_digest != hashlib.sha256(
            encoded_proof.encode("utf-8")
        ).hexdigest()

        assert context_digest(
            binding.as_context()
        ) == context_digest(expected_context)

        assert len(engine_calls) == 1

        assert [
            item[0] for item in credential_calls
        ] == ["lookup", "validity"]

        print(
            "3C11 controlled native Stage 1:",
            response,
            "PASS",
        )

    else:

        with pytest.raises(
            service.CorroborationError
        ):
            service._authoritative_corroboration_stage_one(
                dependencies=dependencies,
                prepared=prepared,
                submitted_proof=proof,
            )

        assert len(observed) == 1

        result = observed[0]

        assert result.eligible is False

        assert result.reason_code == "PROOF_INVALID"

        assert result.verification is None

        assert engine_calls == []

        expected_calls = (
            ["lookup", "validity"]
            if scenario == "invalid"
            else ["lookup"]
        )

        assert [
            item[0] for item in credential_calls
        ] == expected_calls

        print(
            "3C11 credential refusal:",
            scenario,
            "PASS",
        )

    # The 3C10 fixture independently verifies
    # accepted policy/proof table preservation.

    assert runtime["snapshot"]() == (
        runtime["initial_snapshot"]
    )

    # Existing Stage 1 checks above remain intact.
    # Persistence starts only after their success.

    from functools import partial

    from policy.models.policy_models import StoredProofRecord

    from policy.midnight.proof_engine import (
        VERIFIER_KEY_SHA256,
    )

    from policy.repositories import (
        policy_repository as repository,
    )

    assert scenario == "valid"

    submission_id = prepared["submission_id"]

    assert dependencies["save_proof_record"] is (
        policy.save_proof_record
    )

    assert repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    ) is None

    def policy_rows():
        connection = deps.get_connection()

        try:
            return connection.execute(
                "SELECT * FROM policy_decisions ORDER BY rowid"
            ).fetchall()
        finally:
            connection.close()

    original_policy_rows = policy_rows()

    stored = (
        service._authoritative_corroboration_proof_persistence(
            dependencies=dependencies,
            submission_id=submission_id,
            received_at=received,
            submitted_proof=proof,
            verification_result=live,
            prepared=prepared,
        )
    )

    assert type(stored) is StoredProofRecord

    assert stored.submission_id == submission_id
    assert stored.received_at == received
    assert stored.verified_at == live.verified_at
    assert stored.proof == encoded_proof
    assert stored.proof_ref == controlled_reference
    assert stored.proof_digest == expected_digest
    assert stored.verification_status == "VERIFIED"
    assert stored.verification_mode == "REAL_MIDNIGHT"

    assert stored.context_binding == live.context_binding

    assert stored.context_binding.context_version == 1

    assert stored.context_digest == context_digest(
        expected_context
    )

    assert stored.verifier_key_sha256 == VERIFIER_KEY_SHA256

    # Independent reads, not the persistence return value.

    by_submission = repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    )

    by_reference = repository.get_proof_by_ref(
        controlled_reference,
        connection=None,
    )

    assert by_submission == stored
    assert by_reference == stored

    assert service._validate_stored_corroboration_proof(
        stored_proof=by_submission,
        submission_id=submission_id,
        received_at=received,
        submitted_proof=proof,
    ) == stored

    # Stage 1 proof persistence must not create
    # an accepted policy decision.

    assert policy_rows() == original_policy_rows

    print(
        "3C12 actual durable persistence:",
        response,
        "PASS",
    )

    # --------------------------------------------------
    # PART C: Existing durable proof plus fresh live
    # verification, through the actual P4 orchestrator.
    #
    # This validator is controlled and test-only.
    # It is not the final production stored-context
    # validator.
    # --------------------------------------------------

    context_checks = []

    def validate_controlled_context(
        *,
        stored_proof,
        prepared,
    ):
        assert type(stored_proof) is StoredProofRecord

        assert prepared["submission_id"] == submission_id

        assert prepared["received_at"] == received

        assert prepared["response"] == response

        assert prepared["member"]["memberId"] == (
            expected_context["corroboratorId"]
        )

        assert prepared["authenticated_device_id"] == (
            expected_context["deviceId"]
        )

        assert stored_proof.context_binding.as_context() == (
            expected_context
        )

        assert stored_proof.context_digest == (
            context_digest(expected_context)
        )

        assert stored_proof.verifier_key_sha256 == (
            VERIFIER_KEY_SHA256
        )

        assert stored_proof.context_binding.credential_commitment == (
            credential["credentialCommitment"]
        )

        context_checks.append(stored_proof.proof_ref)

        return True


    def validate_combined_context(*, stored_proof, prepared):
        assert (
            service._validate_authoritative_stored_corroboration_context(
                stored_proof=stored_proof,
                prepared=prepared,
            )
            is True
        )

        return validate_controlled_context(
            stored_proof=stored_proof,
            prepared=prepared,
        )

    # Refuse altered prepared identities without modifying
    # the immutable stored record.

    import copy

    changes = (
        ("response",),
        ("authenticated_device_id",),
        ("authenticated_user_id",),
        ("submission_id",),
        ("member", "memberId"),
        ("member", "circleId"),
        ("request_context", "requestHash"),
        ("request_context", "requesterId"),
        ("request_context", "expectedSenderId"),
        ("request_context", "policyVersion"),
        ("challenge_context", "challengeId"),
        ("challenge_context", "challengeCommitment"),
        ("challenge_context", "expiresAt"),
    )

    for path in changes:
        altered = copy.deepcopy(prepared)

        target = altered

        for part in path[:-1]:
            target = target[part]

        field = path[-1]

        if field == "response":
            target[field] = (
                "RAISES_CONCERN"
                if response == "SUPPORTS_REQUEST"
                else "SUPPORTS_REQUEST"
            )

        elif field == "policyVersion":
            target[field] += 1

        else:
            target[field] = "3c13-conflicting-value"

        # Authoritative identity corruption and submitted
        # context mismatch are distinct refusal contracts.

        if path in {
            ("authenticated_user_id",),
            ("member", "circleId"),
        }:
            expected_exception = service.CorroborationDependencyError
            expected_message = "Prepared membership identity is inconsistent"

        elif path in {
            ("request_context", "requestHash"),
            ("request_context", "requesterId"),
            ("request_context", "expectedSenderId"),
        }:
            expected_exception = service.CorroborationDependencyError
            expected_message = "Prepared challenge identity is inconsistent"

        elif path == ("submission_id",):
            expected_exception = service.CorroborationError
            expected_message = "Stored corroboration submission identity mismatch"

        else:
            expected_exception = service.CorroborationError

            field_names = {
                ("response",): "response",
                ("authenticated_device_id",): "device_id",
                ("member", "memberId"): "member_id",
                ("request_context", "policyVersion"): "policy_version",
                ("challenge_context", "challengeId"): "challenge_id",
                ("challenge_context", "challengeCommitment"): "challenge_commitment",
                ("challenge_context", "expiresAt"): "expires_at",
            }

            assert path in field_names

            expected_message = (
                "Stored corroboration context mismatch: "
                + field_names[path]
            )

        with pytest.raises(
            expected_exception,
            match=expected_message,
        ) as refusal:
            service._validate_authoritative_stored_corroboration_context(
                stored_proof=stored,
                prepared=altered,
            )

        assert type(refusal.value) is expected_exception

        if expected_exception is service.CorroborationError:
            assert refusal.value.code == "INVALID_REQUEST"

        print("3C13 exact context refusal:", path, "PASS")

    assert (
        service._validate_authoritative_stored_corroboration_context(
            stored_proof=stored,
            prepared=prepared,
        )
        is True
    )

    print(
        "3C13 authoritative stored context:",
        response,
        "PASS",
    )

    original_identity = service._durable_proof_identity(
        stored
    )

    # Reconfigure the actual policy service.
    # Do not reconstruct the live verification object.

    policy.configure(deps)

    durable, fresh_live = (
        service._prepare_durable_corroboration_proof(
            dependencies=dependencies,
            prepared=prepared,
            submitted_proof=proof,
            verify_stage_one=partial(
                service._authoritative_corroboration_stage_one,
                dependencies=dependencies,
            ),
            persist_verified_proof=partial(
                service._authoritative_corroboration_proof_persistence,
                dependencies=dependencies,
            ),
            validate_stored_context=validate_combined_context,
        )
    )

    assert type(fresh_live) is ProofVerificationResult

    assert fresh_live is not live

    assert len(observed) == 2

    assert observed[-1].verification is fresh_live

    assert fresh_live.context_binding == live.context_binding

    assert fresh_live.proof_digest == expected_digest

    assert fresh_live.proof_ref == controlled_reference

    assert len(engine_calls) == 2

    assert [
        item[0] for item in credential_calls
    ] == [
        "lookup",
        "validity",
        "lookup",
        "validity",
    ]

    assert credential_calls[0][1] is credential_calls[1][1]

    assert credential_calls[2][1] is credential_calls[3][1]

    assert credential_calls[0][1] is not credential_calls[2][1]

    print(
        "3C12 independent verification transactions:",
        response,
        "VALIDATED",
    )

    assert len(context_checks) == 3

    assert all(
        item == controlled_reference
        for item in context_checks
    )

    assert service._durable_proof_identity(
        durable
    ) == original_identity

    assert durable == stored

    assert repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    ) == stored

    assert repository.get_proof_by_ref(
        controlled_reference,
        connection=None,
    ) == stored

    assert policy_rows() == original_policy_rows

    print(
        "3C12 fresh live reverification:",
        response,
        "PASS",
    )

    print(
        "3C12 original durable identity:",
        response,
        "PRESERVED",
    )

    print(
        "3C12 accepted policy decisions:",
        response,
        "UNCHANGED",
    )


    print("Genuine cryptographic verification: NOT CLAIMED")


    # Use the actual Person 5 policy runtime and an independent
    # caller-owned write transaction.


    from app import corroboration_store as evidence_store

    # Synchronize the Person 4 application clock with
    # the existing controlled Person 5 policy clock.
    monkeypatch.setattr(service, "now", lambda: received)

    assert service.now() == received

    accepted_timestamp = service.format_timestamp(received)

    assert (
        service.parse_timestamp(challenge["issuedAt"])
        <= received
        < service.parse_timestamp(challenge["expiresAt"])
    )

    print("3C16 synchronized acceptance clock: VALIDATED")

    payload = {
        "version": 1,
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": member["memberId"],
        "deviceId": inputs["authenticated_device_id"],
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": challenge["challengeId"],
        "challengeCommitment": challenge["challengeCommitment"],
        "policyVersion": request["policyVersion"],
        "signedAt": accepted_timestamp,
        "expiresAt": challenge["expiresAt"],
    }

    # Produce a real Ed25519 signature over RFC8785
    # canonical evidence using a test-only private key.
    import rfc8785
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    private_key = Ed25519PrivateKey.generate()

    signature_bytes = private_key.sign(
        rfc8785.dumps(payload)
    )

    private_key.public_key().verify(
        signature_bytes,
        rfc8785.dumps(payload),
    )

    signature = base64.b64encode(
        signature_bytes
    ).decode("ascii")

    verified_evidence = {
        "signedPayload": payload,
        "signature": signature,
        "corroboratorMemberId": member["memberId"],
        "receivedAt": accepted_timestamp,
        "verified": True,
    }

    assert callable(dependencies["check_eligibility"])

    if "record_accepted_policy_decision" not in dependencies:
        dependencies["record_accepted_policy_decision"] = (
            policy.record_accepted_policy_decision
        )

    assert (
        dependencies["record_accepted_policy_decision"]
        is policy.record_accepted_policy_decision
    )

    assert callable(
        repository.get_accepted_policy_decision_by_submission_id
    )

    original_credential = dict(credential)

    if atomic_case == "credential_replacement":
        credential["credentialId"] = (
            original_credential["credentialId"] + "_replacement"
        )

        credential["credentialVersion"] += 1
        credential["credentialCommitment"] = "d" * 64

    observed_decisions = []

    class ControlledEvidenceFailure(Exception):
        pass

    def perform_acceptance(connection):
        eligibility = service._authoritative_corroboration_stage_two(
            dependencies=dependencies,
            context=prepared,
            submitted_proof=proof,
            stored_proof=durable,
            live_verification=fresh_live,
            require_preverified_proof=True,
            connection=connection,
        )

        assert eligibility.eligible is True
        assert eligibility.verification is fresh_live

        decision_id = (
            service._authoritative_corroboration_policy_persistence(
                dependencies=dependencies,
                context=prepared,
                eligibility=eligibility,
                stored_proof=durable,
                accepted_at=received,
                connection=connection,
            )
        )

        observed_decisions.append(decision_id)

        record = repository.get_accepted_policy_decision_by_submission_id(
            submission_id,
            connection=connection,
        )

        assert record is not None
        assert record.policy_decision_id == decision_id
        assert record.response == response
        assert record.proof_ref == stored.proof_ref
        assert record.received_at == received
        assert record.accepted_at == received

        evidence = service._persist_accepted_corroboration_stage_two(
            context=prepared,
            verified_evidence=verified_evidence,
            policy_decision_id=decision_id,
            accepted_at=accepted_timestamp,
            connection=connection,
        )

        assert evidence["policyDecisionId"] == decision_id
        assert evidence["signedPayload"] == payload

        persisted = evidence_store.get_verified_corroborations(
            request["requestId"],
            connection=connection,
        )

        assert persisted == [evidence]

        assert connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0] == 1

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        print("3C16 actual evidence foreign keys: VALIDATED")

        if atomic_case == "evidence_failure":
            # Fail after both actual repositories have written.
            # The complete transaction must roll back.
            raise ControlledEvidenceFailure(
                "Controlled failure after actual evidence insertion"
            )

        return evidence

    def execute_transaction():
        with runtime["transaction"]() as connection:
            return service._call_in_uninterrupted_corroboration_transaction(
                connection=connection,
                operation=lambda: perform_acceptance(connection),
            )

    if atomic_case == "credential_replacement":
        with pytest.raises(service.CorroborationError):
            execute_transaction()

        assert observed_decisions == []

    elif atomic_case == "evidence_failure":
        with pytest.raises(
            ControlledEvidenceFailure,
            match="after actual evidence insertion",
        ):
            execute_transaction()

        assert len(observed_decisions) == 1

    else:
        assert atomic_case == "success"

        evidence = execute_transaction()

        runtime["atomic_outcome"]["committed"] = True

        assert len(observed_decisions) == 1

    # Independently retrieve committed state after the
    # acceptance transaction has finished.

    with runtime["transaction"]() as connection:
        record = repository.get_accepted_policy_decision_by_submission_id(
            submission_id,
            connection=connection,
        )

        evidence_rows = evidence_store.get_verified_corroborations(
            request["requestId"],
            connection=connection,
        )

        if atomic_case == "success":
            assert record is not None
            assert record.policy_decision_id == observed_decisions[0]
            assert evidence_rows == [evidence]
            assert evidence_rows[0]["policyDecisionId"] == (
                record.policy_decision_id
            )

        else:
            assert record is None
            assert evidence_rows == []

    retained = repository.get_proof_by_submission_id(
        submission_id,
        connection=None,
    )

    assert retained == stored

    assert service._durable_proof_identity(
        retained
    ) == original_identity

    assert repository.get_proof_by_ref(
        controlled_reference,
        connection=None,
    ) == stored

    # No additional proof-engine invocation during Stage 2.
    assert len(engine_calls) == 2

    print(
        "3C16 actual repository atomicity:",
        response,
        atomic_case,
        "PASS",
    )

    print("Original durable proof: PRESERVED")
    print("Genuine Midnight verification: NOT CLAIMED")


# 3C22: integrated historical credential regression coverage.

@pytest.mark.parametrize(
    "scenario",
    [
        "revoked_after_acceptance",
        "revoked_before_acceptance",
        "revoked_at_acceptance",
        "missing_lookup",
        "commitment_mismatch",
        "provider_failure",
    ],
)
def test_3c22_integrated_historical_credential(
    authoritative_historical_retry_3c6b,
    monkeypatch,
    scenario,
):
    from datetime import timedelta
    from app import credential_registry

    case = authoritative_historical_retry_3c6b
    service = case["service"]
    stored = case["stored"]
    decision = case["decision"]
    binding = stored.context_binding

    credential_id = binding.credential_id
    accepted_at = decision.accepted_at

    def snapshot():
        connection = service.database.get_connection()

        try:
            connection.execute("BEGIN")

            tables = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                ORDER BY name
                """
            ).fetchall()

            result = {}

            for row in tables:
                name = row[0]

                quoted = '"' + name.replace('"', '""') + '"'

                result[name] = sorted(
                    repr(tuple(item))
                    for item in connection.execute(
                        "SELECT * FROM " + quoted
                    ).fetchall()
                )

            return result

        finally:
            if connection.in_transaction:
                connection.rollback()

            connection.close()

    # Establish the original successful result before
    # changing the controlled historical condition.
    assert _run_historical_retry_3c6b(case) == case["expected"]

    if scenario in (
        "revoked_after_acceptance",
        "revoked_before_acceptance",
        "revoked_at_acceptance",
    ):
        offsets = {
            "revoked_after_acceptance": 10,
            "revoked_before_acceptance": -1,
            "revoked_at_acceptance": 0,
        }

        revoked_at = accepted_at + timedelta(
            seconds=offsets[scenario]
        )

        with service.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE member_credentials
                SET status = 'REVOKED',
                    revoked_at = ?
                WHERE credential_id = ?
                """,
                (
                    service.format_timestamp(revoked_at),
                    credential_id,
                ),
            )

            assert cursor.rowcount == 1

    elif scenario == "missing_lookup":
        monkeypatch.setattr(
            credential_registry,
            "get_credential_by_id",
            lambda *args, **kwargs: None,
        )

    elif scenario == "commitment_mismatch":
        original_lookup = (
            credential_registry.get_credential_by_id
        )

        def mismatched_lookup(*args, **kwargs):
            record = original_lookup(*args, **kwargs)

            assert record is not None

            return {
                **record,
                "credentialCommitment": "f" * 64,
            }

        monkeypatch.setattr(
            credential_registry,
            "get_credential_by_id",
            mismatched_lookup,
        )

    elif scenario == "provider_failure":
        def unavailable(*args, **kwargs):
            raise RuntimeError(
                "Controlled credential history failure"
            )

        monkeypatch.setattr(
            credential_registry,
            "get_credential_by_id",
            unavailable,
        )

    before = snapshot()

    if scenario == "revoked_after_acceptance":
        result = _run_historical_retry_3c6b(case)

        assert result == case["expected"]

        assert result["evidence"] == (
            case["expected"]["evidence"]
        )

    else:
        with pytest.raises(
            service.CorroborationDependencyError,
            match="Original credential history cannot be established",
        ):
            _run_historical_retry_3c6b(case)

    # Historical reconciliation must never rewrite the
    # accepted evidence, proof, policy or credential rows.
    assert snapshot() == before
