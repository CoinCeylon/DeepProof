
"""Person 3 and Person 4 receipt trigger compatibility tests."""

from copy import deepcopy

import pytest

from app.cardano_client import (
    CardanoClientError,
    CardanoConflictError,
    CardanoRejectedError,
    CardanoVerificationError,
    CardanoReconciliationError,
    CardanoUnavailableError,
    CardanoResponseError,
)

from app.receipt_service import (
    ReceiptConstructionError,
    ReceiptOrchestrationError,
    build_receipt,
)

from app.receipt_trigger_support import (
    ReceiptTriggerAdapter,
    classify_receipt_failure,
)

from shared.receipt_commitment import (
    compute_receipt_commitment,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

OTHER_REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440099"
)

RECEIPT_ID = (
    "rcpt_550e8400-e29b-41d4-a716-446655440001"
)


def make_envelope():

    receipt = build_receipt(
        receipt_id=RECEIPT_ID,
        request_id=REQUEST_ID,
        request_hash="a" * 64,
        outcome="UNVERIFIED",
        policy_version=1,
        reason_code="NO_CORROBORATION",
        finalised_at="2026-11-26T12:10:00Z",
        accepted_evidence=[],
    )

    salt = "ab" * 32

    return {
        "receipt": receipt,
        "salt": salt,
        "cardano": {
            "network": "preprod",
            "metadataLabel": 2026,
            "commitment": compute_receipt_commitment(
                receipt,
                salt,
            ),
            "txHash": "c" * 64,
            "status": "CONFIRMED",
        },
    }


class FakeReceiptService:

    def __init__(self, result):
        self.result = result
        self.calls = []

    def create_receipt_for_request(self, request_id):
        self.calls.append(request_id)

        if isinstance(self.result, Exception):
            raise self.result

        return deepcopy(self.result)


def test_trigger_accepts_valid_receipt():

    envelope = make_envelope()
    service = FakeReceiptService(envelope)

    adapter = ReceiptTriggerAdapter(service)

    assert adapter.create_receipt_for_request(
        REQUEST_ID
    ) == envelope

    assert service.calls == [REQUEST_ID]


@pytest.mark.parametrize(
    "status",
    [
        "PENDING",
        "FAILED",
        "UNAVAILABLE",
    ],
)
def test_trigger_preserves_registration_status(status):

    envelope = make_envelope()
    envelope["cardano"]["status"] = status

    adapter = ReceiptTriggerAdapter(
        FakeReceiptService(envelope)
    )

    result = adapter.create_receipt_for_request(
        REQUEST_ID
    )

    assert result["cardano"]["status"] == status


def test_trigger_rejects_nested_request_mismatch():

    envelope = make_envelope()

    envelope["receipt"]["requestId"] = (
        OTHER_REQUEST_ID
    )

    envelope["cardano"]["commitment"] = (
        compute_receipt_commitment(
            envelope["receipt"],
            envelope["salt"],
        )
    )

    adapter = ReceiptTriggerAdapter(
        FakeReceiptService(envelope)
    )

    with pytest.raises(CardanoResponseError):
        adapter.create_receipt_for_request(
            REQUEST_ID
        )


def test_trigger_rejects_outer_request_mismatch():

    envelope = make_envelope()
    envelope["requestId"] = OTHER_REQUEST_ID

    adapter = ReceiptTriggerAdapter(
        FakeReceiptService(envelope)
    )

    with pytest.raises(CardanoResponseError):
        adapter.create_receipt_for_request(
            REQUEST_ID
        )


@pytest.mark.parametrize(
    "result",
    [
        None,
        [],
        {},
        {"receipt": None},
    ],
)
def test_trigger_rejects_invalid_service_result(result):

    adapter = ReceiptTriggerAdapter(
        FakeReceiptService(result)
    )

    with pytest.raises(CardanoResponseError):
        adapter.create_receipt_for_request(
            REQUEST_ID
        )


def test_trigger_rejects_invalid_commitment():

    envelope = make_envelope()
    envelope["cardano"]["commitment"] = "d" * 64

    adapter = ReceiptTriggerAdapter(
        FakeReceiptService(envelope)
    )

    with pytest.raises(CardanoResponseError):
        adapter.create_receipt_for_request(
            REQUEST_ID
        )


def test_trigger_invalid_identifier_prevents_call():

    service = FakeReceiptService(make_envelope())

    adapter = ReceiptTriggerAdapter(service)

    with pytest.raises(ReceiptConstructionError):
        adapter.create_receipt_for_request(
            "invalid-request"
        )

    assert service.calls == []


@pytest.mark.parametrize(
    "dependency",
    [None, {}, object()],
)
def test_invalid_receipt_service_dependency(dependency):

    with pytest.raises(TypeError):
        ReceiptTriggerAdapter(dependency)


def test_trigger_propagates_original_failure():

    error = CardanoReconciliationError(
        "Reconciliation required",
        retryable=True,
    )

    service = FakeReceiptService(error)

    adapter = ReceiptTriggerAdapter(service)

    with pytest.raises(
        CardanoReconciliationError
    ) as result:
        adapter.create_receipt_for_request(
            REQUEST_ID
        )

    assert result.value is error
    assert service.calls == [REQUEST_ID]


@pytest.mark.parametrize(
    "error,expected_status,expected_retryable",
    [
        (
            CardanoVerificationError("failure"),
            "VERIFICATION_FAILED",
            False,
        ),
        (
            CardanoConflictError("failure"),
            "RECEIPT_CONFLICT",
            False,
        ),
        (
            CardanoRejectedError("failure"),
            "RECEIPT_REJECTED",
            False,
        ),
        (
            ReceiptConstructionError("failure"),
            "RECEIPT_REJECTED",
            False,
        ),
        (
            CardanoReconciliationError("failure"),
            "RECONCILIATION_REQUIRED",
            True,
        ),
        (
            CardanoUnavailableError(
                "failure",
                retryable=True,
            ),
            "RETRY_REQUIRED",
            True,
        ),
        (
            CardanoUnavailableError("failure"),
            "RETRY_REQUIRED",
            None,
        ),
        (
            CardanoUnavailableError(
                "failure",
                retryable=False,
            ),
            "RETRY_REQUIRED",
            False,
        ),
        (
            CardanoResponseError("failure"),
            "INVALID_SERVICE_RESPONSE",
            None,
        ),
        (
            ReceiptOrchestrationError("failure"),
            "RECEIPT_PROCESSING_FAILED",
            None,
        ),
        (
            CardanoClientError("failure"),
            "RECEIPT_PROCESSING_FAILED",
            None,
        ),
        (
            RuntimeError("failure"),
            "RECEIPT_PROCESSING_FAILED",
            None,
        ),
    ],
)
def test_receipt_failure_classification(
    error,
    expected_status,
    expected_retryable,
):

    assert classify_receipt_failure(error) == {
        "status": expected_status,
        "retryable": expected_retryable,
    }


def test_failure_classification_does_not_expose_details():

    result = classify_receipt_failure(
        RuntimeError("Internal database information")
    )

    assert "Internal database information" not in (
        str(result)
    )
