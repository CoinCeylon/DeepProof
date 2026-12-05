from unittest.mock import Mock

from decisions.review_service import (
    get_request_review,
)


def expect_error(
    expected,
    request,
    user_id,
):

    service = Mock()

    service.get_request.return_value = request

    try:

        get_request_review(
            request_service=service,
            request_id="req_test",
            authenticated_user_id=user_id,
            connection=None,
        )

    except ValueError as exc:

        assert str(exc) == expected

    else:

        raise AssertionError(
            f"Expected {expected}"
        )


expect_error(
    "REQUEST_NOT_FOUND",
    None,
    "mum",
)

print("Test 1 passed: Missing request rejected")


expect_error(
    "ACCESS_DENIED",
    {
        "requesterId": "alex",
        "expectedSenderId": "mum",
    },
    "unknown_user",
)

print("Test 2 passed: Unauthorised access rejected")


service = Mock()

service.get_request.return_value = {
    "requesterId": "alex",
    "expectedSenderId": "mum",
}

service.get_challenge_for_request.return_value = None

try:

    get_request_review(
        request_service=service,
        request_id="req_test",
        authenticated_user_id="mum",
        connection=None,
    )

except ValueError as exc:

    assert str(exc) == "CHALLENGE_NOT_FOUND"

else:

    raise AssertionError(
        "Expected missing challenge error"
    )


print("Test 3 passed: Missing challenge rejected")

print("\nAll 3 review service tests passed!")