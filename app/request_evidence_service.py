"""Read-only authoritative request evidence presentation.

This service must only be called after request ownership and
account access have been validated in the same transaction.

It does not create decisions, finalise requests, generate proofs,
register receipts or modify historical evidence.
"""

from types import SimpleNamespace

from app import clock
from app.integration_adapters import (
    AuthoritativeBaseVerificationDependencies,
)
from app.historical_trust_service import (
    validate_historical_trust_reference,
    HistoricalTrustUnavailable,
    HistoricalTrustNotGranted,
)
from app.receipt_verification_support import (
    verify_finalised_receipt,
)
from app.cardano_client import (
    validate_receipt_envelope,
    CardanoResponseError,
)
from app.corroboration_store import get_verified_corroborations

from decisions.integrity import (
    verify_request_integrity,
    DecisionValidationException,
)
from decisions.decision_store import get_accepted_sender_decision
from decisions.historical_trust_store import get_decision_trust
from decisions.finalisation_store import get_finalisation_record


VERIFIED = "VERIFIED"
FAILED = "FAILED"
UNAVAILABLE = "UNAVAILABLE"
NOT_APPLICABLE = "NOT_APPLICABLE"
NOT_REQUIRED = "NOT_REQUIRED"
PENDING = "PENDING"


def verification_status(value):
    if value is True:
        return VERIFIED
    if value is False:
        return FAILED
    return UNAVAILABLE


def evaluate(operation):
    try:
        return verification_status(operation())
    except Exception:
        return UNAVAILABLE


async def evaluate_async(operation, *args):
    try:
        return verification_status(await operation(*args))
    except Exception:
        return UNAVAILABLE


def combine_checks(*checks):
    if FAILED in checks:
        return FAILED

    if all(check == VERIFIED for check in checks):
        return VERIFIED

    return UNAVAILABLE


class StoredDirectEvidence:
    """Adapter for existing authoritative verification methods."""

    def __init__(self, stored):
        self._stored = stored
        self.signedPayload = stored["signedPayload"]
        self.signature = stored["signature"]

    def model_dump(self, *, mode="json"):
        return dict(self._stored)


def historical_reference_status(
    *,
    reference,
    request,
    payload,
    member_id,
    timestamp,
    connection,
):
    if not isinstance(reference, dict):
        return UNAVAILABLE

    try:
        if not isinstance(member_id, str) or not member_id:
            return UNAVAILABLE

        if (
            reference.get("userId")
            != request["expectedSenderId"]
            or reference.get("circleId")
            != request["circleId"]
            or reference.get("deviceId")
            != payload["deviceId"]
            or reference.get("memberId")
            != member_id
        ):
            return FAILED

        observed = clock.parse_internal_timestamp(
            reference["observedAt"]
        )

        expected = clock.parse_internal_timestamp(
            timestamp
        )

        if observed.replace(microsecond=0) != expected:
            return FAILED

        return verification_status(
            validate_historical_trust_reference(
                reference=reference,
                user_id=request["expectedSenderId"],
                member_id=member_id,
                circle_id=request["circleId"],
                device_id=payload["deviceId"],
                connection=connection,
            )
        )

    except HistoricalTrustUnavailable:
        return UNAVAILABLE
    except HistoricalTrustNotGranted:
        return FAILED
    except (KeyError, TypeError, ValueError):
        return FAILED
    except Exception:
        return UNAVAILABLE


