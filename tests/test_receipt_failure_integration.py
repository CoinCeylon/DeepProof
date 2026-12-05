"""Verify P3 uses P4 failure classification after commit."""

from unittest.mock import Mock

import pytest

from app.cardano_client import (
    CardanoVerificationError,
    CardanoConflictError,
    CardanoRejectedError,
    CardanoReconciliationError,
    CardanoUnavailableError,
    CardanoResponseError,
)

from decisions.receipt_trigger import (
    trigger_receipt_after_commit,
)

from decisions.receipt_recovery import (
    recover_pending_receipts,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)


@pytest.mark.parametrize(
    "error,status,retryable",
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
            CardanoUnavailableError(
                "failure",
                retryable=False,
            ),
            "RETRY_REQUIRED",
            False,
        ),
        (
            CardanoUnavailableError("failure"),
            "RETRY_REQUIRED",
            None,
        ),
        (
            CardanoResponseError("failure"),
            "INVALID_SERVICE_RESPONSE",
            None,
        ),
        (
            RuntimeError("Private internal information"),
            "RECEIPT_PROCESSING_FAILED",
            None,
        ),
    ],
)
def test_post_commit_failure_classification(
    monkeypatch,
    error,
    status,
    retryable,
):

    finalisation = {
        "requestId": REQUEST_ID,
        "isFinal": True,
        "outcome": "DIRECTLY_AUTHORISED",
    }

    original = finalisation.copy()

    monkeypatch.setattr(
        "decisions.receipt_trigger.get_finalisation_record",
        lambda request_id: finalisation,
    )

    service = Mock()

    service.create_receipt_for_request.side_effect = error

    result = trigger_receipt_after_commit(
        request_id=REQUEST_ID,
        receipt_service=service,
    )

    assert result == {
        "requestId": REQUEST_ID,
        "status": status,
        "retryable": retryable,
    }

    assert finalisation == original

    service.create_receipt_for_request.assert_called_once_with(
        REQUEST_ID
    )

    assert "Private internal information" not in str(result)


def test_recovery_preserves_permanent_failure(monkeypatch):

    source = Mock()

    source.get_pending_receipt_request_ids.return_value = [
        REQUEST_ID,
        REQUEST_ID,
    ]

    trigger = Mock(
        side_effect=CardanoConflictError("Conflict")
    )

    monkeypatch.setattr(
        "decisions.receipt_recovery.trigger_receipt_after_commit",
        trigger,
    )

    results = recover_pending_receipts(
        recovery_source=source,
        receipt_service=Mock(),
    )

    assert results == [
        {
            "requestId": REQUEST_ID,
            "status": "RECEIPT_CONFLICT",
            "retryable": False,
        }
    ]

    assert trigger.call_count == 1


def test_invalid_recovery_response(monkeypatch):

    source = Mock()

    source.get_pending_receipt_request_ids.return_value = [
        REQUEST_ID,
    ]

    monkeypatch.setattr(
        "decisions.receipt_recovery.trigger_receipt_after_commit",
        Mock(return_value=None),
    )

    results = recover_pending_receipts(
        recovery_source=source,
        receipt_service=Mock(),
    )

    assert results == [
        {
            "requestId": REQUEST_ID,
            "status": "INVALID_SERVICE_RESPONSE",
            "retryable": None,
        }
    ]
