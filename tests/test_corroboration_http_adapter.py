import json


from datetime import datetime, timezone





import pytest


from starlette.responses import Response





from app import corroboration_service as service


from app import corroboration_http_adapter as http


from policy.models.proof import MidnightProofSubmission








@pytest.fixture


def arguments():


    request_id = "req_550e8400-e29b-41d4-a716-446655440000"





    return {


        "submission_id":


            "sub_550e8400-e29b-41d4-a716-446655440000",


        "received_at":


            datetime(2026, 11, 26, 10, 6, tzinfo=timezone.utc),


        "authenticated_user_id": "dilini",


        "authenticated_device_id": "device_dilini_01",


        "request_id": request_id,


        "response": "SUPPORTS_REQUEST",


        "proof": {


            "proof": "Y29udHJvbGxlZA==",


            "circle_id": "circle_test",


            "action": "CORROBORATE",


            "request_id": request_id,


            "request_hash": "a" * 64,


            "challenge_id": "challenge_test",


            "challenge_commitment": "b" * 64,


            "policy_version": 1,


            "response": "SUPPORTS_REQUEST",


        },


    }








def result_for(arguments):


    return {


        "success": True,


        "submissionId": arguments["submission_id"],


        "requestId": arguments["request_id"],


        "decision": "CORROBORATED",


        "response": arguments["response"],


        "evidence": _complete_evidence_3c20b(


            arguments, "controlled_policy_decision"


        ),


    }








def assert_refusal(result, status, code):


    assert isinstance(result, Response)


    assert result.status_code == status





    body = json.loads(result.body)





    assert set(body) == {"detail"}


    assert set(body["detail"]) == {"code", "message"}


    assert body["detail"]["code"] == code








@pytest.mark.parametrize(


    "response",


    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],


)


def test_3c17_original_context(arguments, monkeypatch, response):


    arguments["response"] = response


    arguments["proof"]["response"] = response





    events = []





    def session(**kwargs):


        assert kwargs == {


            "authenticated_user_id":


                arguments["authenticated_user_id"],


            "authenticated_device_id":


                arguments["authenticated_device_id"],


        }





        events.append("session")


        return True





    def execute(**kwargs):


        assert events == ["session"]





        assert type(kwargs["proof"]) is MidnightProofSubmission





        for key, value in arguments.items():


            if key != "proof":


                assert kwargs[key] == value





        assert kwargs["received_at"] is arguments["received_at"]





        for key, value in arguments["proof"].items():


            assert getattr(kwargs["proof"], key) == value





        events.append("executor_return")


        return result_for(arguments)





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        execute,


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=session


    )





    result = adapter(**arguments)





    assert result.status_code == 200


    assert json.loads(result.body) == result_for(arguments)


    assert events == ["session", "executor_return"]








@pytest.mark.parametrize(


    "value,status,code",


    [


        (False, 401, "UNAUTHENTICATED"),


        (None, 503, "DEPENDENCY_UNAVAILABLE"),


        (1, 503, "DEPENDENCY_UNAVAILABLE"),


        ("active", 503, "DEPENDENCY_UNAVAILABLE"),


    ],


)


def test_3c17_session_refusal(


    arguments, monkeypatch, value, status, code


):


    calls = []





    def forbidden(**kwargs):


        calls.append(kwargs)


        raise AssertionError("Executor reached")





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        forbidden,


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=lambda **kwargs: value


    )





    assert_refusal(adapter(**arguments), status, code)


    assert calls == []








def test_3c17_missing_session_authority():


    with pytest.raises(service.CorroborationDependencyError):


        http.build_corroboration_http_adapter(


            revalidate_session=None


        )








def test_3c17_session_failure(arguments, monkeypatch):


    calls = []





    def unavailable(**kwargs):


        raise RuntimeError("private session details")





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        lambda **kwargs: calls.append(kwargs),


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=unavailable


    )





    result = adapter(**arguments)





    assert_refusal(result, 503, "DEPENDENCY_UNAVAILABLE")


    assert b"private session" not in result.body


    assert calls == []








@pytest.mark.parametrize(


    "mutation,status,code",


    [


        ("missing", 422, "INVALID_SUBMISSION"),


        ("extra", 422, "INVALID_SUBMISSION"),


        ("wrong_type", 422, "INVALID_SUBMISSION"),


        ("action", 400, "INVALID_SUBMISSION_BINDING"),


        ("request", 400, "INVALID_SUBMISSION_BINDING"),


        ("response", 400, "INVALID_SUBMISSION_BINDING"),


        ("version_zero", 422, "INVALID_SUBMISSION"),


        ("version_bool", 422, "INVALID_SUBMISSION"),


        ("empty_proof", 422, "INVALID_SUBMISSION"),


        ("naive_time", 400, "INVALID_SUBMITTED_TIME"),


        ("fractional_time", 400, "INVALID_SUBMITTED_TIME"),


        ("empty_identity", 400, "INVALID_SUBMISSION_BINDING"),


    ],


)


def test_3c17_invalid_submission(


    arguments, monkeypatch, mutation, status, code


):


    proof = arguments["proof"]





    if mutation == "missing":


        del proof["response"]


    elif mutation == "extra":


        proof["credential"] = "unexpected"


    elif mutation == "wrong_type":


        arguments["proof"] = []


    elif mutation == "action":


        proof["action"] = "SEND"


    elif mutation == "request":


        proof["request_id"] = "wrong_request"


    elif mutation == "response":


        proof["response"] = "RAISES_CONCERN"


    elif mutation == "version_zero":


        proof["policy_version"] = 0


    elif mutation == "version_bool":


        proof["policy_version"] = True


    elif mutation == "empty_proof":


        proof["proof"] = ""


    elif mutation == "naive_time":


        arguments["received_at"] = arguments[


            "received_at"


        ].replace(tzinfo=None)


    elif mutation == "fractional_time":


        arguments["received_at"] = arguments[


            "received_at"


        ].replace(microsecond=1)


    elif mutation == "empty_identity":


        arguments["authenticated_device_id"] = ""





    calls = []





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        lambda **kwargs: calls.append(kwargs),


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=lambda **kwargs: True


    )





    assert_refusal(adapter(**arguments), status, code)


    assert calls == []








