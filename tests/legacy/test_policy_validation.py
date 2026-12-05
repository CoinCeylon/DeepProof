import sqlite3
from datetime import datetime, timezone

from contextlib import closing
from dataclasses import replace

from decisions.policy_service import EligibilityResult

from decisions.policy_validation import (
    verify_sender_eligibility,
    PolicyEligibilityError,
)


VALID_RESULT = EligibilityResult(
    eligible=True,
    reason_code="ELIGIBLE",
    policy_version=1,
    proof_status=None,
    policy_decision_id=None,
)


class MockPolicyService:
    """Simulated Person 5 service for local testing."""

    def __init__(self, connection):

        self.connection = connection
        self.result = VALID_RESULT
        self.calls = []

    def check_eligibility(self, **kwargs):

        assert kwargs["connection"] is self.connection
        assert self.connection.in_transaction

        self.calls.append(kwargs)

        return self.result


def verify(service, connection, **overrides):

    arguments = {
        "policy_service": service,
        "circle_id": "circle_perera",
        "member_id": "member_perera_mum",
        "requester_id": "alex",
        "expected_sender_id": "mum",
        "authenticated_user_id": "mum",
        "request_id": (
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        "device_id": "device_mum",
        "policy_version": 1,
        "connection": connection,
        "decision": "CONFIRMED",
        "submission_id": "sub_550e8400-e29b-41d4-a716-446655440000",
        "received_at": datetime(2026, 11, 23, 12, 4, tzinfo=timezone.utc),
    }

    arguments.update(overrides)

    return verify_sender_eligibility(**arguments)


def expect_error(expected_code, operation):

    try:
        operation()

    except PolicyEligibilityError as exc:

        assert exc.reason_code == expected_code, (
            exc.reason_code,
            expected_code,
        )

        return

    raise AssertionError(
        "Expected policy eligibility failure"
    )


def expect_exception(exception_type, operation):

    try:
        operation()

    except exception_type:
        return

    raise AssertionError(
        f"Expected {exception_type.__name__}"
    )


with closing(sqlite3.connect(":memory:")) as connection:

    connection.execute("BEGIN IMMEDIATE")


    # Test 1: Eligible direct sender.
    service = MockPolicyService(connection)

    assert verify(service, connection) is service.result

    print("Test 1 passed: Eligible sender accepted")


    # Test 2: Correct action supplied.
    assert len(service.calls) == 1

    assert service.calls[0]["action"] == (
        "DIRECT_SENDER_RESPONSE"
    )

    print("Test 2 passed: Correct policy action supplied")


    # Test 3: Authoritative membership ID supplied.
    assert service.calls[0]["member_id"] == (
        "member_perera_mum"
    )

    print("Test 3 passed: Membership ID preserved")


    # Test 4: Request context supplied.
    call = service.calls[0]

    assert call["circle_id"] == "circle_perera"
    assert call["requester_id"] == "alex"
    assert call["expected_sender_id"] == "mum"
    assert call["device_id"] == "device_mum"

    assert call["request_id"] == (
        "req_550e8400-e29b-41d4-a716-446655440000"
    )

    print("Test 4 passed: Request context preserved")


    # Test 5: No Midnight proof for direct decisions.
    assert service.calls[0]["proof"] is None

    print("Test 5 passed: No proof required")


    # Test 6: Unauthorised sender.
    service = MockPolicyService(connection)

    expect_error(
        "NOT_EXPECTED_SENDER",
        lambda: verify(
            service,
            connection,
            authenticated_user_id="dilini",
        ),
    )

    assert len(service.calls) == 0

    print("Test 6 passed: Unauthorised sender rejected")


    # Test 7: Requester self-authorisation.
    service = MockPolicyService(connection)

    expect_error(
        "IS_REQUESTER",
        lambda: verify(
            service,
            connection,
            requester_id="mum",
        ),
    )

    assert len(service.calls) == 0

    print("Test 7 passed: Self-authorisation rejected")


    # Test 8: Invalid identifiers.
    fields = (
        "circle_id",
        "member_id",
        "requester_id",
        "expected_sender_id",
        "authenticated_user_id",
        "request_id",
        "device_id",
    )

    for field in fields:

        for invalid_value in ("", " ", None, 123):

            service = MockPolicyService(connection)

            expect_error(
                "INVALID_REQUEST",
                lambda: verify(
                    service,
                    connection,
                    **{field: invalid_value},
                ),
            )

            assert len(service.calls) == 0

    print("Test 8 passed: Invalid identifiers rejected")


    # Test 9: Invalid request policy versions.
    for invalid_version in (
        0,
        -1,
        True,
        "1",
        1.0,
        None,
        9007199254740992,
    ):

        service = MockPolicyService(connection)

        expect_error(
            "INVALID_POLICY_VERSION",
            lambda: verify(
                service,
                connection,
                policy_version=invalid_version,
            ),
        )

        assert len(service.calls) == 0

    print("Test 9 passed: Invalid policy versions rejected")


    # Test 10: Inactive membership.
    service = MockPolicyService(connection)

    service.result = replace(
        VALID_RESULT,
        eligible=False,
        reason_code="MEMBER_NOT_ACTIVE",
    )

    expect_error(
        "MEMBER_NOT_ACTIVE",
        lambda: verify(service, connection),
    )

    print("Test 10 passed: Inactive membership rejected")


    # Test 11: Wrong family circle.
    service = MockPolicyService(connection)

    service.result = replace(
        VALID_RESULT,
        eligible=False,
        reason_code="WRONG_CIRCLE",
    )

    expect_error(
        "WRONG_CIRCLE",
        lambda: verify(service, connection),
    )

    print("Test 11 passed: Wrong circle rejected")


    # Test 12: Untrusted device.
    service = MockPolicyService(connection)

    service.result = replace(
        VALID_RESULT,
        eligible=False,
        reason_code="DEVICE_NOT_TRUSTED",
    )

    expect_error(
        "DEVICE_NOT_TRUSTED",
        lambda: verify(service, connection),
    )

    print("Test 12 passed: Untrusted device rejected")


    # Test 13: Expired request.
    service = MockPolicyService(connection)

    service.result = replace(
        VALID_RESULT,
        eligible=False,
        reason_code="REQUEST_EXPIRED",
    )

    expect_error(
        "REQUEST_EXPIRED",
        lambda: verify(service, connection),
    )

    print("Test 13 passed: Expired request rejected")


    # Test 14: Invalid eligibility response types.
    for invalid_value in (None, 1, 0, "true", "false"):

        service = MockPolicyService(connection)

        service.result = replace(
            VALID_RESULT,
            eligible=invalid_value,
        )

        expect_error(
            "INVALID_POLICY_RESPONSE",
            lambda: verify(service, connection),
        )

    print("Test 14 passed: Invalid eligibility responses rejected")


    # Test 15: Invalid refusal reason.
    for invalid_reason in ("", " ", None, 123):

        service = MockPolicyService(connection)

        service.result = replace(
            VALID_RESULT,
            eligible=False,
            reason_code=invalid_reason,
        )

        expect_error(
            "INVALID_POLICY_RESPONSE",
            lambda: verify(service, connection),
        )

    print("Test 15 passed: Invalid refusal reasons rejected")


    # Test 16: Policy version mismatch.
    service = MockPolicyService(connection)

    service.result = replace(
        VALID_RESULT,
        policy_version=2,
    )

    expect_error(
        "POLICY_VERSION_MISMATCH",
        lambda: verify(service, connection),
    )

    print("Test 16 passed: Policy version mismatch rejected")


    # Test 17: Invalid returned policy version types.
    for invalid_version in (True, "1", 1.0, None):

        service = MockPolicyService(connection)

        service.result = replace(
            VALID_RESULT,
            policy_version=invalid_version,
        )

        expect_error(
            "POLICY_VERSION_MISMATCH",
            lambda: verify(service, connection),
        )

    print("Test 17 passed: Invalid returned versions rejected")


    # Test 18: Unexpected Midnight proof status.
    for proof_status in (
        "VERIFIED",
        "REJECTED",
        "UNAVAILABLE",
    ):

        service = MockPolicyService(connection)

        service.result = replace(
            VALID_RESULT,
            proof_status=proof_status,
        )

        expect_error(
            "INVALID_POLICY_RESPONSE",
            lambda: verify(service, connection),
        )

    print("Test 18 passed: Unexpected proof status rejected")


    # Test 19: Eligibility is read-only; persistence assigns the ID.
    service = MockPolicyService(connection)
    result = verify(service, connection)
    assert result is service.result
    assert result.policy_decision_id is None
    assert service.calls[0]["decision"] == "CONFIRMED"
    assert service.calls[0]["submission_id"] == "sub_550e8400-e29b-41d4-a716-446655440000"
    assert service.calls[0]["received_at"] == datetime(2026, 11, 23, 12, 4, tzinfo=timezone.utc)
    print("Test 19 passed: Original eligibility result and submission context preserved")


    # Test 20: Historical request policy version.
    service = MockPolicyService(connection)

    service.result = replace(
        VALID_RESULT,
        policy_version=3,
    )

    assert verify(
        service,
        connection,
        policy_version=3,
    ) is service.result

    print("Test 20 passed: Matching request policy version accepted")


    # Test 21: Infrastructure failure propagates.
    class UnavailablePolicyService(MockPolicyService):

        def check_eligibility(self, **kwargs):

            raise sqlite3.OperationalError(
                "Simulated policy service failure"
            )

    service = UnavailablePolicyService(connection)

    expect_exception(
        sqlite3.OperationalError,
        lambda: verify(service, connection),
    )

    print("Test 21 passed: Infrastructure failure propagated")


    # Test 22: Transaction ownership preserved.
    service = MockPolicyService(connection)

    verify(service, connection)

    assert connection.in_transaction

    print("Test 22 passed: Transaction ownership preserved")


    # Test 23: Shared connection remains open.
    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

    print("Test 23 passed: Shared connection remains open")


    # Test 24: Active transaction required.
    connection.rollback()

    service = MockPolicyService(connection)

    expect_exception(
        RuntimeError,
        lambda: verify(service, connection),
    )

    assert len(service.calls) == 0

    print("Test 24 passed: Missing transaction rejected")


print("\nAll 24 policy validation tests passed!")