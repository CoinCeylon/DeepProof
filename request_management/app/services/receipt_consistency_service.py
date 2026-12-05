"""
DeepProof - Receipt Consistency Service

Owner: Person 2
Reference: Integration Specification v5.4

Performs local receipt consistency checks without
modifying the original receipt or replacing authoritative
historical verification dependencies.
"""

import re

from datetime import datetime

from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
    SignedEvidence,
)


# --------------------------------------------------
# 1. Signed payload contracts
# --------------------------------------------------

DIRECT_PAYLOAD_FIELDS = frozenset({
    "version",
    "requestId",
    "requestHash",
    "requesterId",
    "expectedSenderId",
    "deviceId",
    "decision",
    "challengeId",
    "challengeCommitment",
    "policyVersion",
    "expiresAt",
    "signedAt",
})

CORROBORATION_PAYLOAD_FIELDS = (
    DIRECT_PAYLOAD_FIELDS
    | {"corroboratorId", "response"}
)

DIRECT_DECISIONS = (
    "CONFIRMED",
    "REJECTED",
)

CORROBORATION_RESPONSES = (
    "SUPPORTS_REQUEST",
    "RAISES_CONCERN",
)

MAX_SAFE_INTEGER = 9007199254740991


# --------------------------------------------------
# 2. Final outcome and reason-code compatibility
# --------------------------------------------------

FINAL_OUTCOME_REASONS = {
    "DIRECTLY_AUTHORISED": frozenset({
        "SENDER_CONFIRMED",
    }),
    "REJECTED": frozenset({
        "SENDER_REJECTED",
    }),
    "CORROBORATED_NOT_AUTHORISED": frozenset({
        "THRESHOLD_MET",
    }),
    "UNVERIFIED": frozenset({
        "CORROBORATION_CONFLICT",
        "CORROBORATION_CONCERN",
        "THRESHOLD_NOT_MET",
        "NO_CORROBORATION",
    }),
}


# --------------------------------------------------
# 3. Primitive validation helpers
# --------------------------------------------------

def is_nonblank_string(value: object) -> bool:

    return (
        isinstance(value, str)
        and bool(value.strip())
    )


def is_sha256_hex(value: object) -> bool:

    return (
        isinstance(value, str)
        and re.fullmatch(
            r"[0-9a-f]{64}",
            value,
        ) is not None
    )


def is_identifier(
    value: object,
    prefix: str,
) -> bool:

    if not isinstance(value, str):
        return False

    pattern = (
        re.escape(prefix)
        + r"[0-9a-f]{8}-"
        + r"[0-9a-f]{4}-"
        + r"[0-9a-f]{4}-"
        + r"[0-9a-f]{4}-"
        + r"[0-9a-f]{12}"
    )

    return re.fullmatch(
        pattern,
        value,
    ) is not None


def is_policy_version(value: object) -> bool:

    return (
        type(value) is int
        and 1 <= value <= MAX_SAFE_INTEGER
    )


def is_utc_timestamp(value: object) -> bool:

    if not isinstance(value, str):
        return False

    if re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T"
        r"[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
        value,
    ) is None:
        return False

    try:
        datetime.strptime(
            value,
            "%Y-%m-%dT%H:%M:%SZ",
        )

    except ValueError:
        return False

    return True


# --------------------------------------------------
# 4. Signed payload structure
# --------------------------------------------------

def validate_signed_payload_contract(
    evidence: SignedEvidence,
) -> bool:

    payload = evidence.signedPayload

    decision = payload.get("decision")

    if decision in DIRECT_DECISIONS:

        expected_fields = DIRECT_PAYLOAD_FIELDS

    elif decision == "CORROBORATED":

        expected_fields = CORROBORATION_PAYLOAD_FIELDS

    else:
        return False

    if set(payload) != expected_fields:
        return False

    if (
        type(payload["version"]) is not int
        or payload["version"] != 1
    ):
        return False

    if not is_identifier(
        payload["requestId"],
        "req_",
    ):
        return False

    if not is_identifier(
        payload["challengeId"],
        "ch_",
    ):
        return False

    if not is_sha256_hex(
        payload["requestHash"]
    ):
        return False

    if not is_sha256_hex(
        payload["challengeCommitment"]
    ):
        return False

    if not is_policy_version(
        payload["policyVersion"]
    ):
        return False

    for field in (
        "requesterId",
        "expectedSenderId",
        "deviceId",
    ):

        if not is_nonblank_string(
            payload[field]
        ):
            return False

    if (
        payload["requesterId"]
        == payload["expectedSenderId"]
    ):
        return False

    if not is_utc_timestamp(
        payload["signedAt"]
    ):
        return False

    if not is_utc_timestamp(
        payload["expiresAt"]
    ):
        return False

    if decision == "CORROBORATED":

        if not is_nonblank_string(
            payload["corroboratorId"]
        ):
            return False

        if (
            payload["response"]
            not in CORROBORATION_RESPONSES
        ):
            return False

    return True


# --------------------------------------------------
# 5. Local request binding
# --------------------------------------------------

