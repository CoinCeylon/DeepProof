import logging

from app.receipt_trigger_support import (
    classify_receipt_failure,
    ReceiptAttemptSkipped,
)

from app.cardano_client import (
    CardanoResponseError,
    validate_receipt_envelope,
)

from decisions.receipt_service import ReceiptService

from decisions.finalisation_store import (
    get_finalisation_record,
)


logger = logging.getLogger(__name__)


def trigger_receipt_after_commit(
    *,
    request_id: str,
    receipt_service: ReceiptService,
) -> dict:

    try:

        finalisation = get_finalisation_record(
            request_id
        )

        if (
            finalisation is None
            or finalisation.get("isFinal") is not True
        ):
            return {
                "requestId": request_id,
                "status": "NOT_FINALISED",
            }

        if (
            "requestId" in finalisation
            and finalisation["requestId"] != request_id
        ):
            raise ValueError(
                "FINALISATION_REQUEST_MISMATCH"
            )

        receipt = (
            receipt_service.create_receipt_for_request(
                request_id
            )
        )

        if not isinstance(receipt, dict):
            raise CardanoResponseError(
                "Invalid receipt service response"
            )

        if (
            "requestId" in receipt
            and receipt["requestId"] != request_id
        ):
            raise CardanoResponseError(
                "RECEIPT_REQUEST_MISMATCH"
            )

        receipt = validate_receipt_envelope(
            receipt,
            expected_request_id=request_id,
        )

        portable = receipt["receipt"]

        bindings = {
            "requestHash": "requestHash",
            "outcome": "outcome",
            "policyVersion": "policyVersion",
            "reasonCode": "reasonCode",
            "createdAt": "finalisedAt",
        }

        for receipt_field, finalisation_field in bindings.items():

            if (
                finalisation_field not in finalisation
                or portable[receipt_field]
                != finalisation[finalisation_field]
            ):
                raise CardanoResponseError(
                    "Receipt finalisation binding mismatch"
                )

        return {
            "requestId": request_id,
            "status": "TRIGGERED",
            "receiptResult": receipt,
        }

    except ReceiptAttemptSkipped as skipped:

        if skipped.state == "BLOCKED":
            logger.warning(
                "Receipt recovery blocked; operator review required"
            )
        else:
            logger.debug(
                "Receipt attempt skipped: %s",
                skipped.status,
            )

        return {
            "requestId": request_id,
            "status": skipped.status,
            "retryable": False,
        }

    except Exception as error:

        failure = classify_receipt_failure(error)

        logger.warning(
            "Receipt processing failed: %s",
            failure["status"],
        )

        return {
            "requestId": request_id,
            **failure,
        }