@pytest.mark.parametrize(


    "code,status,expected",


    [


        ("INVALID_REQUEST", 400, "INVALID_REQUEST"),


        ("INVALID_SIGNATURE", 400, "INVALID_SIGNATURE"),


        ("INVALID_SUBMITTED_TIME", 400, "INVALID_SUBMITTED_TIME"),


        ("INVALID_TIMESTAMP_ORDER", 400, "INVALID_TIMESTAMP_ORDER"),


        ("REQUEST_HASH_MISMATCH", 400, "REQUEST_HASH_MISMATCH"),


        ("CORROBORATION_BINDING_MISMATCH", 400, "INVALID_SUBMISSION_BINDING"),


        ("UNAUTHENTICATED", 401, "UNAUTHENTICATED"),


        ("ACCESS_DENIED", 403, "ACCESS_DENIED"),


        ("DEVICE_NOT_TRUSTED", 403, "DEVICE_NOT_TRUSTED"),


        ("NOT_A_MEMBER", 403, "NOT_A_MEMBER"),


        ("MEMBER_NOT_ACTIVE", 403, "MEMBER_NOT_ACTIVE"),


        ("REQUEST_NOT_FOUND", 404, "REQUEST_NOT_FOUND"),


        ("CHALLENGE_NOT_FOUND", 404, "CHALLENGE_NOT_FOUND"),


        ("DEVICE_NOT_FOUND", 404, "DEVICE_NOT_FOUND"),


        ("DUPLICATE_MEMBER", 409, "DUPLICATE_MEMBER"),


        ("DECISION_ALREADY_ACCEPTED", 409, "DECISION_ALREADY_ACCEPTED"),


        ("REQUEST_CANCELLED", 409, "REQUEST_CANCELLED"),


        ("CHALLENGE_ALREADY_USED", 409, "CHALLENGE_ALREADY_USED"),


        ("INVALID_REQUEST_STATUS", 409, "INVALID_REQUEST_STATUS"),


        ("CORROBORATION_LOCKED", 409, "CORROBORATION_LOCKED"),


        ("REQUEST_EXPIRED", 410, "REQUEST_EXPIRED"),


        ("CHALLENGE_EXPIRED", 410, "CHALLENGE_EXPIRED"),


        ("PROOF_INVALID", 422, "PROOF_INVALID"),


        ("PROOF_WRONG_CONTEXT", 422, "PROOF_WRONG_CONTEXT"),


        ("DEPENDENCY_UNAVAILABLE", 503, "DEPENDENCY_UNAVAILABLE"),


        ("VERIFIER_UNAVAILABLE", 503, "VERIFIER_UNAVAILABLE"),


        ("POLICY_NOT_FOUND", 503, "POLICY_NOT_FOUND"),


        ("INTEGRATION_PENDING", 503, "INTEGRATION_PENDING"),


        ("UNKNOWN_INTERNAL_REFUSAL", 500, "INTERNAL_ERROR"),


    ],


)


def test_3c17_domain_mapping(


    arguments, monkeypatch, code, status, expected


):


    def execute(**kwargs):


        raise service.CorroborationError(


            code,


            "private refusal details",


        )





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        execute,


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=lambda **kwargs: True


    )





    result = adapter(**arguments)





    assert_refusal(result, status, expected)


    assert b"private refusal" not in result.body








@pytest.mark.parametrize(


    "kind,status,code",


    [


        ("dependency", 503, "DEPENDENCY_UNAVAILABLE"),


        ("unexpected", 500, "INTERNAL_ERROR"),


    ],


)


def test_3c17_executor_failure(


    arguments, monkeypatch, kind, status, code


):


    def execute(**kwargs):


        if kind == "dependency":


            raise service.CorroborationDependencyError(


                "private database details"


            )





        raise RuntimeError("private database details")





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        execute,


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=lambda **kwargs: True


    )





    result = adapter(**arguments)





    assert_refusal(result, status, code)


    assert b"private database" not in result.body








@pytest.mark.parametrize(


    "mutation",


    [


        "none",


        "list",


        "missing_evidence",


        "false_success",


        "wrong_submission",


        "wrong_request",


        "wrong_response",


        "empty_decision",


        "invalid_evidence",


        "extra_field",


    ],


)


def test_3c17_invalid_success(arguments, monkeypatch, mutation):


    result = result_for(arguments)





    if mutation == "none":


        result = None


    elif mutation == "list":


        result = []


    elif mutation == "missing_evidence":


        del result["evidence"]


    elif mutation == "false_success":


        result["success"] = False


    elif mutation == "wrong_submission":


        result["submissionId"] = "wrong"


    elif mutation == "wrong_request":


        result["requestId"] = "wrong"


    elif mutation == "wrong_response":


        result["response"] = "RAISES_CONCERN"


    elif mutation == "empty_decision":


        result["decision"] = ""


    elif mutation == "invalid_evidence":


        result["evidence"] = None


    elif mutation == "extra_field":


        result["private"] = "unexpected"





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        lambda **kwargs: result,


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=lambda **kwargs: True


    )





    assert_refusal(


        adapter(**arguments),


        503,


        "INVALID_ACCEPTANCE_RESPONSE",


    )











