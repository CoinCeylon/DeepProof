import sqlite3
from datetime import datetime, timezone

from contextlib import closing
from dataclasses import replace

from decisions.policy_service import PolicyDecisionRecord

from decisions.policy_record_verification import (
    verify_policy_decision_record,
)

from decisions.policy_validation import (
    PolicyEligibilityError,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

POLICY_DECISION_ID = "policy_decision_001"
SUBMISSION_ID = "sub_550e8400-e29b-41d4-a716-446655440000"
REQUEST_HASH = "ab" * 32


VALID_RECORD = PolicyDecisionRecord(
    policy_decision_id=POLICY_DECISION_ID,
    request_id=REQUEST_ID,
    circle_id="circle_perera",
    member_id="member_perera_mum",
    device_id="device_mum",
    action="DIRECT_SENDER_RESPONSE",
    eligible=True,
    reason_code="ELIGIBLE",
    policy_version=1,
    proof_status=None,
    verification_mode=None,
    evaluated_at=datetime(2026, 11, 23, 12, 4, tzinfo=timezone.utc),
    received_at=datetime(2026, 11, 23, 12, 4, tzinfo=timezone.utc),
    accepted_at=datetime(2026, 11, 23, 12, 4, 1, tzinfo=timezone.utc),
    submission_id=SUBMISSION_ID,
    decision="CONFIRMED",
    request_hash=REQUEST_HASH,
)


class MockPolicyService:
    """Simulated Person 5 policy record service."""

    def __init__(self, connection):

        self.connection = connection
        self.record = VALID_RECORD
        self.calls = []

    def get_policy_decision(
        self,
        policy_decision_id,
        connection=None,
    ):

        assert connection is self.connection
        assert connection.in_transaction

        self.calls.append(policy_decision_id)

        return self.record


def verify(service, connection, **overrides):

    arguments = {
        "policy_service": service,
        "policy_decision_id": POLICY_DECISION_ID,
        "request_id": REQUEST_ID,
        "circle_id": "circle_perera",
        "member_id": "member_perera_mum",
        "device_id": "device_mum",
        "policy_version": 1,
        "connection": connection,
        "submission_id": SUBMISSION_ID,
        "decision": "CONFIRMED",
        "request_hash": REQUEST_HASH,
    }

    arguments.update(overrides)

    return verify_policy_decision_record(
        **arguments
    )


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
        "Expected policy record verification failure"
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


    # Test 1: Valid policy decision record.
    service = MockPolicyService(connection)

    assert verify(service, connection) is True

    print("Test 1 passed: Valid policy record accepted")


    # Test 2: Correct policy decision retrieved.
    assert service.calls == [POLICY_DECISION_ID]

    print("Test 2 passed: Correct policy record requested")


    # Test 3: Missing policy decision.
    service = MockPolicyService(connection)
    service.record = None

    expect_error(
        "POLICY_DECISION_NOT_FOUND",
        lambda: verify(service, connection),
    )

    print("Test 3 passed: Missing record rejected")


    # Tests 4-9: Incorrect record bindings.
    binding_cases = [
        (
            "policy_decision_id",
            "different_policy_decision",
            "POLICY_DECISION_ID_MISMATCH",
        ),
        (
            "request_id",
            "different_request",
            "POLICY_REQUEST_MISMATCH",
        ),
        (
            "circle_id",
            "different_circle",
            "POLICY_CIRCLE_MISMATCH",
        ),
        (
            "member_id",
            "member_perera_alex",
            "POLICY_MEMBER_MISMATCH",
        ),
        (
            "device_id",
            "different_device",
            "POLICY_DEVICE_MISMATCH",
        ),
        (
            "action",
            "CORROBORATE",
            "POLICY_ACTION_MISMATCH",
        ),
    ]

    for number, case in enumerate(
        binding_cases,
        start=4,
    ):

        field, value, error_code = case

        service = MockPolicyService(connection)

        service.record = replace(
            VALID_RECORD,
            **{field: value},
        )

        expect_error(
            error_code,
            lambda: verify(service, connection),
        )

        print(
            f"Test {number} passed: "
            f"Incorrect {field} rejected"
        )


    # New persisted submission bindings must fail closed.
    for field, value in (
        ("submission_id", "sub_other"),
        ("decision", "REJECTED"),
        ("request_hash", "cd" * 32),
        ("response", "SUPPORTS_REQUEST"),
        ("proof_ref", "unexpected"),
        ("proof_digest", "ab" * 32),
    ):
        service = MockPolicyService(connection)
        service.record = replace(VALID_RECORD, **{field: value})
        expect_error("INVALID_POLICY_RESPONSE", lambda: verify(service, connection))


    # Test 10: Unsuccessful policy decision.
    service = MockPolicyService(connection)

    service.record = replace(
        VALID_RECORD,
        eligible=False,
        reason_code="MEMBER_NOT_ACTIVE",
    )

    expect_error(
        "POLICY_DECISION_NOT_ELIGIBLE",
        lambda: verify(service, connection),
    )

    print("Test 10 passed: Ineligible record rejected")


    # Test 11: Invalid eligibility types.
    for invalid_value in (None, 1, 0, "true"):

        service = MockPolicyService(connection)

        service.record = replace(
            VALID_RECORD,
            eligible=invalid_value,
        )

        expect_error(
            "POLICY_DECISION_NOT_ELIGIBLE",
            lambda: verify(service, connection),
        )

    print("Test 11 passed: Invalid eligibility types rejected")


    # Test 12: Policy version mismatch.
    service = MockPolicyService(connection)

    service.record = replace(
        VALID_RECORD,
        policy_version=2,
    )

    expect_error(
        "POLICY_VERSION_MISMATCH",
        lambda: verify(service, connection),
    )

    print("Test 12 passed: Policy version mismatch rejected")


    # Test 13: Invalid returned policy versions.
    for invalid_version in (True, "1", 1.0, None):

        service = MockPolicyService(connection)

        service.record = replace(
            VALID_RECORD,
            policy_version=invalid_version,
        )

        expect_error(
            "POLICY_VERSION_MISMATCH",
            lambda: verify(service, connection),
        )

    print("Test 13 passed: Invalid returned versions rejected")


    # Test 14: Missing or invalid policy reason.
    for invalid_reason in ("", " ", None, 123):

        service = MockPolicyService(connection)

        service.record = replace(
            VALID_RECORD,
            reason_code=invalid_reason,
        )

        expect_error(
            "INVALID_POLICY_RESPONSE",
            lambda: verify(service, connection),
        )

    print("Test 14 passed: Invalid policy reasons rejected")


    # Test 15: Unexpected proof status.
    for proof_status in (
        "VERIFIED",
        "REJECTED",
        "UNAVAILABLE",
    ):

        service = MockPolicyService(connection)

        service.record = replace(
            VALID_RECORD,
            proof_status=proof_status,
        )

        expect_error(
            "INVALID_POLICY_RESPONSE",
            lambda: verify(service, connection),
        )

    print("Test 15 passed: Unexpected proof status rejected")


    # Test 16: Unexpected proof verification mode.
    for mode in (
        "REAL_MIDNIGHT",
        "SIMULATED",
    ):

        service = MockPolicyService(connection)

        service.record = replace(
            VALID_RECORD,
            verification_mode=mode,
        )

        expect_error(
            "INVALID_POLICY_RESPONSE",
            lambda: verify(service, connection),
        )

    print("Test 16 passed: Unexpected verification mode rejected")


    # Test 17: Invalid input identifiers.
    fields = (
        "policy_decision_id",
        "request_id",
        "circle_id",
        "member_id",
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

    print("Test 17 passed: Invalid identifiers rejected")


    # Test 18: Invalid expected policy version.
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

    print("Test 18 passed: Invalid expected versions rejected")


    # Test 19: Matching historical policy version.
    service = MockPolicyService(connection)

    service.record = replace(
        VALID_RECORD,
        policy_version=3,
    )

    assert verify(
        service,
        connection,
        policy_version=3,
    ) is True

    print("Test 19 passed: Matching historical version accepted")


    # Test 20: Database failure propagates.
    class UnavailablePolicyService(MockPolicyService):

        def get_policy_decision(
            self,
            policy_decision_id,
            connection=None,
        ):

            raise sqlite3.OperationalError(
                "Simulated policy database failure"
            )

    service = UnavailablePolicyService(connection)

    expect_exception(
        sqlite3.OperationalError,
        lambda: verify(service, connection),
    )

    print("Test 20 passed: Database failure propagated")


    # Test 21: Transaction ownership preserved.
    service = MockPolicyService(connection)

    assert verify(service, connection) is True
    assert connection.in_transaction

    print("Test 21 passed: Transaction ownership preserved")


    # Test 22: Shared connection remains open.
    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

    print("Test 22 passed: Shared connection remains open")


    # Test 23: Active transaction required.
    connection.rollback()

    service = MockPolicyService(connection)

    expect_exception(
        RuntimeError,
        lambda: verify(service, connection),
    )

    assert len(service.calls) == 0

    print("Test 23 passed: Missing transaction rejected")


print("\nAll 23 policy record verification tests passed!")