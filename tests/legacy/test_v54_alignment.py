from decisions.challenge import (
    verify_request_challenge_timing,
)


ISSUED_AT = "2026-11-25T12:00:00Z"
EXPIRES_AT = "2026-11-25T12:10:00Z"


def request_data():

    return {
        "createdAt": ISSUED_AT,
        "expiresAt": EXPIRES_AT,
    }


def challenge_data():

    return {
        "issuedAt": ISSUED_AT,
        "expiresAt": EXPIRES_AT,
    }


def expect_error(code, callback):

    try:
        callback()

    except Exception as exc:

        actual = getattr(exc, "code", None)

        if actual is not None:
            actual = getattr(actual, "value", actual)
        else:
            actual = str(exc)

        assert actual == code, (
            f"Expected {code}, received {actual}"
        )

    else:
        raise AssertionError(
            f"Expected {code}"
        )


# Test 1: Valid timing

assert verify_request_challenge_timing(
    request_data(),
    challenge_data(),
) is True

print("Test 1 passed: Valid timing")


# Test 2: Creation timestamp mismatch

request = request_data()
request["createdAt"] = "2026-11-25T11:59:59Z"

expect_error(
    "REQUEST_CHALLENGE_TIME_MISMATCH",
    lambda: verify_request_challenge_timing(
        request,
        challenge_data(),
    ),
)

print("Test 2 passed: Creation mismatch rejected")


# Test 3: Expiry mismatch

request = request_data()
request["expiresAt"] = "2026-11-25T12:15:00Z"

expect_error(
    "REQUEST_CHALLENGE_TIME_MISMATCH",
    lambda: verify_request_challenge_timing(
        request,
        challenge_data(),
    ),
)

print("Test 3 passed: Expiry mismatch rejected")


# Test 4: Zero-length challenge window

challenge = challenge_data()
challenge["expiresAt"] = ISSUED_AT

expect_error(
    "INVALID_CHALLENGE_WINDOW",
    lambda: verify_request_challenge_timing(
        request_data(),
        challenge,
    ),
)

print("Test 4 passed: Zero-length window rejected")


# Test 5: Expiry before issuance

challenge = challenge_data()
challenge["expiresAt"] = "2026-11-25T11:59:00Z"

expect_error(
    "INVALID_CHALLENGE_WINDOW",
    lambda: verify_request_challenge_timing(
        request_data(),
        challenge,
    ),
)

print("Test 5 passed: Invalid window rejected")


# Test 6: Missing creation timestamp

request = request_data()
del request["createdAt"]

expect_error(
    "INVALID_REQUEST",
    lambda: verify_request_challenge_timing(
        request,
        challenge_data(),
    ),
)

print("Test 6 passed: Missing timestamp rejected")


# Test 7: Invalid timestamp format

challenge = challenge_data()
challenge["issuedAt"] = "invalid"

expect_error(
    "INVALID_REQUEST",
    lambda: verify_request_challenge_timing(
        request_data(),
        challenge,
    ),
)

print("Test 7 passed: Invalid timestamp rejected")


print("\nAll 7 v5.4 timing tests passed!")