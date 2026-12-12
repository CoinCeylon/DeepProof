"""
DeepProof - Receipt Verification Router

Owner: Person 2
Reference: Receipt Verification Implementation Plan v3

Exposes the combined receipt verification endpoint.
"""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException

from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
    ReceiptVerificationResult,
)

from request_management.app.services.receipt_verification_service import (
    ReceiptVerificationService,
    has_empty_evidence,
)


# --------------------------------------------------
# Swagger request example
# Synthetic documentation data only
# --------------------------------------------------

RECEIPT_REQUEST_EXAMPLE = {
    "receipt": {
        "version": 1,
        "receiptId": (
            "rcpt_550e8400-e29b-41d4-a716-446655440002"
        ),
        "requestId": (
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        "requestHash": "a" * 64,
        "outcome": "DIRECTLY_AUTHORISED",
        "policyVersion": 1,
        "reasonCode": "SENDER_CONFIRMED",
        "evidence": [
            {
                "signedPayload": {
                    "version": 1,
                    "requestId": (
                        "req_550e8400-e29b-41d4-a716-446655440000"
                    ),
                    "requestHash": "a" * 64,
                    "requesterId": "alex",
                    "expectedSenderId": "mum",
                    "deviceId": "device_mum",
                    "decision": "CONFIRMED",
                    "challengeId": (
                        "ch_550e8400-e29b-41d4-a716-446655440001"
                    ),
                    "challengeCommitment": "b" * 64,
                    "policyVersion": 1,
                    "expiresAt": "2026-11-24T12:10:00Z",
                    "signedAt": "2026-11-24T12:03:00Z",
                },
                "signature": "dGVzdA==",
                "receivedAt": "2026-11-24T12:03:00Z",
                "acceptedAt": "2026-11-24T12:03:01Z",
                "policyDecisionId": "policy_decision_test_001",
            }
        ],
        "createdAt": "2026-11-24T12:03:01Z",
    },
    "salt": "c" * 64,
    "cardano": {
        "network": "preprod",
        "metadataLabel": 2026,
        "commitment": "d" * 64,
        "txHash": "e" * 64,
        "status": "CONFIRMED",
    },
}


# --------------------------------------------------
# Swagger response examples
# --------------------------------------------------

RECEIPT_VERIFICATION_RESPONSES = {
    200: {
        "description": (
            "Verification report generated successfully. "
            "Individual checks may be true, false or null."
        ),
        "content": {
            "application/json": {
                "examples": {
                    "all_checks_pass": {
                        "summary": "All verification checks pass",
                        "value": {
                            "signatureValid": True,
                            "requestBindingValid": True,
                            "validWhenSigned": True,
                            "historicalAcceptanceValid": True,
                            "outcomeConsistencyValid": True,
                            "trustedNow": True,
                            "cardanoCommitmentValid": True,
                            "midnightHistoricalProofValid": None,
                            "overallReceiptValid": True,
                            "cardanoVerification": {
                                "cardanoCommitmentValid": True,
                                "status": "VALID",
                                "network": "preprod",
                                "metadataLabel": 2026,
                                "txHash": "e" * 64,
                                "computedCommitment": "d" * 64,
                                "onChainCommitment": "d" * 64,
                                "errorCode": None,
                            },
                        },
                    },
                    "device_suspended": {
                        "summary": "Device suspended after signing",
                        "value": {
                            "signatureValid": True,
                            "requestBindingValid": True,
                            "validWhenSigned": True,
                            "historicalAcceptanceValid": True,
                            "outcomeConsistencyValid": True,
                            "trustedNow": False,
                            "cardanoCommitmentValid": True,
                            "midnightHistoricalProofValid": None,
                            "overallReceiptValid": True,
                            "cardanoVerification": {
                                "cardanoCommitmentValid": True,
                                "status": "VALID",
                                "network": "preprod",
                                "metadataLabel": 2026,
                                "txHash": "e" * 64,
                                "computedCommitment": "d" * 64,
                                "onChainCommitment": "d" * 64,
                                "errorCode": None,
                            },
                        },
                    },
                    "invalid_signature": {
                        "summary": (
                            "Invalid signature despite matching "
                            "Cardano commitment"
                        ),
                        "value": {
                            "signatureValid": False,
                            "requestBindingValid": True,
                            "validWhenSigned": True,
                            "historicalAcceptanceValid": False,
                            "outcomeConsistencyValid": None,
                            "trustedNow": True,
                            "cardanoCommitmentValid": True,
                            "midnightHistoricalProofValid": None,
                            "overallReceiptValid": False,
                            "cardanoVerification": {
                                "cardanoCommitmentValid": True,
                                "status": "VALID",
                                "network": "preprod",
                                "metadataLabel": 2026,
                                "txHash": "e" * 64,
                                "computedCommitment": "d" * 64,
                                "onChainCommitment": "d" * 64,
                                "errorCode": None,
                            },
                        },
                    },
                    "cardano_unavailable": {
                        "summary": "Cardano service unavailable",
                        "value": {
                            "signatureValid": True,
                            "requestBindingValid": True,
                            "validWhenSigned": True,
                            "historicalAcceptanceValid": True,
                            "outcomeConsistencyValid": True,
                            "trustedNow": True,
                            "cardanoCommitmentValid": None,
                            "midnightHistoricalProofValid": None,
                            "overallReceiptValid": None,
                            "cardanoVerification": {
                                "cardanoCommitmentValid": None,
                                "status": "UNAVAILABLE",
                                "network": "preprod",
                                "metadataLabel": 2026,
                                "txHash": "e" * 64,
                                "computedCommitment": None,
                                "onChainCommitment": None,
                                "errorCode": (
                                    "CARDANO_SERVICE_UNAVAILABLE"
                                ),
                            },
                        },
                    },
                },
            },
        },
    },
    400: {
        "description": "Invalid receipt evidence configuration",
        "content": {
            "application/json": {
                "example": {
                    "detail": {
                        "code": "INVALID_RECEIPT_EVIDENCE",
                        "message": (
                            "Only UNVERIFIED receipts may "
                            "contain no signed evidence."
                        ),
                    },
                },
            },
        },
    },
}

# --------------------------------------------------
# 1. Router configuration
# --------------------------------------------------

router = APIRouter(
    prefix="/api/receipts",
    tags=["Receipt Verification"],
)


# --------------------------------------------------
# 2. Service dependency
# --------------------------------------------------

def get_receipt_verification_service(
) -> ReceiptVerificationService:

    return ReceiptVerificationService()


# --------------------------------------------------
# 3. Combined receipt verification endpoint
# --------------------------------------------------


@router.post(
    "/verify",
    response_model=ReceiptVerificationResult,
    status_code=200,
    summary="Verify a DeepProof receipt",
    responses=RECEIPT_VERIFICATION_RESPONSES,
)
async def verify_receipt(
    envelope: Annotated[
        ReceiptEnvelope,
        Body(
            openapi_examples={
                "sample_receipt": {
                    "summary": "Synthetic DeepProof receipt",
                    "description": (
                        "Structurally valid documentation example. "
                        "Hashes, signatures and transaction references "
                        "are illustrative and are not genuine "
                        "cryptographic evidence."
                    ),
                    "value": RECEIPT_REQUEST_EXAMPLE,
                },
            },
        ),
    ],
    service: Annotated[
        ReceiptVerificationService,
        Depends(get_receipt_verification_service),
    ],
) -> ReceiptVerificationResult:

    """
    Verify a receipt using independent signature,
    request binding, historical acceptance, outcome consistency,
    device trust, historical Midnight corroboration proof
    and Cardano checks.

    midnightHistoricalProofValid reports validation of
    authoritative historical accepted corroboration proof
    records. It is null for direct-only or empty evidence,
    or when historical proof validity cannot be established.

    This does not generate a new Midnight proof or perform
    fresh cryptographic proof execution.

    Each verification field may be:

    - true: The check passed.
    - false: The check failed.
    - null: The check is unavailable, indeterminate
      or not applicable.

    overallReceiptValid is the authoritative aggregate of applicable
    historical verification checks, including historical Midnight
    corroboration proof validation when required.

    True means all required checks passed.
    False means at least one required check failed.
    Null means validity could not be established.

    Current device trust is independent of historical receipt validity.
    A valid receipt does not necessarily represent an authorised request.

    HTTP 200 indicates that a verification report
    was generated, not that every check passed.

    A matching Cardano commitment does not override
    failed signature or request binding checks.

    This endpoint does not modify the original receipt
    or recalculate its historical outcome.
    """

    if (
        has_empty_evidence(envelope)
        and envelope.receipt.outcome != "UNVERIFIED"
    ):

        raise HTTPException(
            status_code=400,
            detail={
                "code": "INVALID_RECEIPT_EVIDENCE",
                "message": (
                    "Only UNVERIFIED receipts may "
                    "contain no signed evidence."
                ),
            },
        )

    return await service.verify_receipt(envelope)