def _complete_evidence_3c20b(arguments, policy_decision_id):


    """Controlled fixture only; never a production signing path."""


    import base64


    import rfc8785





    from datetime import timedelta





    from cryptography.hazmat.primitives.asymmetric.ed25519 import (


        Ed25519PrivateKey,


    )





    proof = arguments["proof"]





    def field(name):


        if isinstance(proof, dict):


            return proof[name]





        return getattr(proof, name)





    received = arguments["received_at"]





    timestamp = received.strftime("%Y-%m-%dT%H:%M:%SZ")





    expires = (


        received + timedelta(minutes=4)


    ).strftime("%Y-%m-%dT%H:%M:%SZ")





    payload = {


        "version": 1,


        "requestId": arguments["request_id"],


        "requestHash": field("request_hash"),


        "requesterId": "alex",


        "expectedSenderId": "mum",


        "corroboratorId": "member_dilini",


        "deviceId": arguments["authenticated_device_id"],


        "decision": "CORROBORATED",


        "response": arguments["response"],


        "challengeId": field("challenge_id"),


        "challengeCommitment": field("challenge_commitment"),


        "policyVersion": field("policy_version"),


        "signedAt": timestamp,


        "expiresAt": expires,


    }





    # Fixed synthetic test key ensures that repeated calls


    # to result_for(arguments) return identical evidence.


    key = Ed25519PrivateKey.from_private_bytes(


        bytes(range(32))


    )





    canonical = rfc8785.dumps(payload)





    signature = key.sign(canonical)





    key.public_key().verify(signature, canonical)





    return {


        "signedPayload": payload,


        "signature": base64.b64encode(


            signature


        ).decode("ascii"),


        "verified": True,


        "eligible": True,


        "receivedAt": timestamp,


        "acceptedAt": timestamp,


        "policyDecisionId": policy_decision_id,


    }











@pytest.mark.parametrize(


    "response",


    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],


)


@pytest.mark.parametrize(


    "mutation",


    [


        "wrong_decision",


        "missing_signature",


        "invalid_signature",


        "false_eligible",


        "wrong_device",


        "wrong_challenge",


        "wrong_policy",


        "wrong_payload_response",


        "expired_acceptance",


        "extra_evidence_field",


    ],


)


def test_3c20b_strict_http_refusal(


    arguments, monkeypatch, response, mutation


):


    arguments["response"] = response


    arguments["proof"]["response"] = response





    result = result_for(arguments)





    evidence = result["evidence"]


    signed = evidence["signedPayload"]





    if mutation == "wrong_decision":


        result["decision"] = "APPROVED"





    elif mutation == "missing_signature":


        del evidence["signature"]





    elif mutation == "invalid_signature":


        evidence["signature"] = "YQ=="





    elif mutation == "false_eligible":


        evidence["eligible"] = False





    elif mutation == "wrong_device":


        signed["deviceId"] = "other_device"





    elif mutation == "wrong_challenge":


        signed["challengeId"] = "other_challenge"





    elif mutation == "wrong_policy":


        signed["policyVersion"] = 2





    elif mutation == "wrong_payload_response":


        signed["response"] = (


            "RAISES_CONCERN"


            if response == "SUPPORTS_REQUEST"


            else "SUPPORTS_REQUEST"


        )





    elif mutation == "expired_acceptance":


        evidence["acceptedAt"] = signed["expiresAt"]





    elif mutation == "extra_evidence_field":


        evidence["unexpected"] = True





    else:


        raise AssertionError(mutation)





    calls = []





    def execute(**kwargs):


        calls.append(kwargs)


        return result





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        execute,


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=lambda **kwargs: True


    )





    assert_refusal(


        adapter(**arguments),


        503,


        "INVALID_ACCEPTANCE_RESPONSE",


    )





    assert len(calls) == 1














@pytest.mark.parametrize(


    "code,status,expected",


    [('BODY_TOO_LARGE', 413, 'BODY_TOO_LARGE'), ('CHALLENGE_NOT_AVAILABLE', 409, 'CHALLENGE_NOT_AVAILABLE'), ('DEVICE_NOT_TRUSTED_WHEN_SIGNED', 403, 'DEVICE_NOT_TRUSTED_WHEN_SIGNED'), ('DEVICE_PUBLIC_KEY_UNAVAILABLE', 503, 'DEVICE_PUBLIC_KEY_UNAVAILABLE'), ('INTERNAL_ERROR', 500, 'INTERNAL_ERROR'), ('INVALID_ACCEPTANCE_RESPONSE', 503, 'INVALID_ACCEPTANCE_RESPONSE'), ('INVALID_CHALLENGE_WINDOW', 400, 'INVALID_CHALLENGE_WINDOW'), ('INVALID_CORROBORATION_RESPONSE', 400, 'INVALID_CORROBORATION_RESPONSE'), ('INVALID_CORROBORATION_TIMESTAMP', 400, 'INVALID_CORROBORATION_TIMESTAMP'), ('INVALID_SIGNED_PAYLOAD', 400, 'INVALID_SIGNED_PAYLOAD'), ('INVALID_SUBMISSION', 422, 'INVALID_SUBMISSION'), ('INVALID_SUBMISSION_BINDING', 400, 'INVALID_SUBMISSION_BINDING'), ('MEMBERSHIP_CONTEXT_MISMATCH', 403, 'MEMBERSHIP_CONTEXT_MISMATCH'), ('MEMBERSHIP_NOT_ELIGIBLE_WHEN_SIGNED', 403, 'MEMBERSHIP_NOT_ELIGIBLE_WHEN_SIGNED'), ('REQUEST_CHALLENGE_TIME_MISMATCH', 400, 'REQUEST_CHALLENGE_TIME_MISMATCH'), ('SUBMISSION_CONTEXT_UNAVAILABLE', 503, 'SUBMISSION_CONTEXT_UNAVAILABLE'), ('UNAUTHORISED_SENDER', 403, 'UNAUTHORISED_SENDER'), ('UNSUPPORTED_MEDIA_TYPE', 415, 'UNSUPPORTED_MEDIA_TYPE')],


)