def evaluate_corroboration_proofs(
    *,
    request_id,
    corroborations,
    connection,
):
    """Validate original accepted genuine Midnight proof history."""

    from app.receipt_midnight_verification import (
        verify_historical_midnight_evidence,
    )

    if not connection.in_transaction:
        raise RuntimeError(
            "Active evidence transaction required"
        )

    if not corroborations:
        return UNAVAILABLE, None

    statuses = []

    for stored in corroborations:
        try:
            # Use the exact portable evidence fields expected by
            # the existing authoritative historical verifier.
            evidence = {
                field: stored[field]
                for field in (
                    "signedPayload",
                    "signature",
                    "receivedAt",
                    "acceptedAt",
                    "policyDecisionId",
                )
            }

            status = verification_status(
                verify_historical_midnight_evidence(
                    request_id=request_id,
                    evidence=evidence,
                    connection=connection,
                )
            )

        except Exception:
            status = UNAVAILABLE

        statuses.append(status)

    combined = combine_checks(*statuses)

    # The historical validator establishes REAL_MIDNIGHT
    # for both the original policy decision and stored proof.
    # Never claim this mode from evidence presence alone.
    return (
        combined,
        "REAL_MIDNIGHT" if combined == VERIFIED else None,
    )



async def build_request_evidence(
    *,
    request,
    challenge,
    connection,
    receipt_lookup,
):
    """Build a sanitised evidence summary for an authorised request."""

    if not connection.in_transaction:
        raise RuntimeError(
            "Evidence requires an active transaction"
        )

    request_id = request["requestId"]

    result = {
        "requestId": request_id,
        "digitalSignature": UNAVAILABLE,
        "requestIntegrity": UNAVAILABLE,
        "deviceTrustAtSigning": UNAVAILABLE,
        "deviceTrustAtAcceptance": UNAVAILABLE,
        "currentDeviceTrust": UNAVAILABLE,
        "midnightDirect": NOT_REQUIRED,
        "midnightCorroboration": UNAVAILABLE,
        "proofVerificationMode": None,
        "receiptAvailability": UNAVAILABLE,
        "receiptId": None,
        "cardanoRegistration": UNAVAILABLE,
        "cardanoNetwork": None,
        "cardanoTransactionHash": None,
    }

    try:
        canonical_integrity = verification_status(
            verify_request_integrity(
                request,
                request["requestHash"],
            )
        )
    except DecisionValidationException:
        canonical_integrity = FAILED
    except Exception:
        canonical_integrity = UNAVAILABLE

    challenge_binding = evaluate(
        lambda: (
            challenge["requestId"] == request_id
            and challenge["requestHash"]
            == request["requestHash"]
            and challenge["requesterId"]
            == request["requesterId"]
            and challenge["expectedSenderId"]
            == request["expectedSenderId"]
        )
    )

    result["requestIntegrity"] = combine_checks(
        canonical_integrity,
        challenge_binding,
    )

    stored = get_accepted_sender_decision(
        request_id,
        connection=connection,
    )

    corroborations = get_verified_corroborations(
        request_id,
        connection=connection,
    )

    finalisation = get_finalisation_record(
        request_id,
        connection=connection,
    )

    cancelled = request["status"] == "cancelled"

    if not corroborations:
        result["midnightCorroboration"] = (
            NOT_APPLICABLE
            if cancelled or finalisation is not None
            else PENDING
        )

    else:
        proof_status, proof_mode = evaluate_corroboration_proofs(
            request_id=request_id,
            corroborations=corroborations,
            connection=connection,
        )

        result["midnightCorroboration"] = proof_status
        result["proofVerificationMode"] = proof_mode

    if stored is None:
        state = (
            NOT_APPLICABLE
            if cancelled or finalisation is not None
            else PENDING
        )

        for field in (
            "digitalSignature",
            "deviceTrustAtSigning",
            "deviceTrustAtAcceptance",
            "currentDeviceTrust",
        ):
            result[field] = state

        # These fields describe direct evidence only.
        # Accepted corroborations require their own checks.

    else:
        base = AuthoritativeBaseVerificationDependencies(
            connection=connection
        )

        evidence = StoredDirectEvidence(stored)
        payload = stored["signedPayload"]

        context = SimpleNamespace(
            receipt=SimpleNamespace(
                requestId=request_id
            )
        )

        direct_binding = await evaluate_async(
            base.verify_evidence_request_binding,
            context,
            evidence,
        )

        result["requestIntegrity"] = combine_checks(
            result["requestIntegrity"],
            direct_binding,
        )

        signature_status = await evaluate_async(
            base.verify_signature,
            context,
            evidence,
        )

        result["digitalSignature"] = combine_checks(
            signature_status,
            direct_binding,
        )

        result["currentDeviceTrust"] = await evaluate_async(
            base.verify_current_device_trust,
            context,
            evidence,
        )

        references = get_decision_trust(
            request_id=request_id,
            connection=connection,
        )

        timestamp_order = evaluate(
            lambda: (
                clock.parse_internal_timestamp(
                    payload["signedAt"]
                )
                <= clock.parse_internal_timestamp(
                    stored["receivedAt"]
                )
                <= clock.parse_internal_timestamp(
                    stored["acceptedAt"]
                )
                < clock.parse_internal_timestamp(
                    payload["expiresAt"]
                )
            )
        )

        if isinstance(references, dict):
            signing = references.get("signingReference")
            acceptance = references.get(
                "acceptanceReference"
            )

            if (
                isinstance(signing, dict)
                and isinstance(acceptance, dict)
            ):
                member_id = signing.get("memberId")

                observation_order = evaluate(
                    lambda: (
                        clock.parse_internal_timestamp(
                            signing["observedAt"]
                        )
                        <= clock.parse_internal_timestamp(
                            acceptance["observedAt"]
                        )
                    )
                )

                member_binding = evaluate(
                    lambda: (
                        isinstance(member_id, str)
                        and bool(member_id)
                        and acceptance.get("memberId")
                        == member_id
                    )
                )

                for field, reference, timestamp in (
                    (
                        "deviceTrustAtSigning",
                        signing,
                        payload["signedAt"],
                    ),
                    (
                        "deviceTrustAtAcceptance",
                        acceptance,
                        stored["acceptedAt"],
                    ),
                ):
                    status = historical_reference_status(
                        reference=reference,
                        request=request,
                        payload=payload,
                        member_id=member_id,
                        timestamp=timestamp,
                        connection=connection,
                    )

                    result[field] = combine_checks(
                        status,
                        member_binding,
                        timestamp_order,
                        observation_order,
                        direct_binding,
                    )

    if cancelled:
        result["receiptAvailability"] = NOT_APPLICABLE
        result["cardanoRegistration"] = NOT_APPLICABLE
        return result

    if finalisation is None:
        result["receiptAvailability"] = PENDING
        result["cardanoRegistration"] = PENDING
        return result

    if not callable(receipt_lookup):
        return result

    try:
        envelope = receipt_lookup(request_id)

        if envelope is None:
            result["receiptAvailability"] = "NOT_AVAILABLE"
            return result

        envelope = validate_receipt_envelope(
            envelope,
            expected_request_id=request_id,
        )

        receipt = envelope["receipt"]

        consistency = verify_finalised_receipt(
            receipt=receipt,
            finalisation_provider=get_finalisation_record,
            sender_decision_provider=get_accepted_sender_decision,
            corroboration_provider=get_verified_corroborations,
            connection=connection,
        )

        if consistency is not True:
            result["receiptAvailability"] = (
                FAILED if consistency is False
                else UNAVAILABLE
            )
            return result

        cardano = envelope["cardano"]

        result["receiptAvailability"] = "AVAILABLE"
        result["receiptId"] = receipt["receiptId"]
        result["cardanoRegistration"] = cardano["status"]
        result["cardanoNetwork"] = cardano["network"]
        result["cardanoTransactionHash"] = cardano.get(
            "txHash"
        )

    except CardanoResponseError:
        result["receiptAvailability"] = FAILED
        result["receiptId"] = None
        result["cardanoRegistration"] = UNAVAILABLE
        result["cardanoNetwork"] = None
        result["cardanoTransactionHash"] = None

    except Exception:
        result["receiptAvailability"] = UNAVAILABLE
        result["receiptId"] = None
        result["cardanoRegistration"] = UNAVAILABLE
        result["cardanoNetwork"] = None
        result["cardanoTransactionHash"] = None

    return result
