import sqlite3

from copy import deepcopy
from datetime import datetime, timedelta, timezone

from decisions.corroboration_collection import (
    collect_verified_corroborations,
)

from decisions.corroboration_validation import (
    CorroborationEvidenceError,
)


UTC = timezone.utc

ISSUED = datetime(
    2026, 11, 23, 12, 0, tzinfo=UTC
)

REQUEST = {
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "policyVersion": 1,
}

CHALLENGE = {
    "challengeId": "ch_550e8400-e29b-41d4-a716-446655440001",
    "requestId": REQUEST["requestId"],
    "requestHash": REQUEST["requestHash"],
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "challengeCommitment": "b" * 64,
    "issuedAt": "2026-11-23T12:00:00Z",
    "expiresAt": "2026-11-23T12:10:00Z",
    "state": "issued",
}

ALEX = "member_perera_alex"
MUM = "member_perera_mum"
DILINI = "member_perera_dilini"
KAMAL = "member_perera_kamal"


def timestamp(minute):

    return (
        ISSUED + timedelta(minutes=minute)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_evidence(
    member=DILINI,
    minute=6,
    response="SUPPORTS_REQUEST",
    received_minute=None,
    accepted_minute=None,
):

    return {
        "signedPayload": {
            "version": 1,
            "requestId": REQUEST["requestId"],
            "requestHash": REQUEST["requestHash"],
            "requesterId": "alex",
            "expectedSenderId": "mum",
            "corroboratorId": member,
            "deviceId": f"device_{member}",
            "decision": "CORROBORATED",
            "response": response,
            "challengeId": CHALLENGE["challengeId"],
            "challengeCommitment": "b" * 64,
            "policyVersion": 1,
            "expiresAt": CHALLENGE["expiresAt"],
            "signedAt": timestamp(minute),
        },
        "signature": "test-signature",
        "verified": True,
        "eligible": True,
        "receivedAt": timestamp(
            minute if received_minute is None
            else received_minute
        ),
        "acceptedAt": timestamp(
            minute if accepted_minute is None
            else accepted_minute
        ),
        "policyDecisionId": f"pd_{member}",
    }


class MockCorroborationService:

    def __init__(self, evidence):

        self.evidence = evidence
        self.received_connection = None
        self.received_request_id = None

    def get_verified_corroborations(
        self,
        request_id,
        connection=None,
    ):

        self.received_connection = connection
        self.received_request_id = request_id

        return self.evidence


class FailingCorroborationService:

    def get_verified_corroborations(
        self,
        request_id,
        connection=None,
    ):

        raise sqlite3.OperationalError(
            "Database unavailable"
        )


def collect(
    evidence=None,
    service=None,
    **overrides,
):

    connection = sqlite3.connect(":memory:")

    try:

        connection.execute("BEGIN IMMEDIATE")

        if service is None:

            service = MockCorroborationService(
                evidence if evidence is not None
                else []
            )

        arguments = {
            "corroboration_service": service,
            "request": deepcopy(REQUEST),
            "challenge": deepcopy(CHALLENGE),
            "requester_member_id": ALEX,
            "expected_sender_member_id": MUM,
            "corroboration_unlock_minutes": 5,
            "early_corroboration_allowed": True,
            "current_time": (
                ISSUED + timedelta(minutes=11)
            ),
            "early_corroboration_requested_at": None,
            "connection": connection,
        }

        arguments.update(overrides)

        result = collect_verified_corroborations(
            **arguments
        )

        assert connection.in_transaction

        if isinstance(
            service,
            MockCorroborationService,
        ):

            assert (
                service.received_connection
                is connection
            )

            assert (
                service.received_request_id
                == REQUEST["requestId"]
            )

        return result

    finally:

        connection.rollback()
        connection.close()


def expect_error(expected_code, **kwargs):

    try:

        collect(**kwargs)

    except CorroborationEvidenceError as exc:

        assert exc.reason_code == expected_code, (
            exc.reason_code,
            expected_code,
        )

        return

    raise AssertionError(
        f"Expected error: {expected_code}"
    )


# Test 1: Empty accepted evidence.
assert collect([]) == []

print("Test 1 passed: Empty evidence accepted")


# Test 2: One valid supporting response.
evidence = [make_evidence()]

assert collect(evidence) == evidence

print("Test 2 passed: Supporting response accepted")


# Test 3: Two distinct corroborators.
evidence = [
    make_evidence(DILINI, 6),
    make_evidence(KAMAL, 7),
]

assert collect(evidence) == evidence

print("Test 3 passed: Distinct members accepted")


# Test 4: Concern evidence preserved.
evidence = [
    make_evidence(
        DILINI,
        6,
        "RAISES_CONCERN",
    ),
]

assert collect(evidence) == evidence

print("Test 4 passed: Concern preserved")


# Test 5: Supporting and concern evidence preserved.
evidence = [
    make_evidence(DILINI, 6),
    make_evidence(
        KAMAL,
        7,
        "RAISES_CONCERN",
    ),
]

assert collect(evidence) == evidence

print("Test 5 passed: Mixed evidence preserved")


# Test 6: Duplicate membership rejected.
expect_error(
    "DUPLICATE_CORROBORATOR",
    evidence=[
        make_evidence(DILINI, 6),
        make_evidence(DILINI, 7),
    ],
)

print("Test 6 passed: Duplicate member rejected")


# Test 7: Multiple devices cannot count twice.
first = make_evidence(DILINI, 6)
second = make_evidence(DILINI, 7)

second["signedPayload"]["deviceId"] = (
    "another_device"
)

expect_error(
    "DUPLICATE_CORROBORATOR",
    evidence=[first, second],
)

print("Test 7 passed: Multiple devices rejected")


# Test 8: Duplicate policy decision reference.
first = make_evidence(DILINI, 6)
second = make_evidence(KAMAL, 7)

second["policyDecisionId"] = first[
    "policyDecisionId"
]

expect_error(
    "DUPLICATE_POLICY_DECISION",
    evidence=[first, second],
)

print("Test 8 passed: Duplicate policy reference rejected")


# Test 9: Before normal unlock.
expect_error(
    "INVALID_CORROBORATION_TIMING",
    evidence=[make_evidence(DILINI, 4)],
)

print("Test 9 passed: Premature evidence rejected")


# Test 10: Exact normal unlock.
evidence = [make_evidence(DILINI, 5)]

assert collect(evidence) == evidence

print("Test 10 passed: Exact unlock accepted")


# Test 11: Valid early unlock.
evidence = [make_evidence(DILINI, 2)]

assert collect(
    evidence,
    early_corroboration_requested_at=timestamp(2),
) == evidence

print("Test 11 passed: Early unlock accepted")


# Test 12: Evidence before early unlock.
expect_error(
    "INVALID_CORROBORATION_TIMING",
    evidence=[make_evidence(DILINI, 1)],
    early_corroboration_requested_at=timestamp(2),
)

print("Test 12 passed: Evidence before early unlock rejected")


# Test 13: Early corroboration disabled.
expect_error(
    "EARLY_CORROBORATION_NOT_ALLOWED",
    early_corroboration_allowed=False,
    early_corroboration_requested_at=timestamp(2),
)

print("Test 13 passed: Early policy enforced")


# Test 14: Early request exactly at normal unlock.
evidence = [make_evidence(DILINI, 5)]

assert collect(
    evidence,
    early_corroboration_requested_at=timestamp(5),
) == evidence

print("Test 14 passed: Normal unlock unchanged")


# Test 15: Late early request cannot delay availability.
evidence = [make_evidence(DILINI, 5)]

assert collect(
    evidence,
    early_corroboration_requested_at=timestamp(7),
) == evidence

print("Test 15 passed: Late early request does not delay unlock")


# Test 16: Early request before creation.
expect_error(
    "INVALID_EARLY_CORROBORATION_TIME",
    early_corroboration_requested_at=timestamp(-1),
)

print("Test 16 passed: Pre-creation timestamp rejected")


# Test 17: Early request exactly at expiry.
expect_error(
    "INVALID_EARLY_CORROBORATION_TIME",
    early_corroboration_requested_at=timestamp(10),
)

print("Test 17 passed: Expired early request rejected")


# Test 18: Future early request.
expect_error(
    "INVALID_EARLY_CORROBORATION_TIME",
    early_corroboration_requested_at=timestamp(4),
    current_time=ISSUED + timedelta(minutes=3),
)

print("Test 18 passed: Future early request rejected")


# Test 19: Evidence signed exactly at expiry.
expect_error(
    "INVALID_CORROBORATION_TIMING",
    evidence=[make_evidence(DILINI, 10)],
)

print("Test 19 passed: Expired signature rejected")


# Test 20: Evidence received at expiry.
expect_error(
    "INVALID_CORROBORATION_TIMING",
    evidence=[
        make_evidence(
            DILINI,
            9,
            received_minute=10,
            accepted_minute=10,
        ),
    ],
)

print("Test 20 passed: Late receipt rejected")


# Test 21: Evidence accepted at expiry.
expect_error(
    "INVALID_CORROBORATION_TIMING",
    evidence=[
        make_evidence(
            DILINI,
            8,
            received_minute=9,
            accepted_minute=10,
        ),
    ],
)

print("Test 21 passed: Late acceptance rejected")


# Test 22: Received before signing.
expect_error(
    "INVALID_CORROBORATION_TIMING",
    evidence=[
        make_evidence(
            DILINI,
            7,
            received_minute=6,
            accepted_minute=8,
        ),
    ],
)

print("Test 22 passed: Invalid receipt ordering rejected")


# Test 23: Accepted before receipt.
expect_error(
    "INVALID_CORROBORATION_TIMING",
    evidence=[
        make_evidence(
            DILINI,
            6,
            received_minute=8,
            accepted_minute=7,
        ),
    ],
)

print("Test 23 passed: Invalid acceptance ordering rejected")


# Test 24: Future accepted evidence.
expect_error(
    "FUTURE_CORROBORATION_EVIDENCE",
    evidence=[make_evidence(DILINI, 8)],
    current_time=ISSUED + timedelta(minutes=7),
)

print("Test 24 passed: Future evidence rejected")


# Test 25: Unverified evidence.
evidence = make_evidence()
evidence["verified"] = False

expect_error(
    "INVALID_CORROBORATION_EVIDENCE",
    evidence=[evidence],
)

print("Test 25 passed: Unverified evidence rejected")


# Test 26: Ineligible evidence.
evidence = make_evidence()
evidence["eligible"] = False

expect_error(
    "INVALID_CORROBORATION_EVIDENCE",
    evidence=[evidence],
)

print("Test 26 passed: Ineligible evidence rejected")


# Test 27: Cross-request evidence.
evidence = make_evidence()

evidence["signedPayload"]["requestId"] = (
    "req_550e8400-e29b-41d4-a716-446655440009"
)

expect_error(
    "CORROBORATION_REQUEST_MISMATCH",
    evidence=[evidence],
)

print("Test 27 passed: Cross-request evidence rejected")


# Test 28: Invalid policy configuration.
for invalid_unlock in (-1, True, "5", 5.0):

    expect_error(
        "INVALID_POLICY_CONFIGURATION",
        corroboration_unlock_minutes=invalid_unlock,
    )

print("Test 28 passed: Invalid policy configuration rejected")


# Test 29: Unlock at or after expiry.
for invalid_unlock in (10, 11):

    expect_error(
        "INVALID_CORROBORATION_WINDOW",
        corroboration_unlock_minutes=invalid_unlock,
    )

print("Test 29 passed: Invalid unlock window rejected")


# Test 30: Invalid current time.
expect_error(
    "INVALID_CURRENT_TIME",
    current_time=datetime(2026, 11, 23, 12, 11),
)

print("Test 30 passed: Invalid clock rejected")


# Test 31: Invalid service response.
for invalid_response in (None, {}, "invalid", ()):

    expect_error(
        "INVALID_CORROBORATION_RESPONSE",
        service=MockCorroborationService(
            invalid_response
        ),
    )

print("Test 31 passed: Invalid service response rejected")


# Test 32: Infrastructure failures propagate.
try:

    collect(
        service=FailingCorroborationService()
    )

except sqlite3.OperationalError:

    print("Test 32 passed: Database failure propagated")

else:

    raise AssertionError(
        "Database failure must not become empty evidence"
    )


# Test 33: Original evidence remains unchanged.
evidence = [
    make_evidence(DILINI, 6),
    make_evidence(KAMAL, 7),
]

original = deepcopy(evidence)

result = collect(evidence)

assert result == original
assert evidence == original

print("Test 33 passed: Original evidence preserved")


# Test 34: Historical evidence after challenge expiry.
challenge = deepcopy(CHALLENGE)
challenge["state"] = "expired"

evidence = [make_evidence(DILINI, 6)]

assert collect(
    evidence,
    challenge=challenge,
) == evidence

print("Test 34 passed: Historical evidence preserved")


# Test 35: Invalid evidence cannot be silently excluded.
valid = make_evidence(DILINI, 6)
invalid = make_evidence(KAMAL, 7)

invalid["eligible"] = False

expect_error(
    "INVALID_CORROBORATION_EVIDENCE",
    evidence=[valid, invalid],
)

print("Test 35 passed: Collection fails closed")


# Test 36: Active shared transaction required.
connection = sqlite3.connect(":memory:")

try:

    try:

        collect_verified_corroborations(
            corroboration_service=(
                MockCorroborationService([])
            ),
            request=REQUEST,
            challenge=CHALLENGE,
            requester_member_id=ALEX,
            expected_sender_member_id=MUM,
            corroboration_unlock_minutes=5,
            early_corroboration_allowed=True,
            current_time=(
                ISSUED + timedelta(minutes=11)
            ),
            connection=connection,
        )

    except RuntimeError:

        print("Test 36 passed: Active transaction required")

    else:

        raise AssertionError(
            "Expected transaction validation failure"
        )

finally:

    connection.close()


print("\nAll 36 corroboration collection tests passed!")