def test_3c20c_remaining_http_mappings(


    arguments, monkeypatch, code, status, expected


):


    calls = []





    def execute(**kwargs):


        calls.append(kwargs)





        raise service.CorroborationError(


            code,


            "private internal diagnostic",


        )





    monkeypatch.setattr(


        service,


        "_execute_authoritative_corroboration_acceptance",


        execute,


    )





    adapter = http.build_corroboration_http_adapter(


        revalidate_session=lambda **kwargs: True


    )





    result = adapter(**arguments)





    assert_refusal(result, status, expected)


    assert len(calls) == 1


    assert b"private internal diagnostic" not in result.body


    assert "evidence" not in json.loads(result.body)








@pytest.mark.parametrize(


    "code",


    [


        "",


        "UNRECOGNISED_POLICY_REASON",


        "private SQL diagnostic",


    ],


)


def test_3c20c_unknown_refusal_fail_closed(code):


    result = http._refusal(code)





    assert_refusal(


        result,


        500,


        "INTERNAL_ERROR",


    )





    assert b"private SQL diagnostic" not in result.body








def test_3c20c_all_literal_executor_codes_are_mapped():


    import ast


    from pathlib import Path





    tree = ast.parse(


        Path(service.__file__).read_text(


            encoding="utf-8-sig"


        )


    )





    known = (


        set(http.REFUSAL_STATUS)


        | set(http.ERROR_ALIASES)


    )





    discovered = set()





    for node in ast.walk(tree):


        if not isinstance(node, ast.Call):


            continue





        if not (


            isinstance(node.func, ast.Name)


            and node.func.id == "CorroborationError"


        ):


            continue





        value = node.args[0] if node.args else None





        if value is None:


            value = next(


                (


                    keyword.value


                    for keyword in node.keywords


                    if keyword.arg == "code"


                ),


                None,


            )





        if (


            isinstance(value, ast.Constant)


            and isinstance(value.value, str)


        ):


            discovered.add(value.value)





    assert discovered


    assert discovered <= known












# 3C20D.2 - Preserve authoritative refusal semantics.



import json as _json_3c20d



import pytest as _pytest_3c20d







from app import corroboration_service as _service_3c20d



from app import corroboration_http_adapter as _http_3c20d



from policy.models.policy_models import (



    EligibilityResult as _EligibilityResult_3c20d,



)











@_pytest_3c20d.mark.parametrize(



    "reason, expected_code, expected_status",



    [



        ("VERIFIER_UNAVAILABLE", "VERIFIER_UNAVAILABLE", 503),



        ("POLICY_NOT_FOUND", "POLICY_NOT_FOUND", 503),



        ("REQUEST_NOT_FOUND", "REQUEST_NOT_FOUND", 404),



        ("DECISION_ALREADY_ACCEPTED", "DECISION_ALREADY_ACCEPTED", 409),



        ("CORROBORATION_LOCKED", "CORROBORATION_LOCKED", 409),



        ("PROOF_INVALID", "PROOF_INVALID", 422),



        ("PROOF_WRONG_CONTEXT", "PROOF_WRONG_CONTEXT", 422),



        ("REQUEST_CANCELLED", "REQUEST_CANCELLED", 409),



        ("REQUEST_EXPIRED", "REQUEST_EXPIRED", 410),



        ("DUPLICATE_MEMBER", "DUPLICATE_MEMBER", 409),



        ("ACCESS_DENIED", "ACCESS_DENIED", 403),



        ("NOT_A_MEMBER", "ACCESS_DENIED", 403),



        ("UNKNOWN_PRIVATE_REASON", "ACCESS_DENIED", 403),



    ],



)



def test_3c20d2_authoritative_refusal_translation(



    reason, expected_code, expected_status



):



    result = _EligibilityResult_3c20d(



        eligible=False,



        reason_code=reason,



        policy_version=1,



    )







    with _pytest_3c20d.raises(



        _service_3c20d.CorroborationError



    ) as caught:



        _service_3c20d._require_authoritative_corroboration_eligibility(



            result,



            context={},



        )







    assert caught.value.code == expected_code







    response = _http_3c20d._refusal(



        caught.value.code



    )







    assert response.status_code == expected_status







    body = _json_3c20d.loads(response.body)







    assert body["detail"]["code"] == expected_code



    assert "UNKNOWN_PRIVATE_REASON" not in response.body.decode()






# 3C20D.3A - Independent transactional session boundary.

import sqlite3 as _sqlite_3c20d3
import pytest as _pytest_3c20d3

from app import corroboration_service as _svc_3c20d3

from app.corroboration_session_boundary import (
    require_transactional_session as _require_session_3c20d3,
)


@_pytest_3c20d3.fixture
def session_transaction_3c20d3():
    connection = _sqlite_3c20d3.connect(":memory:")

    connection.execute(
        "CREATE TABLE session_probe (value TEXT NOT NULL)"
    )

    connection.execute("BEGIN IMMEDIATE")

    try:
        yield connection

    finally:
        if connection.in_transaction:
            connection.rollback()

        connection.close()


def _invoke_session_3c20d3(connection, validator, **overrides):
    arguments = {
        "connection": connection,
        "validate_session": validator,
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
    }

    arguments.update(overrides)

    return _require_session_3c20d3(**arguments)


def test_3c20d3_valid_session(session_transaction_3c20d3):
    connection = session_transaction_3c20d3
    observed = []

    def validate(**kwargs):
        observed.append(kwargs)

        assert kwargs["connection"] is connection
        assert connection.in_transaction

        return True

    assert _invoke_session_3c20d3(
        connection, validate
    ) is True

    assert observed == [{
        "connection": connection,
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
    }]

    assert connection.in_transaction


def test_3c20d3_revoked_session(session_transaction_3c20d3):
    connection = session_transaction_3c20d3

    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationError
    ) as caught:
        _invoke_session_3c20d3(
            connection,
            lambda **kwargs: False,
        )

    assert caught.value.code == "UNAUTHENTICATED"
    assert connection.in_transaction


