import logging

from app.receipt_trigger_support import (
    classify_receipt_failure,
)

from app.cardano_client import (
    CardanoResponseError,
)

from typing import Protocol

from decisions.receipt_service import ReceiptService

from decisions.receipt_trigger import (
    trigger_receipt_after_commit,
)


logger = logging.getLogger(__name__)


class ReceiptRecoverySource(Protocol):

    def get_pending_receipt_request_ids(
        self,
    ) -> list[str]:
        """
        Return finalised requests requiring receipt
        creation or registration recovery.

        The authoritative source must include missing
        receipts and recoverable registration failures.
        """
        ...


def recover_pending_receipts(
    *,
    recovery_source: ReceiptRecoverySource,
    receipt_service: ReceiptService,
) -> list[dict]:

    request_ids = (
        recovery_source.get_pending_receipt_request_ids()
    )

    if not isinstance(request_ids, list):
        raise ValueError(
            "Invalid recovery source response"
        )

    if any(
        not isinstance(request_id, str)
        or not request_id.strip()
        for request_id in request_ids
    ):
        raise ValueError(
            "Invalid recovery request identifier"
        )

    results = []

    # Preserve order while removing duplicate IDs.
    for request_id in dict.fromkeys(request_ids):

        try:

            result = trigger_receipt_after_commit(
                request_id=request_id,
                receipt_service=receipt_service,
            )

            if not isinstance(result, dict):
                raise CardanoResponseError(
                    "Invalid receipt trigger response"
                )

        except Exception as error:

            failure = classify_receipt_failure(error)

            logger.warning(
                "Receipt recovery attempt failed: %s",
                failure["status"],
            )

            result = {
                "requestId": request_id,
                **failure,
            }

        results.append(result)

    return results