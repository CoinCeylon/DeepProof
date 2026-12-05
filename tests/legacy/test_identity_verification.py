import sqlite3

from contextlib import closing
from datetime import datetime
from copy import deepcopy

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from decisions.identity_verification import (
    verify_authoritative_device,
)

from decisions.validation import DecisionValidationException
from shared.schemas import DecisionError
from shared.signatures import sign_with_test_key


DEVICE_ID = "device_mum"

SIGNED_AT = "2026-11-23T12:04:00Z"

PRIVATE_KEY = Ed25519PrivateKey.generate()
PUBLIC_KEY = PRIVATE_KEY.public_key()


PAYLOAD = {
    "version": 1,
    "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
    "requestHash": "a" * 64,
    "requesterId": "alex",
    "expectedSenderId": "mum",
    "deviceId": DEVICE_ID,
    "decision": "CONFIRMED",
    "challengeId": "ch_550e8400-e29b-41d4-a716-446655440001",
    "challengeCommitment": "b" * 64,
    "policyVersion": 1,
    "expiresAt": "2026-11-23T12:10:00Z",
    "signedAt": SIGNED_AT,
}


SIGNATURE = sign_with_test_key(
    PAYLOAD,
    PRIVATE_KEY,
)


class MockIdentityService:
    """Simulated Person 1 service for local tests only."""

    def __init__(self, connection):

        self.connection = connection
        self.trusted_now = True
        self.trusted_at_signing = True
        self.public_key = PUBLIC_KEY
        self.calls = []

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
        self.calls.append("current_trust")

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
        self.calls.append("historical_trust")

        expected_time = datetime.fromisoformat(
            SIGNED_AT.replace("Z", "+00:00")
        )

        assert checked_at == expected_time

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
        self.calls.append("public_key")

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

        raise NotImplementedError(
            "Signing service is not tested here"
        )


def verify(
    service,
    connection,
    payload=None,
    signature=None,
):

    return verify_authoritative_device(
        identity_service=service,
        signed_payload=(
            PAYLOAD if payload is None else payload
        ),
        signature_b64=(
            SIGNATURE if signature is None else signature
        ),
        circle_id="circle_other",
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
        "Expected verification failure"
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


    # Test 1: Valid authoritative device and signature.
    service = MockIdentityService(connection)

    assert verify(service, connection) is True

    print("Test 1 passed: Valid signature accepted")


    # Test 2: All authoritative checks performed.
    assert service.calls == [
        "current_trust",
        "historical_trust",
        "public_key",
    ]

    print("Test 2 passed: All authoritative checks performed")


    # Test 3: Currently untrusted device.
    service = MockIdentityService(connection)
    service.trusted_now = False

    expect_error(
        DecisionError.DEVICE_NOT_TRUSTED,
        lambda: verify(service, connection),
    )

    print("Test 3 passed: Currently untrusted device rejected")


    # Test 4: Device untrusted at signing.
    service = MockIdentityService(connection)
    service.trusted_at_signing = False

    expect_error(
        DecisionError.DEVICE_NOT_TRUSTED,
        lambda: verify(service, connection),
    )

    print("Test 4 passed: Historically untrusted device rejected")


    # Test 5: Unknown device.
    service = MockIdentityService(connection)

    changed = deepcopy(PAYLOAD)
    changed["deviceId"] = "unknown_device"

    expect_error(
        DecisionError.DEVICE_NOT_TRUSTED,
        lambda: verify(
            service,
            connection,
            payload=changed,
        ),
    )

    print("Test 5 passed: Unknown device rejected")


    # Test 6: Modified signed decision.
    service = MockIdentityService(connection)

    changed = deepcopy(PAYLOAD)
    changed["decision"] = "REJECTED"

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: verify(
            service,
            connection,
            payload=changed,
        ),
    )

    print("Test 6 passed: Modified decision rejected")


    # Test 7: Modified policy version.
    service = MockIdentityService(connection)

    changed = deepcopy(PAYLOAD)
    changed["policyVersion"] = 2

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: verify(
            service,
            connection,
            payload=changed,
        ),
    )

    print("Test 7 passed: Modified policy version rejected")


    # Test 8: Wrong authoritative public key.
    service = MockIdentityService(connection)

    service.public_key = (
        Ed25519PrivateKey.generate().public_key()
    )

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: verify(service, connection),
    )

    print("Test 8 passed: Incorrect public key rejected")


    # Test 9: Malformed signature.
    service = MockIdentityService(connection)

    expect_error(
        DecisionError.INVALID_SIGNATURE,
        lambda: verify(
            service,
            connection,
            signature="invalid-base64!",
        ),
    )

    print("Test 9 passed: Malformed signature rejected")


    # Test 10: Missing signed field.
    service = MockIdentityService(connection)

    changed = deepcopy(PAYLOAD)
    del changed["policyVersion"]

    expect_exception(
        ValueError,
        lambda: verify(
            service,
            connection,
            payload=changed,
        ),
    )

    print("Test 10 passed: Incomplete signed payload rejected")


    # Test 11: Unexpected trust response fails closed.
    for invalid_value in (None, 1, "true"):

        service = MockIdentityService(connection)
        service.trusted_now = invalid_value

        expect_error(
            DecisionError.DEVICE_NOT_TRUSTED,
            lambda: verify(service, connection),
        )

    print("Test 11 passed: Invalid trust responses rejected")


    # Test 12: Service failure propagates.
    class UnavailableIdentityService(MockIdentityService):

        def is_circle_device_trusted_now(
        self,
        *,
        device_id,
        circle_id,
        connection=None,
        ):

            raise sqlite3.OperationalError(
                "Simulated service failure"
            )

    service = UnavailableIdentityService(connection)

    expect_exception(
        sqlite3.OperationalError,
        lambda: verify(service, connection),
    )

    print("Test 12 passed: Service failure propagated")


    # Test 13: Transaction remains under caller control.
    service = MockIdentityService(connection)

    assert verify(service, connection) is True
    assert connection.in_transaction

    print("Test 13 passed: Transaction ownership preserved")


    # Test 14: Shared connection remains open.
    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1

    print("Test 14 passed: Shared connection remains open")


    # Test 15: Active transaction required.
    connection.rollback()

    service = MockIdentityService(connection)

    expect_exception(
        RuntimeError,
        lambda: verify(service, connection),
    )

    print("Test 15 passed: Missing transaction rejected")


print("\nAll 15 identity verification tests passed!")
