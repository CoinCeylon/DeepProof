"""
DeepProof - Receipt Verification Service

Owner: Person 2
Reference: Receipt Verification Implementation Plan v3
           Updated receipt verification contract

Provides receipt verification orchestration and
independent evidence verification result aggregation.
"""

import logging
from typing import Protocol, Callable, Awaitable

from request_management.app.services.receipt_consistency_service import (
    validate_signed_payload_contract,
    validate_local_request_binding,
    validate_acceptance_timestamps,
    validate_shared_evidence_context,
    validate_local_outcome_consistency,
)

logger = logging.getLogger(__name__)

from request_management.app.models.receipt_verification import (
    VerificationValue,
    ReceiptEnvelope,
    SignedEvidence,
    CardanoVerificationResult,
    ReceiptVerificationResult,
)

from request_management.app.services.cardano_verification_client import (
    CardanoVerificationClient,
    CardanoClientError,
    CardanoServiceUnavailable,
    CardanoServiceHTTPError,
    CardanoServiceInvalidResponse,
)

from request_management.app.config import (
    CARDANO_NETWORK,
    CARDANO_METADATA_LABEL,
)


# --------------------------------------------------
# 1. Multiple-evidence aggregation
# --------------------------------------------------

def normalise_verification_value(
    value: object,
) -> VerificationValue:
    """
    Accept only genuine boolean verification values.

    Malformed or undetermined values must never
    be interpreted as successful verification.
    """

    if value is True:
        return True

    if value is False:
        return False

    return None


def aggregate_verification_results(
    results: list[VerificationValue],
) -> VerificationValue:
    """
    Aggregate applicable individual verification results.

    Rules:
    - False if any applicable result is False.
    - None if no applicable results exist.
    - None if any result is undetermined or malformed
      and no known failure exists.
    - True only if all applicable results are True.
    """

    if not results:
        return None

    if any(result is False for result in results):
        return False

    if any(result is not True for result in results):
        return None

    return True


# --------------------------------------------------
# 2. Empty evidence handling
# --------------------------------------------------

def has_empty_evidence(
    envelope: ReceiptEnvelope,
) -> bool:
    """
    Determine whether a receipt contains no signed evidence.
    """

    return len(envelope.receipt.evidence) == 0


def get_empty_evidence_results(
    envelope: ReceiptEnvelope,
) -> dict[str, VerificationValue]:
    """
    Return evidence-dependent verification values for an
    UNVERIFIED receipt containing no signed evidence.

    Request binding, outcome consistency and Cardano
    commitment verification are evaluated independently.
    """

    if not has_empty_evidence(envelope):
        raise ValueError(
            "Receipt contains signed evidence."
        )

    if envelope.receipt.outcome != "UNVERIFIED":
        raise ValueError(
            "Only UNVERIFIED receipts may use "
            "empty evidence handling."
        )

    return {
        "signatureValid": None,
        "validWhenSigned": None,
        "trustedNow": None,
    }


# --------------------------------------------------
# 3. Verification dependency interface
# --------------------------------------------------

