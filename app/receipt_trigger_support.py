
"""Person 4 receipt trigger and recovery integration support."""

from app.cardano_client import (
    CardanoClientError,
    CardanoConflictError,
    CardanoRejectedError,
    CardanoVerificationError,
    CardanoReconciliationError,
    CardanoUnavailableError,
    CardanoResponseError,
    validate_receipt_envelope,
)

from app.receipt_service import (
    ReceiptConstructionError,
    ReceiptOrchestrationError,
    require_identifier,
)


class ReceiptAttemptSkipped(CardanoResponseError):
    """An existing durable recovery state prevents another attempt."""

    def __init__(self, state):
        statuses = {
            "COMPLETE": "ALREADY_COMPLETE",
            "IN_PROGRESS": "ALREADY_IN_PROGRESS",
            "BLOCKED": "RECOVERY_BLOCKED",
        }

        if state not in statuses:
            raise ValueError("INVALID_RECEIPT_RECOVERY_STATE")

        self.state = state
        self.status = statuses[state]

        super().__init__(self.status)


def classify_receipt_failure(error):
    """
    Classify receipt failures for the finalisation workflow.

    These are proposed integration statuses.
    No automatic retry is performed.
    """

    if isinstance(error, CardanoVerificationError):
        return {
            "status": "VERIFICATION_FAILED",
            "retryable": False,
        }

    if isinstance(error, CardanoConflictError):
        return {
            "status": "RECEIPT_CONFLICT",
            "retryable": False,
        }

    if isinstance(
        error,
        (
            CardanoRejectedError,
            ReceiptConstructionError,
        ),
    ):
        return {
            "status": "RECEIPT_REJECTED",
            "retryable": False,
        }

    if isinstance(error, CardanoReconciliationError):
        return {
            "status": "RECONCILIATION_REQUIRED",
            "retryable": True,
        }

    if isinstance(error, CardanoUnavailableError):
        return {
            "status": "RETRY_REQUIRED",
            "retryable": error.retryable,
        }

    if isinstance(error, ReceiptAttemptSkipped):
        return {
            "status": error.status,
            "retryable": False,
        }

    if isinstance(error, CardanoResponseError):
        return {
            "status": "INVALID_SERVICE_RESPONSE",
            "retryable": None,
        }

    if isinstance(
        error,
        (
            ReceiptOrchestrationError,
            CardanoClientError,
        ),
    ):
        return {
            "status": "RECEIPT_PROCESSING_FAILED",
            "retryable": None,
        }

    return {
        "status": "RECEIPT_PROCESSING_FAILED",
        "retryable": None,
    }


class ReceiptTriggerAdapter:
    """
    Validate the Person 4 receipt service integration boundary.

    Person 3 remains responsible for calling this service
    only after authoritative finalisation commits.
    """

    def __init__(self, receipt_service):

        method = getattr(
            receipt_service,
            "create_receipt_for_request",
            None,
        )

        if not callable(method):
            raise TypeError(
                "Invalid receipt service dependency"
            )

        self.receipt_service = receipt_service

    def create_receipt_for_request(self, request_id):

        require_identifier(request_id, "req_")

        result = (
            self.receipt_service
            .create_receipt_for_request(request_id)
        )

        if not isinstance(result, dict):
            raise CardanoResponseError(
                "Invalid receipt service response"
            )

        receipt = result.get("receipt")

        if not isinstance(receipt, dict):
            raise CardanoResponseError(
                "Missing portable receipt"
            )

        if receipt.get("requestId") != request_id:
            raise CardanoResponseError(
                "Receipt request binding mismatch"
            )

        if (
            "requestId" in result
            and result["requestId"] != request_id
        ):
            raise CardanoResponseError(
                "Conflicting outer request identifier"
            )
        return validate_receipt_envelope(
            result,
            expected_request_id=request_id,
)