@_pytest_3c20d3.mark.parametrize(
    "invalid",
    [None, 0, 1, "true", {}, []],
)
def test_3c20d3_invalid_validator_result(
    session_transaction_3c20d3, invalid
):
    connection = session_transaction_3c20d3

    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationDependencyError
    ):
        _invoke_session_3c20d3(
            connection,
            lambda **kwargs: invalid,
        )

    assert connection.in_transaction


@_pytest_3c20d3.mark.parametrize(
    "validator",
    [None, False, "validator"],
)
def test_3c20d3_missing_validator(
    session_transaction_3c20d3, validator
):
    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationDependencyError
    ):
        _invoke_session_3c20d3(
            session_transaction_3c20d3,
            validator,
        )


def test_3c20d3_validator_exception(
    session_transaction_3c20d3
):
    def unavailable(**kwargs):
        raise RuntimeError("private authentication diagnostic")

    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationDependencyError
    ) as caught:
        _invoke_session_3c20d3(
            session_transaction_3c20d3,
            unavailable,
        )

    assert "private authentication diagnostic" not in str(
        caught.value
    )


def test_3c20d3_inactive_transaction(
    session_transaction_3c20d3
):
    connection = session_transaction_3c20d3
    connection.rollback()

    def forbidden(**kwargs):
        _pytest_3c20d3.fail(
            "Validator called without active transaction"
        )

    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationDependencyError
    ):
        _invoke_session_3c20d3(connection, forbidden)


@_pytest_3c20d3.mark.parametrize(
    "field,value",
    [
        ("authenticated_user_id", ""),
        ("authenticated_user_id", None),
        ("authenticated_device_id", ""),
        ("authenticated_device_id", " device "),
    ],
)
def test_3c20d3_invalid_identity(
    session_transaction_3c20d3, field, value
):
    def forbidden(**kwargs):
        _pytest_3c20d3.fail(
            "Validator called with invalid identity"
        )

    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationError
    ) as caught:
        _invoke_session_3c20d3(
            session_transaction_3c20d3,
            forbidden,
            **{field: value},
        )

    assert caught.value.code == "UNAUTHENTICATED"


@_pytest_3c20d3.mark.parametrize(
    "operation",
    ["commit", "rollback"],
)
@_pytest_3c20d3.mark.parametrize(
    "swallow",
    [False, True],
)
def test_3c20d3_transaction_interruption(
    session_transaction_3c20d3, operation, swallow
):
    connection = session_transaction_3c20d3

    def validate(**kwargs):
        connection.execute(
            "INSERT INTO session_probe VALUES ('candidate')"
        )

        try:
            getattr(connection, operation)()

        except _sqlite_3c20d3.DatabaseError:
            if not swallow:
                raise

        return True

    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationDependencyError
    ):
        _invoke_session_3c20d3(connection, validate)

    assert connection.in_transaction

    assert connection.execute(
        "SELECT COUNT(*) FROM session_probe"
    ).fetchone()[0] == 0


def test_3c20d3_refusal_rolls_back_callback_writes(
    session_transaction_3c20d3
):
    connection = session_transaction_3c20d3

    def validate(**kwargs):
        connection.execute(
            "INSERT INTO session_probe VALUES ('candidate')"
        )

        return False

    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationError
    ):
        _invoke_session_3c20d3(connection, validate)

    assert connection.execute(
        "SELECT COUNT(*) FROM session_probe"
    ).fetchone()[0] == 0

    assert connection.in_transaction



# 3C20D.3B - Controlled session-bound executor integration.

from contextlib import contextmanager as _contextmanager_3c20d3b


@_pytest_3c20d3.mark.parametrize(
    "path,valid",
    [
        ("initial", True),
        ("initial", False),
        ("concurrent", True),
        ("concurrent", False),
        ("transactional", True),
        ("transactional", False),
    ],
)
def test_3c20d3b_executor_session_paths(
    monkeypatch, path, valid
):
    service = _svc_3c20d3

    connections = []
    events = []
    durable = []

    def connect():
        connection = _sqlite_3c20d3.connect(":memory:")
        connections.append(connection)
        return connection

    @_contextmanager_3c20d3b
    def transaction():
        connection = connect()
        connection.execute("BEGIN IMMEDIATE")

        try:
            yield connection
            connection.commit()

        except BaseException:
            connection.rollback()
            raise

        finally:
            connection.close()

    monkeypatch.setattr(
        service.database, "get_connection", connect
    )

    monkeypatch.setattr(
        service.database, "transaction", transaction
    )

    monkeypatch.setattr(
        service,
        "validate_corroboration_submission_inputs",
        lambda **kwargs: None,
    )

    def prepare(**kwargs):
        events.append("prepare")

        if path == "concurrent":
            raise service.CorroborationError(
                "DUPLICATE_MEMBER",
                "Controlled concurrent acceptance",
            )

        return {"prepared": True}

    def prepare_durable(**kwargs):
        events.append("durable")
        durable.append("original-proof")
        return object(), object()

    monkeypatch.setattr(
        service,
        "_prepare_corroboration_stage_one",
        prepare,
    )

    monkeypatch.setattr(
        service,
        "_prepare_durable_corroboration_proof",
        prepare_durable,
    )

    def forbidden(**kwargs):
        _pytest_3c20d3.fail(
            "Unexpected new acceptance operation"
        )

    monkeypatch.setattr(
        service,
        "_revalidate_corroboration_stage_two",
        forbidden,
    )

    expected_lookup = 1 if path == "initial" else 2

    validation_count = 0
    resolver_count = 0

    def validator(**kwargs):
        nonlocal validation_count

        validation_count += 1

        connection = kwargs["connection"]

        assert connection.in_transaction
        assert kwargs["authenticated_user_id"] == "dilini"
        assert kwargs["authenticated_device_id"] == "device_dilini_01"

        events.append(
            ("validate", validation_count)
        )

        if validation_count == expected_lookup:
            return valid

        return True

    def resolver(**kwargs):
        nonlocal resolver_count

        resolver_count += 1

        assert kwargs["connection"].in_transaction

        assert events[-1] == (
            "validate", resolver_count
        )

        events.append(
            ("resolve", resolver_count)
        )

        if resolver_count == expected_lookup:
            return {"accepted": "original-evidence"}

        return None

    arguments = dict(
        submission_id="controlled-submission",
        received_at=object(),
        authenticated_user_id="dilini",
        authenticated_device_id="device_dilini_01",
        request_id="controlled-request",
        response="SUPPORTS_REQUEST",
        proof=object(),
        dependencies={},
        verify_stage_one=forbidden,
        persist_verified_proof=forbidden,
        validate_stored_context=forbidden,
        verify_stage_two=forbidden,
        persist_policy_acceptance=forbidden,
        resolve_accepted_retry=resolver,
    )

    if valid:
        result = (
            service._execute_session_bound_corroboration_acceptance(
                validate_session=validator,
                **arguments,
            )
        )

        assert result == {
            "accepted": "original-evidence"
        }

        assert resolver_count == expected_lookup

    else:
        with _pytest_3c20d3.raises(
            service.CorroborationError
        ) as caught:
            service._execute_session_bound_corroboration_acceptance(
                validate_session=validator,
                **arguments,
            )

        assert caught.value.code == "UNAUTHENTICATED"

        assert resolver_count == expected_lookup - 1

    assert validation_count == expected_lookup

    if path == "transactional":
        assert durable == ["original-proof"]

    else:
        assert durable == []

    for connection in connections:
        with _pytest_3c20d3.raises(
            _sqlite_3c20d3.ProgrammingError
        ):
            connection.execute("SELECT 1")


