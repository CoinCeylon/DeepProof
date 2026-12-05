from unittest.mock import patch

from legacy_receipt_fixtures import (
    make_finalisation,
    make_valid_envelope,
)

from decisions.receipt_trigger import (
    trigger_receipt_after_commit,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)


class MockReceiptService:

    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def create_receipt_for_request(
        self,
        request_id,
    ):

        self.calls.append(request_id)

        if self.fail:
            raise RuntimeError(
                "Receipt service unavailable"
            )

        return make_valid_envelope(request_id)


def run(finalisation, service):

    with patch(
        "decisions.receipt_trigger.get_finalisation_record",
        return_value=finalisation,
    ):

        return trigger_receipt_after_commit(
            request_id=REQUEST_ID,
            receipt_service=service,
        )


# Test 1: Missing finalisation.
service = MockReceiptService()

assert run(None, service)["status"] == (
    "NOT_FINALISED"
)

assert service.calls == []

print("Test 1 passed")


# Test 2: Provisional outcome.
service = MockReceiptService()

assert run(
    {"isFinal": False},
    service,
)["status"] == "NOT_FINALISED"

assert service.calls == []

print("Test 2 passed")


# Test 3: Final outcome.
service = MockReceiptService()

result = run(
    make_finalisation(),
    service,
)

assert result["status"] == "TRIGGERED"

assert service.calls == [REQUEST_ID]

print("Test 3 passed")


# Test 4: Receipt failure.
service = MockReceiptService(fail=True)

assert run(
    {"isFinal": True},
    service,
)["status"] == "RECEIPT_PROCESSING_FAILED"

print("Test 4 passed")


# Test 5: Original finalisation unchanged.
finalisation = {
    "isFinal": True,
    "outcome": "DIRECTLY_AUTHORISED",
}

run(
    finalisation,
    MockReceiptService(fail=True),
)

assert finalisation == {
    "isFinal": True,
    "outcome": "DIRECTLY_AUTHORISED",
}

print("Test 5 passed")


# Test 6: Invalid receipt response.
class InvalidReceiptService:

    def create_receipt_for_request(
        self,
        request_id,
    ):
        return None


assert run(
    {"isFinal": True},
    InvalidReceiptService(),
)["status"] == "INVALID_SERVICE_RESPONSE"

print("Test 6 passed")


print("\nAll 6 receipt trigger tests passed!")