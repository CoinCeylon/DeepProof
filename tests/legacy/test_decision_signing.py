import sqlite3

from copy import deepcopy
from contextlib import closing

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from decisions.decision_signing import sign_sender_decision
from decisions.validation import DecisionValidationException

from shared.schemas import DecisionError

from shared.signatures import (
    sign_with_test_key,
    verify_signature,
)


DEVICE_ID = "device_mum"
USER_ID = "mum"

PRIVATE_KEY = Ed25519PrivateKey.generate()
PUBLIC_KEY = PRIVATE_KEY.public_key()


PAYLOAD = {
    "version": 1,
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": USER_ID,
    "deviceId": DEVICE_ID,
    "decision": "CONFIRMED",
    "challengeId": "ch_550e8400-e29b-41d4-a716-446655440001",
    "challengeCommitment": "b" * 64,
    "policyVersion": 1,
    "expiresAt": "2026-11-23T12:10:00Z",
    "signedAt": "2026-11-23T12:04:00Z",
}


class MockIdentityService:
    """Simulated Person 1 service for local testing."""

    def __init__(self, connection):

        self.connection = connection
        self.trusted_now = True
        self.trusted_at_signing = True

        self.owner_id = USER_ID
        self.public_key = PUBLIC_KEY

        self.signature_override = None
        self.signing_calls = 0

    def check_connection(self, connection):

        assert connection is self.connection
        assert connection.in_transaction

    def is_circle_device_trusted_now(
        self,
        *,
        device_id,
        circle_id,
        connection=None,
    ):

        self.check_connection(connection)

        return (
            device_id == DEVICE_ID
            and self.trusted_now
        )

    def is_circle_device_trusted_at(
        self,
        *,
        device_id,
        circle_id,
        checked_at,
        connection=None,
    ):

        self.check_connection(connection)

        return (
            device_id == DEVICE_ID
            and self.trusted_at_signing
        )

    def get_device_public_key(
        self,
        device_id,
        connection=None,
    ):

        self.check_connection(connection)

        assert device_id == DEVICE_ID

        return self.public_key

    def sign_as_device(
        self,
        *,
        authenticated_user_id,
        device_id,
        circle_id,
        payload,
        connection=None,
    ):

        self.check_connection(connection)

        assert circle_id == "circle_other"
        self.signing_calls += 1

        if authenticated_user_id != self.owner_id:

            raise DecisionValidationException(
                DecisionError.UNAUTHORISED_SENDER
            )

        if self.signature_override is not None:
            return self.signature_override

        return sign_with_test_key(
            payload,
            PRIVATE_KEY,
        )


def sign(
    service,
    connection,
    user_id=USER_ID,
    device_id=DEVICE_ID,
    payload=None,
):

    return sign_sender_decision(
        identity_service=service,
        authenticated_user_id=user_id,
        device_id=device_id,
        circle_id="circle_other",
        signed_payload=(
            deepcopy(PAYLOAD)
            if payload is None
            else payload
        ),
        connection=connection,
    )


