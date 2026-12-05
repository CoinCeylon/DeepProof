from decisions.result_service import (
    build_result_response,
)


def check(
    outcome,
    reason_code,
    is_final,
):

    result = build_result_response({
        "requestId": "req_test",
        "outcome": outcome,
        "reasonCode": reason_code,
        "policyVersion": 1,
        "isFinal": is_final,
    })

    assert result["outcome"] == outcome
    assert result["reasonCode"] == reason_code
    assert result["isFinal"] is is_final
    assert result["policyVersion"] == 1
    assert result["reason"]


cases = [
    (
        "DIRECTLY_AUTHORISED",
        "SENDER_CONFIRMED",
        True,
    ),
    (
        "REJECTED",
        "SENDER_REJECTED",
        True,
    ),
    (
        "CORROBORATED_NOT_AUTHORISED",
        "THRESHOLD_MET",
        True,
    ),
    (
        "UNVERIFIED",
        "CORROBORATION_CONFLICT",
        True,
    ),
    (
        "UNVERIFIED",
        "CORROBORATION_CONCERN",
        True,
    ),
    (
        "UNVERIFIED",
        "THRESHOLD_NOT_MET",
        True,
    ),
    (
        "UNVERIFIED",
        "NO_CORROBORATION",
        True,
    ),
    (
        "UNVERIFIED",
        "AWAITING_RESPONSES",
        False,
    ),
]


for number, case in enumerate(cases, 1):

    check(*case)

    print(f"Test {number} passed")


print("\nAll 8 result service tests passed!")