from unittest.mock import patch

from decisions.receipt_recovery import (
    recover_pending_receipts,
)


class MockRecoverySource:

    def __init__(self, request_ids):
        self.request_ids = request_ids

    def get_pending_receipt_request_ids(self):
        return self.request_ids


class MockReceiptService:
    pass


def trigger(*, request_id, receipt_service):

    return {
        "requestId": request_id,
        "status": "TRIGGERED",
    }


def run(request_ids):

    with patch(
        "decisions.receipt_recovery.trigger_receipt_after_commit",
        side_effect=trigger,
    ) as mocked:

        results = recover_pending_receipts(
            recovery_source=MockRecoverySource(
                request_ids
            ),
            receipt_service=MockReceiptService(),
        )

        return results, mocked.call_count


# Test 1: No pending receipts.
results, count = run([])

assert results == []
assert count == 0

print("Test 1 passed")


# Test 2: Single pending receipt.
results, count = run(["req_1"])

assert len(results) == 1
assert count == 1

print("Test 2 passed")


# Test 3: Multiple pending receipts.
results, count = run(
    ["req_1", "req_2"]
)

assert len(results) == 2
assert count == 2

print("Test 3 passed")


# Test 4: Duplicate request IDs.
results, count = run(
    ["req_1", "req_1", "req_2"]
)

assert len(results) == 2
assert count == 2

print("Test 4 passed")


# Test 5: Invalid recovery response.
for invalid in (None, {}, "invalid", ()):

    try:
        run(invalid)

    except ValueError:
        pass

    else:
        raise AssertionError(
            "Expected invalid response error"
        )

print("Test 5 passed")


# Test 6: Invalid request identifier.
for invalid in ("", " ", None, 123):

    try:
        run([invalid])

    except ValueError:
        pass

    else:
        raise AssertionError(
            "Expected invalid identifier error"
        )

print("Test 6 passed")


print("\nAll 6 receipt recovery tests passed!")