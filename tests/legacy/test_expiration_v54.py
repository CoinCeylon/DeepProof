from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from decisions.finalisation_workflow import (
    finalise_authoritative_request,
)

from decisions.decision_store import (
    get_challenge,
)

from test_direct_acceptance_v54 import (
    TestEnvironment,
    REQUEST_ID,
    CHALLENGE_ID,
    REQUESTER_ID,
    EXPIRES_AT,
    parse_time,
    expect_error,
)


def finalise(env):

    requester_device_id = "device_alex"

    original_device = (
        env.membership_service.get_device.return_value
    )

    env.membership_service.get_device.return_value = {
        "deviceId": requester_device_id,
        "ownerId": REQUESTER_ID,
        "status": "ACTIVE",
    }

    try:

        with patch(
            "decisions.decision_store.DATABASE_PATH",
            env.db_path,
        ):

            return finalise_authoritative_request(
                request_id=REQUEST_ID,
                request_service=env.request_service,
                membership_service=env.membership_service,
                identity_service=env.identity_service,
                policy_service=env.policy_service,
                corroboration_service=(
                    env.corroboration_service
                ),
                clock_service=env.clock_service,
                receipt_service=env.receipt_service,
                authenticated_user_id=REQUESTER_ID,
                authenticated_device_id=requester_device_id,
            )

    finally:

        env.membership_service.get_device.return_value = (
            original_device
        )


def expire_clock(env):

    env.clock_service.now.return_value = (
        parse_time(EXPIRES_AT)
    )


# ==========================================
# EXPIRATION TESTS
# ==========================================