def expect_error(expected_code, operation):

    try:
        operation()

    except DecisionValidationException as exc:

        assert exc.code == expected_code, (
            exc.code,
            expected_code,
        )

        return

    raise AssertionError(
        "Expected signing failure"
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


    # Test 1: Valid sender confirmation.
    service = MockIdentityService(connection)

    signature = sign(service, connection)

    assert isinstance(signature, str)

    assert verify_signature(
        PAYLOAD,
        signature,
        PUBLIC_KEY,
    )

    print("Test 1 passed: Valid confirmation signed")


    # Test 2: Signing delegated exactly once.
    assert service.signing_calls == 1

    print("Test 2 passed: Signing correctly delegated")


    # Test 3: Valid sender rejection.
    service = MockIdentityService(connection)

    changed = deepcopy(PAYLOAD)
    changed["decision"] = "REJECTED"

    signature = sign(
        service,
        connection,
        payload=changed,
    )

    assert verify_signature(
        changed,
        signature,
        PUBLIC_KEY,
    )

    print("Test 3 passed: Valid rejection signed")


    # Test 4: Unauthenticated users rejected.
    for invalid_user in ("", " ", None):

        service = MockIdentityService(connection)

        expect_error(
            DecisionError.UNAUTHENTICATED,
            lambda: sign(
                service,
                connection,
                user_id=invalid_user,
            ),
        )

        assert service.signing_calls == 0

    print("Test 4 passed: Unauthenticated users rejected")


    # Test 5: Requester cannot sign as expected sender.
    service = MockIdentityService(connection)

    expect_error(
        DecisionError.UNAUTHORISED_SENDER,
        lambda: sign(
            service,
            connection,
            user_id="alex",
        ),
    )

    assert service.signing_calls == 0

    print("Test 5 passed: Requester signing rejected")


    # Test 6: Corroborator cannot directly sign.
    service = MockIdentityService(connection)

    expect_error(
        DecisionError.UNAUTHORISED_SENDER,
        lambda: sign(
            service,
            connection,
            user_id="dilini",
        ),
    )

    assert service.signing_calls == 0

    print("Test 6 passed: Corroborator signing rejected")


    # Test 7: Device ID mismatch.
    service = MockIdentityService(connection)

    expect_error(
        DecisionError.INVALID_REQUEST,
        lambda: sign(
            service,
            connection,
            device_id="different_device",
        ),
    )

    assert service.signing_calls == 0

    print("Test 7 passed: Device mismatch rejected")


    # Test 8: Currently untrusted device.
    service = MockIdentityService(connection)
    service.trusted_now = False

    expect_error(
        DecisionError.DEVICE_NOT_TRUSTED,
        lambda: sign(service, connection),
    )

    assert service.signing_calls == 0

    print("Test 8 passed: Untrusted device rejected")


    # Test 9: Unknown device.
    service = MockIdentityService(connection)

    changed = deepcopy(PAYLOAD)
    changed["deviceId"] = "unknown_device"

    expect_error(
        DecisionError.DEVICE_NOT_TRUSTED,
        lambda: sign(
            service,
            connection,
            device_id="unknown_device",
            payload=changed,
        ),
    )

    assert service.signing_calls == 0

    print("Test 9 passed: Unknown device rejected")


    # Test 10: Authoritative device ownership failure.
    service = MockIdentityService(connection)
    service.owner_id = "alex"

    expect_error(
        DecisionError.UNAUTHORISED_SENDER,
        lambda: sign(service, connection),
    )

    print("Test 10 passed: Device ownership failure propagated")


    # Test 11: Historical trust failure.
    service = MockIdentityService(connection)
    service.trusted_at_signing = False

    expect_error(
        DecisionError.DEVICE_NOT_TRUSTED,
        lambda: sign(service, connection),
    )

    print("Test 11 passed: Historical trust failure rejected")


    # Test 12: Malformed signature returned by service.
    service = MockIdentityService(connection)
    service.signature_override = "invalid-base64!"

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: sign(service, connection),
    )

    print("Test 12 passed: Malformed signature rejected")


    # Test 13: Empty signature returned by service.
    service = MockIdentityService(connection)
    service.signature_override = ""

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: sign(service, connection),
    )

    print("Test 13 passed: Empty signature rejected")


    # Test 14: Incorrect signature response type.
    service = MockIdentityService(connection)
    service.signature_override = 12345

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: sign(service, connection),
    )

    print("Test 14 passed: Invalid signature type rejected")


    # Test 15: Incorrect authoritative public key.
    service = MockIdentityService(connection)

    service.public_key = (
        Ed25519PrivateKey.generate().public_key()
    )

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: sign(service, connection),
    )

    print("Test 15 passed: Wrong public key rejected")


    # Test 16: Signature belongs to a different payload.
    service = MockIdentityService(connection)

    changed = deepcopy(PAYLOAD)
    changed["decision"] = "REJECTED"

    service.signature_override = sign_with_test_key(
        changed,
        PRIVATE_KEY,
    )

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: sign(service, connection),
    )

    print("Test 16 passed: Incorrect payload signature rejected")


    # Test 17: Missing policy version.
    service = MockIdentityService(connection)

    changed = deepcopy(PAYLOAD)
    del changed["policyVersion"]

    expect_exception(
        ValueError,
        lambda: sign(
            service,
            connection,
            payload=changed,
        ),
    )

    assert service.signing_calls == 0

    print("Test 17 passed: Incomplete payload rejected")


    # Test 18: Original payload remains unchanged.
    service = MockIdentityService(connection)

    original = deepcopy(PAYLOAD)
    supplied = deepcopy(PAYLOAD)

    sign(
        service,
        connection,
        payload=supplied,
    )

    assert supplied == original

    print("Test 18 passed: Original payload preserved")


    # Test 19: Signing service failure propagates.
    class UnavailableSigningService(MockIdentityService):

        def sign_as_device(self, **kwargs):

            raise sqlite3.OperationalError(
                "Simulated signing service failure"
            )

    service = UnavailableSigningService(connection)

    expect_exception(
        sqlite3.OperationalError,
        lambda: sign(service, connection),
    )

    print("Test 19 passed: Signing service failure propagated")


    # Test 20: Shared transaction ownership preserved.
    service = MockIdentityService(connection)

    sign(service, connection)

    assert connection.in_transaction

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

    print("Test 20 passed: Transaction ownership preserved")


    # Test 21: Active transaction required.
    connection.rollback()

    service = MockIdentityService(connection)

    expect_exception(
        RuntimeError,
        lambda: sign(service, connection),
    )

    assert service.signing_calls == 0

    print("Test 21 passed: Missing transaction rejected")


print("\nAll 21 decision signing tests passed!")
