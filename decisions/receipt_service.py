from typing import Protocol


class ReceiptService(Protocol):

    def create_receipt_for_request(
        self,
        request_id: str,
    ) -> dict:
        """
        Create or retrieve the receipt for an
        authoritative finalised request.

        Must be idempotent.

        Person 4 owns receipt construction,
        salt generation, commitment calculation,
        persistence and Cardano registration.
        """
        ...