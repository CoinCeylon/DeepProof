"""Authoritative aggregation of independent receipt verification results.

This module evaluates historical receipt validity, not whether the
original request was authorised or whether a device remains trusted.

It performs no database writes, network requests, signing, proof
generation, receipt registration or historical outcome recalculation.
"""

from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
    ReceiptVerificationResult,
    VerificationValue,
)

from request_management.app.services.receipt_verification_service import (
    aggregate_verification_results,
)


def derive_overall_receipt_validity(
    envelope: ReceiptEnvelope,
    report: ReceiptVerificationResult,
) -> VerificationValue:
    """Return True, False or None using applicable backend checks.

    True:
        Every required historical verification check passed.

    False:
        At least one required check conclusively failed.

    None:
        Required verification could not be established and no
        conclusive failure is known.

    Current device trust is deliberately excluded from historical
    receipt validity and remains an independent verification result.
    """

    receipt = envelope.receipt
    evidence = receipt.evidence

    if not evidence and receipt.outcome != "UNVERIFIED":
        return False

    required: list[VerificationValue] = [
        report.requestBindingValid,
        report.outcomeConsistencyValid,
        report.cardanoCommitmentValid,
    ]

    contains_corroboration = any(
        item.signedPayload.get("decision") == "CORROBORATED"
        for item in evidence
    )

    requires_midnight = (
        contains_corroboration
        or receipt.outcome == "CORROBORATED_NOT_AUTHORISED"
    )

    if requires_midnight:
        required.append(report.midnightHistoricalProofValid)

    elif report.midnightHistoricalProofValid is False:
        required.append(False)

    elif report.midnightHistoricalProofValid is True:
        # An unexpected proof result cannot establish applicability.
        required.append(None)

    evidence_checks = [
        report.signatureValid,
        report.validWhenSigned,
        report.historicalAcceptanceValid,
    ]

    if evidence:
        required.extend(evidence_checks)

    else:
        # Only an UNVERIFIED receipt may have no signed evidence.
        # Evidence-dependent checks must genuinely be inapplicable.
        for value in evidence_checks:
            if value is False:
                required.append(False)
            elif value is not None:
                required.append(None)

    return aggregate_verification_results(required)