@_pytest_3c20d3.mark.parametrize(
    "validator", [None, False, "invalid"]
)
def test_3c20d3b_missing_session_fails_before_executor(
    monkeypatch, validator
):
    def forbidden(**kwargs):
        _pytest_3c20d3.fail(
            "Executor called without session validator"
        )

    monkeypatch.setattr(
        _svc_3c20d3,
        "_execute_corroboration_acceptance",
        forbidden,
    )

    with _pytest_3c20d3.raises(
        _svc_3c20d3.CorroborationDependencyError
    ):
        _svc_3c20d3._execute_session_bound_corroboration_acceptance(
            validate_session=validator
        )


def test_3c20d3b_request_local_validator_isolation(
    monkeypatch,
):
    service = _svc_3c20d3
    observed = []

    def resolver(**kwargs):
        return {"accepted": True}

    def execute(**kwargs):
        connection = _sqlite_3c20d3.connect(":memory:")
        connection.execute("BEGIN")

        try:
            return kwargs["resolve_accepted_retry"](
                connection=connection,
                authenticated_user_id="dilini",
                authenticated_device_id="device_dilini_01",
            )

        finally:
            connection.rollback()
            connection.close()

    monkeypatch.setattr(
        service,
        "_execute_corroboration_acceptance",
        execute,
    )

    def first(**kwargs):
        observed.append("first")
        return False

    def second(**kwargs):
        observed.append("second")
        return True

    arguments = {
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
        "resolve_accepted_retry": resolver,
    }

    with _pytest_3c20d3.raises(
        service.CorroborationError
    ):
        service._execute_session_bound_corroboration_acceptance(
            validate_session=first,
            **arguments,
        )

    assert service._execute_session_bound_corroboration_acceptance(
        validate_session=second,
        **arguments,
    ) == {"accepted": True}

    assert observed == ["first", "second"]

    assert arguments["resolve_accepted_retry"] is resolver



# 3C20E.1 - Independent durable idempotency foundation.

from datetime import (
    datetime as _datetime_3c20e,
    timedelta as _timedelta_3c20e,
    timezone as _timezone_3c20e,
)

from app import corroboration_idempotency as _idem_3c20e


@_pytest_3c20d3.fixture
def idempotency_case_3c20e(tmp_path):
    database_path = tmp_path / "submission-identities.db"

    connection = _sqlite_3c20d3.connect(database_path)

    connection.execute("BEGIN IMMEDIATE")

    _idem_3c20e.initialize_idempotency_table(
        connection=connection
    )

    connection.commit()

    received = _datetime_3c20e(
        2026, 12, 3, 12, 0, 0,
        tzinfo=_timezone_3c20e.utc,
    )

    first = _idem_3c20e.SubmissionIdentity(
        submission_id=(
            "sub_550e8400-e29b-41d4-a716-446655440000"
        ),
        received_at=received,
    )

    second = _idem_3c20e.SubmissionIdentity(
        submission_id=(
            "sub_550e8400-e29b-41d4-a716-446655440001"
        ),
        received_at=received + _timedelta_3c20e(seconds=10),
    )

    proof = {
        "proof": "YWJj",
        "circle_id": "circle_test",
        "action": "CORROBORATE",
        "request_id": "req_test",
        "request_hash": "a" * 64,
        "challenge_id": "ch_test",
        "challenge_commitment": "b" * 64,
        "policy_version": 1,
        "response": "SUPPORTS_REQUEST",
    }

    arguments = {
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
        "request_id": "req_test",
        "idempotency_key": "controlled-attempt-0001",
        "response": "SUPPORTS_REQUEST",
        "proof": proof,
        "candidate_identity": first,
    }

    try:
        yield connection, database_path, arguments, first, second

    finally:
        if connection.in_transaction:
            connection.rollback()

        connection.close()


def _resolve_3c20e(connection, arguments, **changes):
    return _idem_3c20e.resolve_submission_identity(
        connection=connection,
        **{**arguments, **changes},
    )


def _count_3c20e(connection):
    return connection.execute(
        "SELECT COUNT(*) FROM corroboration_submission_identities"
    ).fetchone()[0]


