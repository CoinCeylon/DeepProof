import sqlite3

from unittest.mock import patch

from decisions.finalisation_workflow import (
    finalise_request,
)


EXISTING = {
    "requestId": "req_test",
    "requestHash": "a" * 64,
    "outcome": "DIRECTLY_AUTHORISED",
    "reasonCode": "SENDER_CONFIRMED",
    "policyVersion": 1,
    "isFinal": True,
    "finalisedAt": "2026-11-23T12:06:00Z",
}


connection = sqlite3.connect(":memory:")

try:

    connection.execute("BEGIN IMMEDIATE")

    with patch(
        "decisions.finalisation_workflow.get_finalisation_record",
        return_value=EXISTING,
    ):

        result = finalise_request(
            request={
                "requestId": "req_test"
            },
            challenge={},
            request_details={},
            policy_snapshot={},
            requester_member_id="member_alex",
            expected_sender_member_id="member_mum",
            corroboration_service=None,
            clock_service=None,
            connection=connection,
        )

        assert result == EXISTING
        assert connection.in_transaction

    print(
        "Test 1 passed: Existing finalisation preserved"
    )

finally:

    connection.rollback()
    connection.close()


print("\nFinalisation persistence guard test passed!")