def run_tests():

    # Test 1: Request before expiry

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        result = finalise(env)

        assert result["isFinal"] is False

        assert result["reasonCode"] == (
            "AWAITING_RESPONSES"
        )

        assert env.status() == "delivered"
        assert env.finalisation() is None

        assert get_challenge(
            env.db_path,
            CHALLENGE_ID,
        )["state"] == "issued"

        env.request_service.expire_challenge.assert_not_called()

        env.receipt_service.create_receipt_for_request.assert_not_called()

    print("Test 1 passed: Pending request preserved")


    # Test 2: Expiration without evidence

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        result = finalise(env)

        assert result["isFinal"] is True
        assert result["outcome"] == "UNVERIFIED"

        assert result["reasonCode"] == (
            "NO_CORROBORATION"
        )

        assert env.status() == "expired"

        assert get_challenge(
            env.db_path,
            CHALLENGE_ID,
        )["state"] == "expired"

        assert env.finalisation() is not None

        env.receipt_service.create_receipt_for_request.assert_called_once_with(
            REQUEST_ID
        )

    print("Test 2 passed: Authoritative expiration")


    # Test 3: Repeated finalisation

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        first = finalise(env)
        second = finalise(env)

        assert first == second

        assert (
            env.request_service.expire_challenge.call_count
            == 1
        )

        assert (
            env.request_service.update_request_status.call_count
            == 1
        )

    print("Test 3 passed: Existing finalisation preserved")


    # Test 4: Refused challenge expiration

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        env.request_service.expire_challenge.side_effect = (
            None
        )

        env.request_service.expire_challenge.return_value = (
            False
        )

        expect_error(
            "CHALLENGE_NOT_AVAILABLE",
            lambda: finalise(env),
        )

        env.assert_rolled_back()

        env.receipt_service.create_receipt_for_request.assert_not_called()

    print("Test 4 passed: Expiration refusal rolled back")


    # Test 5: Refused request status update

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        env.request_service.update_request_status.side_effect = (
            None
        )

        env.request_service.update_request_status.return_value = (
            False
        )

        expect_error(
            "INVALID_REQUEST_STATUS",
            lambda: finalise(env),
        )

        env.assert_rolled_back()

        env.receipt_service.create_receipt_for_request.assert_not_called()

    print("Test 5 passed: Expired status refusal rolled back")


    # Test 6: Infrastructure failure

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        env.request_service.update_request_status.side_effect = (
            RuntimeError(
                "SIMULATED_DATABASE_FAILURE"
            )
        )

        expect_error(
            "SIMULATED_DATABASE_FAILURE",
            lambda: finalise(env),
        )

        env.assert_rolled_back()

        env.receipt_service.create_receipt_for_request.assert_not_called()

    print("Test 6 passed: Infrastructure failure rolled back")


    # Test 7: Direct decision remains final
    # even after the original expiry time.

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.accept()

        original = env.finalisation()

        expire_clock(env)

        result = finalise(env)

        assert result == original

        assert result["outcome"] == (
            "DIRECTLY_AUTHORISED"
        )

        assert env.status() == "confirmed"

        assert get_challenge(
            env.db_path,
            CHALLENGE_ID,
        )["state"] == "used"

        env.request_service.expire_challenge.assert_not_called()

    print("Test 7 passed: Direct outcome preserved")


    # Test 8: Receipt failure must not
    # reverse committed finalisation.

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        env.receipt_service.create_receipt_for_request.side_effect = (
            RuntimeError(
                "SIMULATED_RECEIPT_FAILURE"
            )
        )

        result = finalise(env)

        assert result["isFinal"] is True

        assert env.finalisation() is not None

        assert env.status() == "expired"

        assert get_challenge(
            env.db_path,
            CHALLENGE_ID,
        )["state"] == "expired"

        env.receipt_service.create_receipt_for_request.assert_called_once_with(
            REQUEST_ID
        )

    print("Test 8 passed: Receipt failure preserves outcome")


    # Test 9: Untrusted requester device

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        env.identity_service.is_circle_device_trusted_now.return_value = (
            False
        )

        expect_error(
            "DEVICE_NOT_TRUSTED",
            lambda: finalise(env),
        )

        env.assert_rolled_back()

        env.request_service.get_request.assert_called_once()
        assert env.request_service.get_request.call_args.args[0] == REQUEST_ID

        env.receipt_service.create_receipt_for_request.assert_not_called()

    print("Test 9 passed: Untrusted requester device rejected")


    # Test 10: Unknown requester device

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        env.membership_service.get_device.side_effect = (
            lambda *args, **kwargs: None
        )

        expect_error(
            "DEVICE_NOT_FOUND",
            lambda: finalise(env),
        )

        env.assert_rolled_back()

        env.request_service.get_request.assert_called_once()
        assert env.request_service.get_request.call_args.args[0] == REQUEST_ID

        env.receipt_service.create_receipt_for_request.assert_not_called()

    print("Test 10 passed: Unknown requester device rejected")


    # Test 11: Device owned by another user

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expire_clock(env)

        env.membership_service.get_device.side_effect = (
            lambda *args, **kwargs: {
                "deviceId": "device_alex",
                "ownerId": "mum",
                "status": "ACTIVE",
            }
        )

        expect_error(
            "ACCESS_DENIED",
            lambda: finalise(env),
        )

        env.assert_rolled_back()

        env.request_service.get_request.assert_called_once()
        assert env.request_service.get_request.call_args.args[0] == REQUEST_ID

        env.receipt_service.create_receipt_for_request.assert_not_called()

    print("Test 11 passed: Incorrect device ownership rejected")


    # Test 12: Untrusted device cannot retrieve
    # an existing finalised outcome.

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.accept()

        original = env.finalisation()

        env.identity_service.is_circle_device_trusted_now.return_value = (
            False
        )

        expect_error(
            "DEVICE_NOT_TRUSTED",
            lambda: finalise(env),
        )

        assert env.finalisation() == original

        assert env.status() == "confirmed"

        assert get_challenge(
            env.db_path,
            CHALLENGE_ID,
        )["state"] == "used"

        assert env.policy_count() == 1

        env.receipt_service.create_receipt_for_request.assert_not_called()

    print("Test 12 passed: Existing outcome protected")


    print(
        "\nAll 12 expiration tests passed!"
    )


if __name__ == "__main__":

    run_tests()