@_pytest_3c20d3.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_3c20e_durable_original_identity(
    idempotency_case_3c20e, response
):
    connection, path, arguments, first, second = (
        idempotency_case_3c20e
    )

    arguments["response"] = response
    arguments["proof"]["response"] = response

    connection.execute("BEGIN IMMEDIATE")

    assert _resolve_3c20e(
        connection, arguments
    ) == first

    assert connection.in_transaction

    connection.commit()

    # Independent connection after original commit.
    reopened = _sqlite_3c20d3.connect(path)

    try:
        reopened.execute("BEGIN IMMEDIATE")

        assert _resolve_3c20e(
            reopened,
            arguments,
            candidate_identity=second,
        ) == first

        assert _count_3c20e(reopened) == 1

        reopened.commit()

    finally:
        reopened.close()


@_pytest_3c20d3.mark.parametrize(
    "field,value",
    [
        ("proof", "ZGVm"),
        ("circle_id", "different_circle"),
        ("request_hash", "c" * 64),
        ("challenge_id", "different_challenge"),
        ("challenge_commitment", "d" * 64),
        ("policy_version", 2),
        ("response", "RAISES_CONCERN"),
    ],
)
def test_3c20e_changed_payload_conflict(
    idempotency_case_3c20e, field, value
):
    connection, _, arguments, first, second = (
        idempotency_case_3c20e
    )

    connection.execute("BEGIN IMMEDIATE")

    assert _resolve_3c20e(
        connection, arguments
    ) == first

    connection.commit()

    changed_proof = dict(arguments["proof"])
    changed_proof[field] = value

    response = changed_proof["response"]

    connection.execute("BEGIN IMMEDIATE")

    with _pytest_3c20d3.raises(
        _idem_3c20e.IdempotencyConflict
    ):
        _resolve_3c20e(
            connection,
            arguments,
            proof=changed_proof,
            response=response,
            candidate_identity=second,
        )

    assert _count_3c20e(connection) == 1

    assert _resolve_3c20e(
        connection, arguments
    ) == first


@_pytest_3c20d3.mark.parametrize(
    "field,value",
    [
        ("authenticated_user_id", "another_user"),
        ("authenticated_device_id", "another_device"),
        ("request_id", "another_request"),
        ("idempotency_key", "controlled-attempt-0002"),
    ],
)
def test_3c20e_scope_isolation(
    idempotency_case_3c20e, field, value
):
    connection, _, arguments, first, second = (
        idempotency_case_3c20e
    )

    connection.execute("BEGIN IMMEDIATE")

    assert _resolve_3c20e(
        connection, arguments
    ) == first

    changed = dict(arguments)
    changed[field] = value
    changed["candidate_identity"] = second

    if field == "request_id":
        changed["proof"] = {
            **arguments["proof"],
            "request_id": value,
        }

    assert _resolve_3c20e(
        connection, changed
    ) == second

    assert _resolve_3c20e(
        connection, arguments
    ) == first

    assert _count_3c20e(connection) == 2


def test_3c20e_rollback_reservation(
    idempotency_case_3c20e
):
    connection, _, arguments, first, second = (
        idempotency_case_3c20e
    )

    connection.execute("BEGIN IMMEDIATE")

    assert _resolve_3c20e(
        connection, arguments
    ) == first

    connection.rollback()

    assert _count_3c20e(connection) == 0

    connection.execute("BEGIN IMMEDIATE")

    assert _resolve_3c20e(
        connection,
        arguments,
        candidate_identity=second,
    ) == second


def test_3c20e_requires_transaction(
    idempotency_case_3c20e
):
    connection, _, arguments, _, _ = (
        idempotency_case_3c20e
    )

    with _pytest_3c20d3.raises(
        _idem_3c20e.IdempotencyUnavailable
    ):
        _resolve_3c20e(connection, arguments)

    assert _count_3c20e(connection) == 0


@_pytest_3c20d3.mark.parametrize(
    "key",
    [None, "", "short", "x" * 129, "invalid key with spaces"],
)
def test_3c20e_invalid_key(
    idempotency_case_3c20e, key
):
    connection, _, arguments, _, _ = (
        idempotency_case_3c20e
    )

    connection.execute("BEGIN IMMEDIATE")

    with _pytest_3c20d3.raises(ValueError):
        _resolve_3c20e(
            connection,
            arguments,
            idempotency_key=key,
        )

    assert _count_3c20e(connection) == 0


def test_3c20e_canonical_field_order(
    idempotency_case_3c20e
):
    connection, _, arguments, first, second = (
        idempotency_case_3c20e
    )

    connection.execute("BEGIN IMMEDIATE")

    assert _resolve_3c20e(
        connection, arguments
    ) == first

    reordered = dict(
        reversed(list(arguments["proof"].items()))
    )

    assert _resolve_3c20e(
        connection,
        arguments,
        proof=reordered,
        candidate_identity=second,
    ) == first

    assert _count_3c20e(connection) == 1


def test_3c20e_submission_id_collision(
    idempotency_case_3c20e
):
    connection, _, arguments, first, _ = (
        idempotency_case_3c20e
    )

    connection.execute("BEGIN IMMEDIATE")

    assert _resolve_3c20e(
        connection, arguments
    ) == first

    with _pytest_3c20d3.raises(
        _idem_3c20e.IdempotencyUnavailable
    ):
        _resolve_3c20e(
            connection,
            arguments,
            idempotency_key="controlled-attempt-0002",
        )

    assert _count_3c20e(connection) == 1


def test_3c20e_corrupted_stored_timestamp(
    idempotency_case_3c20e
):
    connection, _, arguments, _, _ = (
        idempotency_case_3c20e
    )

    connection.execute("BEGIN IMMEDIATE")

    _resolve_3c20e(connection, arguments)

    connection.execute("""
        UPDATE corroboration_submission_identities
        SET received_at = 'invalid'
    """)

    with _pytest_3c20d3.raises(
        _idem_3c20e.IdempotencyUnavailable
    ):
        _resolve_3c20e(connection, arguments)


