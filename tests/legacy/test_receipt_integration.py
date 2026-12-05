from unittest.mock import patch

from legacy_receipt_fixtures import (
    make_finalisation,
    make_valid_envelope,
)

from app.cardano_client import (
    CardanoUnavailableError,
)

from decisions.receipt_trigger import (
    trigger_receipt_after_commit,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)


class MockIdempotentReceiptService:

    def __init__(self):

        self.receipts = {}
        self.fail = False
        self.created_count = 0

    def create_receipt_for_request(
        self,
        request_id,
    ):

        if self.fail:
            raise CardanoUnavailableError(
                "Registration unavailable",
                retryable=True,
            )

        if request_id not in self.receipts:

            self.receipts[request_id] = (
                make_valid_envelope(request_id)
            )

            self.created_count += 1

        return self.receipts[request_id]


service = MockIdempotentReceiptService()

finalisation = make_finalisation()

original_finalisation = finalisation.copy()


with patch(
    "decisions.receipt_trigger.get_finalisation_record",
    return_value=finalisation,
):

    service.fail = True

    failed = trigger_receipt_after_commit(
        request_id=REQUEST_ID,
        receipt_service=service,
    )

    assert failed["status"] == (
        "RETRY_REQUIRED"
    )

    assert finalisation == original_finalisation

    assert failed["retryable"] is True

    print("Test 1 passed: Failure preserves outcome")

    service.fail = False

    first = trigger_receipt_after_commit(
        request_id=REQUEST_ID,
        receipt_service=service,
    )

    second = trigger_receipt_after_commit(
        request_id=REQUEST_ID,
        receipt_service=service,
    )

    assert first["status"] == "TRIGGERED"
    assert second["status"] == "TRIGGERED"

    assert (
        first["receiptResult"]
        == second["receiptResult"]
    )

    assert service.created_count == 1

    print("Test 2 passed: Idempotent receipt retry")


print("\nAll 2 mock receipt integration tests passed!")