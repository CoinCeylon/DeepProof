"""Shared valid receipt fixtures for legacy tests."""

from app.receipt_service import build_receipt

from shared.receipt_commitment import (
    compute_receipt_commitment,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)


def make_finalisation():

    return {
        "requestId": REQUEST_ID,
        "requestHash": "a" * 64,
        "outcome": "UNVERIFIED",
        "policyVersion": 1,
        "reasonCode": "NO_CORROBORATION",
        "finalisedAt": "2026-11-26T12:10:00Z",
        "isFinal": True,
    }


def make_valid_envelope(request_id):

    finalisation = make_finalisation()

    receipt = build_receipt(
        receipt_id=(
            "rcpt_550e8400-e29b-41d4-a716-446655440001"
        ),
        request_id=request_id,
        request_hash=finalisation["requestHash"],
        outcome=finalisation["outcome"],
        policy_version=finalisation["policyVersion"],
        reason_code=finalisation["reasonCode"],
        finalised_at=finalisation["finalisedAt"],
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