def validate_local_request_binding(
    envelope: ReceiptEnvelope,
    evidence: SignedEvidence,
) -> bool:

    if not validate_signed_payload_contract(
        evidence
    ):
        return False

    receipt = envelope.receipt

    payload = evidence.signedPayload

    return (
        payload["requestId"]
        == receipt.requestId

        and payload["requestHash"]
        == receipt.requestHash

        and payload["policyVersion"]
        == receipt.policyVersion
    )


# --------------------------------------------------
# 6. Historical acceptance timestamp consistency
# --------------------------------------------------

def validate_acceptance_timestamps(
    envelope: ReceiptEnvelope,
    evidence: SignedEvidence,
) -> bool:

    payload = evidence.signedPayload

    signed_at = payload.get("signedAt")

    expires_at = payload.get("expiresAt")

    received_at = evidence.receivedAt

    accepted_at = evidence.acceptedAt

    finalised_at = envelope.receipt.createdAt

    timestamps = (
        signed_at,
        expires_at,
        received_at,
        accepted_at,
        finalised_at,
    )

    if not all(
        is_utc_timestamp(value)
        for value in timestamps
    ):
        return False

    # Fixed-width UTC timestamps can be compared
    # lexicographically after calendar validation.

    if not (
        signed_at <= received_at <= accepted_at
    ):
        return False

    if received_at >= expires_at:
        return False

    if accepted_at >= expires_at:
        return False

    if accepted_at > finalised_at:
        return False

    if not is_nonblank_string(
        evidence.policyDecisionId
    ):
        return False

    return True


# --------------------------------------------------
# 7. Evidence ordering and duplicate detection
# --------------------------------------------------

def validate_evidence_ordering(
    envelope: ReceiptEnvelope,
) -> bool:

    direct_count = 0

    seen_corroborators = set()

    seen_policy_decisions = set()

    previous_corroborator = None

    for index, evidence in enumerate(
        envelope.receipt.evidence
    ):

        if not validate_signed_payload_contract(
            evidence
        ):
            return False

        payload = evidence.signedPayload

        decision = payload["decision"]

        policy_decision_id = (
            evidence.policyDecisionId
        )

        if not is_nonblank_string(
            policy_decision_id
        ):
            return False

        if policy_decision_id in seen_policy_decisions:
            return False

        seen_policy_decisions.add(
            policy_decision_id
        )

        if decision in DIRECT_DECISIONS:

            direct_count += 1

            if direct_count > 1:
                return False

            if index != 0:
                return False

        elif decision == "CORROBORATED":

            corroborator_id = (
                payload["corroboratorId"]
            )

            if corroborator_id in seen_corroborators:
                return False

            if (
                previous_corroborator is not None
                and corroborator_id
                < previous_corroborator
            ):
                return False

            seen_corroborators.add(
                corroborator_id
            )

            previous_corroborator = (
                corroborator_id
            )

        else:
            return False

    return True


# --------------------------------------------------
# 8. Cross-evidence context consistency
# --------------------------------------------------

def validate_shared_evidence_context(
    envelope: ReceiptEnvelope,
) -> bool:

    evidence_entries = envelope.receipt.evidence

    if not evidence_entries:
        return True

    context_fields = (
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "challengeId",
        "challengeCommitment",
        "policyVersion",
        "expiresAt",
    )

    first_payload = (
        evidence_entries[0].signedPayload
    )

    for evidence in evidence_entries:

        if not validate_local_request_binding(
            envelope,
            evidence,
        ):
            return False

        payload = evidence.signedPayload

        for field in context_fields:

            if (
                payload.get(field)
                != first_payload.get(field)
            ):
                return False

    return True


# --------------------------------------------------
# 9. Outcome and reason-code compatibility
# --------------------------------------------------

def validate_outcome_reason(
    envelope: ReceiptEnvelope,
) -> bool:

    receipt = envelope.receipt

    allowed_reasons = FINAL_OUTCOME_REASONS.get(
        receipt.outcome,
        frozenset(),
    )

    if receipt.reasonCode not in allowed_reasons:
        return False

    if not receipt.evidence:

        return (
            receipt.outcome == "UNVERIFIED"
            and receipt.reasonCode
            == "NO_CORROBORATION"
        )

    direct_decisions = [
        evidence.signedPayload.get("decision")

        for evidence in receipt.evidence

        if evidence.signedPayload.get("decision")
        in DIRECT_DECISIONS
    ]

    if receipt.outcome == "DIRECTLY_AUTHORISED":

        return direct_decisions == ["CONFIRMED"]

    if receipt.outcome == "REJECTED":

        return direct_decisions == ["REJECTED"]

    if direct_decisions:
        return False

    if receipt.reasonCode == "NO_CORROBORATION":
        return False

    # Corroboration threshold evaluation belongs
    # to the authoritative outcome engine.

    return True


# --------------------------------------------------
# 10. Combined local receipt consistency
# --------------------------------------------------

def validate_local_outcome_consistency(
    envelope: ReceiptEnvelope,
) -> bool:

    return (
        validate_evidence_ordering(envelope)

        and validate_shared_evidence_context(
            envelope
        )

        and validate_outcome_reason(envelope)
    )
