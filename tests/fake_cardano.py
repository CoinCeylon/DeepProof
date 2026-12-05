from copy import deepcopy
from shared.receipt_commitment import compute_receipt_commitment

class FakeCardanoClient:
    def __init__(self):
        self.lookups = []
        self.registrations = []

    def get_receipt_by_request_id(self, request_id):
        self.lookups.append(request_id)
        return None

    def register_receipt(self, receipt):
        self.registrations.append(
            deepcopy(receipt)
        )

        salt = "ab" * 32

        return {
            "receipt": deepcopy(receipt),
            "salt": salt,
            "cardano": {
                "network": "preprod",
                "metadataLabel": 2026,
                "commitment": compute_receipt_commitment(
                    receipt,
                    salt,
                ),
                "txHash": None,
                "status": "PENDING",
            },
        }