class VerificationDependencies(Protocol):

    async def verify_receipt_request_binding(
        self,
        envelope: ReceiptEnvelope,
    ) -> VerificationValue:
        ...

    async def verify_signature(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        ...

    async def verify_evidence_request_binding(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        ...

    async def verify_historical_device_trust(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        ...

    async def verify_historical_acceptance(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        """
        Verify evidence against authoritative historical
        acceptance records and policy decisions.

        Current device trust must not replace historical
        acceptance verification.
        """
        ...

    async def verify_outcome_consistency(
        self,
        envelope: ReceiptEnvelope,
    ) -> VerificationValue:
        """
        Verify receipt consistency against the authoritative
        finalisation record and complete accepted evidence.

        This must also support legitimate empty-evidence
        UNVERIFIED receipts.
        """
        ...

    async def verify_current_device_trust(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        ...


# --------------------------------------------------
# 4. Unavailable verification dependencies
# --------------------------------------------------

class UnavailableVerificationDependencies:

    async def verify_receipt_request_binding(
        self,
        envelope: ReceiptEnvelope,
    ) -> VerificationValue:
        return None

    async def verify_signature(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        return None

    async def verify_evidence_request_binding(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        return None

    async def verify_historical_device_trust(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        return None

    async def verify_historical_acceptance(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        return None

    async def verify_outcome_consistency(
        self,
        envelope: ReceiptEnvelope,
    ) -> VerificationValue:
        return None

    async def verify_current_device_trust(
        self,
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence,
    ) -> VerificationValue:
        return None


# --------------------------------------------------
# 5. Cardano unavailable response
# --------------------------------------------------

def create_unavailable_cardano_result(
    envelope: ReceiptEnvelope,
    error_code: str,
) -> CardanoVerificationResult:

    return CardanoVerificationResult(
        cardanoCommitmentValid=None,
        status="UNAVAILABLE",
        network=CARDANO_NETWORK,
        metadataLabel=CARDANO_METADATA_LABEL,
        txHash=envelope.cardano.txHash,
        computedCommitment=None,
        onChainCommitment=None,
        errorCode=error_code,
    )


# --------------------------------------------------
# 6. Combined receipt verification service
# --------------------------------------------------

class ReceiptVerificationService:

    def __init__(
        self,
        dependencies: VerificationDependencies | None = None,
        cardano_client: CardanoVerificationClient | None = None,
    ):

        self.dependencies = (
            dependencies
            if dependencies is not None
            else UnavailableVerificationDependencies()
        )

        self.cardano_client = (
            cardano_client
            if cardano_client is not None
            else CardanoVerificationClient()
        )

    async def _check(
        self,
        check: Callable[..., Awaitable[VerificationValue]],
        envelope: ReceiptEnvelope,
        evidence: SignedEvidence | None = None,
    ) -> VerificationValue:
        try:
            snapshot = envelope.model_copy(deep=True)
            if evidence is None:
                value = await check(snapshot)
            else:
                value = await check(snapshot, evidence.model_copy(deep=True))
            return normalise_verification_value(value)
        except Exception:
            logger.warning("Receipt verification dependency failed")
            return None

    async def verify_receipt(
        self,
        envelope: ReceiptEnvelope,
    ) -> ReceiptVerificationResult:
        if has_empty_evidence(envelope):
            get_empty_evidence_results(envelope)

        deps = self.dependencies
        binding_results = [
            validate_shared_evidence_context(envelope),
            await self._check(deps.verify_receipt_request_binding, envelope),
        ]
        signature_results = []
        historical_trust_results = []
        historical_acceptance_results = []
        current_trust_results = []
        midnight_results = []

        midnight_check = getattr(
            deps,
            "verify_historical_midnight_proof",
            None,
        )

        for evidence in envelope.receipt.evidence:
            if evidence.signedPayload.get("decision") == "CORROBORATED":
                midnight_results.append(
                    await self._check(
                        midnight_check,
                        envelope,
                        evidence,
                    )
                    if callable(midnight_check)
                    else None
                )
            signature_results.extend([
                validate_signed_payload_contract(evidence),
                await self._check(deps.verify_signature, envelope, evidence),
            ])
            binding_results.extend([
                validate_local_request_binding(envelope, evidence),
                await self._check(deps.verify_evidence_request_binding, envelope, evidence),
            ])
            historical_trust_results.append(
                await self._check(deps.verify_historical_device_trust, envelope, evidence)
            )
            historical_acceptance_results.extend([
                validate_acceptance_timestamps(envelope, evidence),
                await self._check(deps.verify_historical_acceptance, envelope, evidence),
            ])
            current_trust_results.append(
                await self._check(deps.verify_current_device_trust, envelope, evidence)
            )

        outcome_consistency_valid = aggregate_verification_results([
            validate_local_outcome_consistency(envelope),
            await self._check(deps.verify_outcome_consistency, envelope),
        ])
        cardano_result = await self.verify_cardano(envelope)
        report = ReceiptVerificationResult(
            signatureValid=aggregate_verification_results(signature_results),
            requestBindingValid=aggregate_verification_results(binding_results),
            validWhenSigned=aggregate_verification_results(historical_trust_results),
            historicalAcceptanceValid=aggregate_verification_results(historical_acceptance_results),
            outcomeConsistencyValid=outcome_consistency_valid,
            trustedNow=aggregate_verification_results(current_trust_results),
            cardanoCommitmentValid=cardano_result.cardanoCommitmentValid,
            cardanoVerification=cardano_result,
            midnightHistoricalProofValid=aggregate_verification_results(
                midnight_results
            ),
        )

        # Local import avoids a module-level circular dependency:
        # the validity module reuses the existing aggregation helper.
        from request_management.app.services.receipt_overall_validity import (
            derive_overall_receipt_validity,
        )

        report.overallReceiptValid = derive_overall_receipt_validity(
            envelope,
            report,
        )

        return report

    # ----------------------------------------------
    # 6.8 Cardano commitment verification
    # ----------------------------------------------

    async def verify_cardano(
        self,
        envelope: ReceiptEnvelope,
    ) -> CardanoVerificationResult:

        try:

            return await self.cardano_client.verify_commitment(
                envelope
            )

        except CardanoServiceUnavailable:

            error_code = "CARDANO_SERVICE_UNAVAILABLE"

        except CardanoServiceHTTPError:

            error_code = "CARDANO_SERVICE_HTTP_ERROR"

        except CardanoServiceInvalidResponse:

            error_code = "CARDANO_INVALID_RESPONSE"

        except CardanoClientError:

            error_code = "CARDANO_CLIENT_ERROR"

        return create_unavailable_cardano_result(
            envelope,
            error_code,
        )