def test_3c20e_missing_schema_fails_closed(
    idempotency_case_3c20e
):
    _, _, arguments, _, _ = idempotency_case_3c20e

    connection = _sqlite_3c20d3.connect(":memory:")

    try:
        connection.execute("BEGIN IMMEDIATE")

        with _pytest_3c20d3.raises(
            _idem_3c20e.IdempotencyUnavailable
        ):
            _resolve_3c20e(connection, arguments)

    finally:
        connection.rollback()
        connection.close()


def test_3c20e_additive_initialization(
    idempotency_case_3c20e
):
    connection, _, arguments, first, _ = (
        idempotency_case_3c20e
    )

    connection.execute("BEGIN IMMEDIATE")

    _resolve_3c20e(connection, arguments)

    connection.execute(
        "CREATE TABLE existing_records (value TEXT)"
    )

    connection.execute(
        "INSERT INTO existing_records VALUES ('preserve')"
    )

    _idem_3c20e.initialize_idempotency_table(
        connection=connection
    )

    assert _resolve_3c20e(
        connection, arguments
    ) == first

    assert _count_3c20e(connection) == 1

    assert connection.execute(
        "SELECT value FROM existing_records"
    ).fetchall() == [("preserve",)]

    assert connection.in_transaction



# 3C20E.2 - Concurrent durable submission reservation.

from concurrent.futures import (
    ThreadPoolExecutor as _ThreadPoolExecutor_3c20e2,
)

from threading import (
    Barrier as _Barrier_3c20e2,
)


@_pytest_3c20d3.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
@_pytest_3c20d3.mark.parametrize(
    "scenario",
    [
        "identical",
        "conflicting",
        "different_scope",
        "rollback_then_retry",
    ],
)
def test_3c20e2_concurrent_reservation(
    idempotency_case_3c20e,
    response,
    scenario,
):
    connection, path, arguments, first, second = (
        idempotency_case_3c20e
    )

    arguments = {
        **arguments,
        "response": response,
        "proof": {
            **arguments["proof"],
            "response": response,
        },
    }

    first_arguments = {
        **arguments,
        "candidate_identity": first,
    }

    second_arguments = {
        **arguments,
        "candidate_identity": second,
    }

    if scenario == "conflicting":
        second_arguments["proof"] = {
            **arguments["proof"],
            "proof": "ZGVm",
        }

    elif scenario == "different_scope":
        second_arguments["idempotency_key"] = (
            "controlled-attempt-0002"
        )

    barrier = _Barrier_3c20e2(2, timeout=10)

    def worker(worker_arguments, should_rollback):
        worker_connection = (
            _sqlite_3c20d3.connect(
                path,
                timeout=10,
            )
        )

        try:
            barrier.wait()

            # Serialize reservations using the
            # caller-owned SQLite write transaction.

            worker_connection.execute(
                "BEGIN IMMEDIATE"
            )

            try:
                result = _resolve_3c20e(
                    worker_connection,
                    worker_arguments,
                )

                assert worker_connection.in_transaction

                if should_rollback:
                    worker_connection.rollback()

                    return ("rolled_back", result)

                worker_connection.commit()

                return ("committed", result)

            except _idem_3c20e.IdempotencyConflict:
                worker_connection.rollback()

                return ("conflict", None)

        finally:
            if worker_connection.in_transaction:
                worker_connection.rollback()

            worker_connection.close()

    with _ThreadPoolExecutor_3c20e2(
        max_workers=2
    ) as executor:
        future_one = executor.submit(
            worker,
            first_arguments,
            scenario == "rollback_then_retry",
        )

        future_two = executor.submit(
            worker,
            second_arguments,
            False,
        )

        result_one = future_one.result(timeout=25)
        result_two = future_two.result(timeout=25)

    outcomes = [result_one, result_two]

    if scenario == "identical":
        assert result_one[0] == "committed"
        assert result_two[0] == "committed"

        assert result_one[1] == result_two[1]

        winner = result_one[1]

        assert winner in (first, second)

        assert _count_3c20e(connection) == 1

        connection.execute("BEGIN IMMEDIATE")

        assert _resolve_3c20e(
            connection,
            first_arguments,
        ) == winner

        assert _resolve_3c20e(
            connection,
            second_arguments,
        ) == winner

        connection.commit()

    elif scenario == "conflicting":
        assert sorted(
            result[0] for result in outcomes
        ) == ["committed", "conflict"]

        assert _count_3c20e(connection) == 1

        if result_one[0] == "committed":
            winner_arguments = first_arguments
            loser_arguments = second_arguments
            winner = first

        else:
            winner_arguments = second_arguments
            loser_arguments = first_arguments
            winner = second

        connection.execute("BEGIN IMMEDIATE")

        assert _resolve_3c20e(
            connection,
            winner_arguments,
        ) == winner

        with _pytest_3c20d3.raises(
            _idem_3c20e.IdempotencyConflict
        ):
            _resolve_3c20e(
                connection,
                loser_arguments,
            )

        connection.commit()

    elif scenario == "different_scope":
        assert result_one == ("committed", first)
        assert result_two == ("committed", second)

        assert _count_3c20e(connection) == 2

        connection.execute("BEGIN IMMEDIATE")

        assert _resolve_3c20e(
            connection,
            first_arguments,
        ) == first

        assert _resolve_3c20e(
            connection,
            second_arguments,
        ) == second

        connection.commit()

    elif scenario == "rollback_then_retry":
        assert result_one[0] == "rolled_back"
        assert result_two == ("committed", second)

        assert _count_3c20e(connection) == 1

        connection.execute("BEGIN IMMEDIATE")

        assert _resolve_3c20e(
            connection,
            first_arguments,
        ) == second

        assert _resolve_3c20e(
            connection,
            second_arguments,
        ) == second

        connection.commit()

    else:
        _pytest_3c20d3.fail(
            "Unexpected concurrency scenario"
        )

    assert not connection.in_transaction

    assert connection.execute(
        "PRAGMA integrity_check"
    ).fetchall() == [("ok",)]
