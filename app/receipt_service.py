
"""Construction of portable DeepProof receipts."""

import base64
import binascii
import re

from copy import deepcopy
from datetime import datetime
from uuid import UUID, uuid4, uuid5


class ReceiptConstructionError(ValueError):
    """Invalid receipt construction input."""


MAX_SAFE_INTEGER = 9007199254740991

HASH_PATTERN = re.compile(r"[0-9a-f]{64}")

UUID_PATTERN = (
    r"[0-9a-f]{8}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{12}"
)

TIMESTAMP_PATTERN = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    r"T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
)

OUTCOME_REASONS = {
    "DIRECTLY_AUTHORISED": {
        "SENDER_CONFIRMED",
    },
    "REJECTED": {
        "SENDER_REJECTED",
    },
    "CORROBORATED_NOT_AUTHORISED": {
        "THRESHOLD_MET",
    },
    "UNVERIFIED": {
        "CORROBORATION_CONFLICT",
        "CORROBORATION_CONCERN",
        "THRESHOLD_NOT_MET",
        "NO_CORROBORATION",
    },
}

PORTABLE_EVIDENCE_FIELDS = (
    "signedPayload",
    "signature",
    "receivedAt",
    "acceptedAt",
    "policyDecisionId",
)

DIRECT_PAYLOAD_FIELDS = {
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
}

CORROBORATION_PAYLOAD_FIELDS = (
    DIRECT_PAYLOAD_FIELDS
    | {"corroboratorId", "response"}
)

SHARED_CONTEXT_FIELDS = (
    "requesterId",
    "expectedSenderId",
    "challengeId",
    "challengeCommitment",
    "expiresAt",
)


def require_nonempty_string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ReceiptConstructionError(
            f"Invalid {field}"
        )


def require_identifier(value, prefix):
    if (
        not isinstance(value, str)
        or re.fullmatch(
            prefix + UUID_PATTERN,
            value,
        ) is None
    ):
        raise ReceiptConstructionError(
            f"Invalid {prefix} identifier"
        )


def require_hash(value, field):
    if (
        not isinstance(value, str)
        or HASH_PATTERN.fullmatch(value) is None
    ):
        raise ReceiptConstructionError(
            f"Invalid {field}"
        )


def require_policy_version(value):
    if (
        type(value) is not int
        or not 1 <= value <= MAX_SAFE_INTEGER
    ):
        raise ReceiptConstructionError(
            "Invalid policy version"
        )


def require_timestamp(value, field):
    if (
        not isinstance(value, str)
        or TIMESTAMP_PATTERN.fullmatch(value) is None
    ):
        raise ReceiptConstructionError(
            f"Invalid {field}"
        )

    try:
        datetime.strptime(
            value,
            "%Y-%m-%dT%H:%M:%SZ",
        )
    except ValueError as exc:
        raise ReceiptConstructionError(
            f"Invalid {field}"
        ) from exc


def require_signature_format(signature):
    require_nonempty_string(
        signature,
        "signature",
    )

    try:
        decoded = base64.b64decode(
            signature,
            validate=True,
        )
    except (ValueError, binascii.Error) as exc:
        raise ReceiptConstructionError(
            "Invalid signature encoding"
        ) from exc

    if (
        len(decoded) != 64
        or base64.b64encode(decoded).decode("ascii")
        != signature
    ):
        raise ReceiptConstructionError(
            "Invalid Ed25519 signature format"
        )


def generate_receipt_id():
    return f"rcpt_{uuid4()}"


def to_portable_evidence(record):
    """
    Copy accepted evidence into its portable representation.

    This function does not establish historical acceptance
    or cryptographically verify the signature.
    """

    if not isinstance(record, dict):
        raise ReceiptConstructionError(
            "Evidence must be a dictionary"
        )

    if any(
        field not in record
        for field in PORTABLE_EVIDENCE_FIELDS
    ):
        raise ReceiptConstructionError(
            "Missing portable evidence fields"
        )

    for flag in ("verified", "eligible"):
        if flag in record and record[flag] is not True:
            raise ReceiptConstructionError(
                f"Evidence is not {flag}"
            )

    return {
        field: deepcopy(record[field])
        for field in PORTABLE_EVIDENCE_FIELDS
    }


def validate_portable_evidence(
    evidence,
    *,
    request_id,
    request_hash,
    policy_version,
    finalised_at,
):
    payload = evidence["signedPayload"]

    if not isinstance(payload, dict):
        raise ReceiptConstructionError(
            "Invalid signed payload"
        )

    decision = payload.get("decision")

    if decision == "CORROBORATED":
        expected_fields = (
            CORROBORATION_PAYLOAD_FIELDS
        )
    elif decision in ("CONFIRMED", "REJECTED"):
        expected_fields = DIRECT_PAYLOAD_FIELDS
    else:
        raise ReceiptConstructionError(
            "Invalid evidence decision"
        )

    if set(payload) != expected_fields:
        raise ReceiptConstructionError(
            "Invalid signed payload fields"
        )

    if (
        type(payload["version"]) is not int
        or payload["version"] != 1
    ):
        raise ReceiptConstructionError(
            "Invalid payload version"
        )

    require_identifier(
        payload["requestId"],
        "req_",
    )

    require_identifier(
        payload["challengeId"],
        "ch_",
    )

    require_hash(
        payload["requestHash"],
        "requestHash",
    )

    require_hash(
        payload["challengeCommitment"],
        "challengeCommitment",
    )

    require_policy_version(
        payload["policyVersion"]
    )

    for field in (
        "requesterId",
        "expectedSenderId",
        "deviceId",
    ):
        require_nonempty_string(
            payload[field],
            field,
        )

    if (
        payload["requestId"] != request_id
        or payload["requestHash"] != request_hash
        or payload["policyVersion"] != policy_version
    ):
        raise ReceiptConstructionError(
            "Evidence request binding mismatch"
        )

    if payload["requesterId"] == payload["expectedSenderId"]:
        raise ReceiptConstructionError(
            "Requester and expected sender must differ"
        )

    if decision == "CORROBORATED":
        require_nonempty_string(
            payload["corroboratorId"],
            "corroboratorId",
        )

        if payload["response"] not in (
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        ):
            raise ReceiptConstructionError(
                "Invalid corroboration response"
            )

    require_signature_format(
        evidence["signature"]
    )

    require_nonempty_string(
        evidence["policyDecisionId"],
        "policyDecisionId",
    )

    require_timestamp(
        payload["signedAt"],
        "signedAt",
    )

    require_timestamp(
        payload["expiresAt"],
        "expiresAt",
    )

    require_timestamp(
        evidence["receivedAt"],
        "receivedAt",
    )

    require_timestamp(
        evidence["acceptedAt"],
        "acceptedAt",
    )

    if not (
        payload["signedAt"]
        <= evidence["receivedAt"]
        <= evidence["acceptedAt"]
        < payload["expiresAt"]
    ):
        raise ReceiptConstructionError(
            "Invalid evidence timestamp ordering"
        )

    if evidence["acceptedAt"] > finalised_at:
        raise ReceiptConstructionError(
            "Evidence accepted after finalisation"
        )


def order_evidence(evidence):
    """Direct decision first, then UTF-8 member ID order."""

    direct = []
    corroborations = []
    member_ids = set()
    policy_decision_ids = set()

    for record in evidence:
        policy_decision_id = record["policyDecisionId"]

        if policy_decision_id in policy_decision_ids:
            raise ReceiptConstructionError(
                "Duplicate policy decision ID"
            )

        policy_decision_ids.add(policy_decision_id)

        payload = record["signedPayload"]

        if payload["decision"] != "CORROBORATED":
            direct.append(record)
            continue

        member_id = payload["corroboratorId"]

        if member_id in member_ids:
            raise ReceiptConstructionError(
                "Duplicate corroborator"
            )

        member_ids.add(member_id)
        corroborations.append(record)

    if len(direct) > 1:
        raise ReceiptConstructionError(
            "Multiple accepted direct decisions"
        )

    corroborations.sort(
        key=lambda record: (
            record["signedPayload"]["corroboratorId"]
            .encode("utf-8")
        )
    )

    return direct + corroborations


def validate_evidence_consistency(
    evidence,
    *,
    outcome,
    reason_code,
    finalised_at,
):
    if not evidence:
        if (
            outcome != "UNVERIFIED"
            or reason_code != "NO_CORROBORATION"
        ):
            raise ReceiptConstructionError(
                "Outcome requires accepted evidence"
            )

        return

    reference = evidence[0]["signedPayload"]

    for record in evidence:
        payload = record["signedPayload"]

        if any(
            payload[field] != reference[field]
            for field in SHARED_CONTEXT_FIELDS
        ):
            raise ReceiptConstructionError(
                "Inconsistent evidence context"
            )

    direct = [
        record for record in evidence
        if record["signedPayload"]["decision"]
        != "CORROBORATED"
    ]

    corroborations = [
        record for record in evidence
        if record["signedPayload"]["decision"]
        == "CORROBORATED"
    ]

    if direct:
        direct_record = direct[0]

        expected_outcome = (
            "DIRECTLY_AUTHORISED"
            if direct_record["signedPayload"]["decision"]
            == "CONFIRMED"
            else "REJECTED"
        )

        if outcome != expected_outcome:
            raise ReceiptConstructionError(
                "Outcome contradicts direct decision"
            )

        if any(
            record["acceptedAt"]
            > direct_record["acceptedAt"]
            for record in corroborations
        ):
            raise ReceiptConstructionError(
                "Corroboration accepted after direct decision"
            )

        return

    if finalised_at < reference["expiresAt"]:
        raise ReceiptConstructionError(
            "Corroboration-only outcome finalised before expiry"
        )

    responses = {
        record["signedPayload"]["response"]
        for record in corroborations
    }

    if responses == {
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    }:
        allowed = {
            ("UNVERIFIED", "CORROBORATION_CONFLICT"),
        }

    elif responses == {"RAISES_CONCERN"}:
        allowed = {
            ("UNVERIFIED", "CORROBORATION_CONCERN"),
        }

    else:
        allowed = {
            (
                "CORROBORATED_NOT_AUTHORISED",
                "THRESHOLD_MET",
            ),
            (
                "UNVERIFIED",
                "THRESHOLD_NOT_MET",
            ),
        }

    if (outcome, reason_code) not in allowed:
        raise ReceiptConstructionError(
            "Outcome contradicts corroboration evidence"
        )


def build_receipt(
    *,
    receipt_id,
    request_id,
    request_hash,
    outcome,
    policy_version,
    reason_code,
    finalised_at,
    accepted_evidence,
):
    """
    Construct a portable receipt from authoritative inputs.

    The caller must establish that finalisation has committed
    and that all supplied evidence was historically accepted.

    This function does not persist receipts, determine policy
    thresholds, or perform Cardano registration.
    """

    require_identifier(receipt_id, "rcpt_")
    require_identifier(request_id, "req_")
    require_hash(request_hash, "requestHash")
    require_policy_version(policy_version)
    require_timestamp(finalised_at, "finalisedAt")

    if (
        not isinstance(outcome, str)
        or outcome not in OUTCOME_REASONS
    ):
        raise ReceiptConstructionError(
            "Invalid final outcome"
        )

    if (
        not isinstance(reason_code, str)
        or reason_code not in OUTCOME_REASONS[outcome]
    ):
        raise ReceiptConstructionError(
            "Invalid outcome and reason combination"
        )

    if not isinstance(accepted_evidence, list):
        raise ReceiptConstructionError(
            "Accepted evidence must be a list"
        )

    evidence = [
        to_portable_evidence(record)
        for record in accepted_evidence
    ]

    for record in evidence:
        validate_portable_evidence(
            record,
            request_id=request_id,
            request_hash=request_hash,
            policy_version=policy_version,
            finalised_at=finalised_at,
        )

    evidence = order_evidence(evidence)

    validate_evidence_consistency(
        evidence,
        outcome=outcome,
        reason_code=reason_code,
        finalised_at=finalised_at,
    )

    return {
        "version": 1,
        "receiptId": receipt_id,
        "requestId": request_id,
        "requestHash": request_hash,
        "outcome": outcome,
        "policyVersion": policy_version,
        "reasonCode": reason_code,
        "evidence": evidence,
        "createdAt": finalised_at,
    }


def validate_receipt_structure(receipt):
    """
    Validate a complete portable receipt without modifying it.

    This establishes structural consistency only.
    It does not establish signature authenticity, historical
    acceptance, policy eligibility or on-chain confirmation.
    """

    from shared.canonical import canonical_serialize

    required_fields = {
        "version",
        "receiptId",
        "requestId",
        "requestHash",
        "outcome",
        "policyVersion",
        "reasonCode",
        "evidence",
        "createdAt",
    }

    if not isinstance(receipt, dict):
        raise ReceiptConstructionError(
            "Receipt must be a dictionary"
        )

    if set(receipt) != required_fields:
        raise ReceiptConstructionError(
            "Invalid portable receipt fields"
        )

    if (
        type(receipt["version"]) is not int
        or receipt["version"] != 1
    ):
        raise ReceiptConstructionError(
            "Invalid receipt version"
        )

    if not isinstance(receipt["evidence"], list):
        raise ReceiptConstructionError(
            "Receipt evidence must be a list"
        )

    for record in receipt["evidence"]:
        if (
            not isinstance(record, dict)
            or set(record) != set(PORTABLE_EVIDENCE_FIELDS)
        ):
            raise ReceiptConstructionError(
                "Invalid portable evidence fields"
            )

    reconstructed = build_receipt(
        receipt_id=receipt["receiptId"],
        request_id=receipt["requestId"],
        request_hash=receipt["requestHash"],
        outcome=receipt["outcome"],
        policy_version=receipt["policyVersion"],
        reason_code=receipt["reasonCode"],
        finalised_at=receipt["createdAt"],
        accepted_evidence=receipt["evidence"],
    )

    try:
        matches = (
            canonical_serialize(receipt)
            == canonical_serialize(reconstructed)
        )

    except (
        ValueError,
        TypeError,
        UnicodeError,
        OverflowError,
        RecursionError,
    ) as exc:
        raise ReceiptConstructionError(
            "Receipt cannot be canonicalised"
        ) from exc

    if not matches:
        raise ReceiptConstructionError(
            "Receipt is not in its required portable form"
        )


# Stable receipt identity namespace.
# This value must remain unchanged after integration.
RECEIPT_ID_NAMESPACE = UUID(
    "d4e1a8c2-7b53-4f90-9a16-2c8e5d713b40"
)


class ReceiptOrchestrationError(RuntimeError):
    """Receipt generation or registration could not complete."""


def derive_receipt_id(request_id):
    """Derive a stable receipt identifier for a request."""

    require_identifier(request_id, "req_")

    return (
        f"rcpt_{uuid5(RECEIPT_ID_NAMESPACE, request_id)}"
    )


class ReceiptService:
    """
    Coordinate receipt generation after finalisation commits.

    Dependencies are supplied by the consolidated backend.

    The registration provider owns persistent receipt storage,
    salt generation, commitment calculation and Cardano
    transaction recovery.
    """

    def __init__(
        self,
        *,
        connection_factory,
        finalisation_provider,
        sender_decision_provider,
        corroboration_provider,
        registration_provider,
        receipt_lookup_provider=None,
        request_status_provider=None,
    ):
        self.connection_factory = connection_factory
        self.finalisation_provider = finalisation_provider
        self.sender_decision_provider = sender_decision_provider
        self.corroboration_provider = corroboration_provider
        self.registration_provider = registration_provider
        self.receipt_lookup_provider = receipt_lookup_provider

        if (
            request_status_provider is not None
            and not callable(request_status_provider)
        ):
            raise TypeError(
                "Invalid request status provider"
            )

        self.request_status_provider = request_status_provider

    def create_receipt_for_request(self, request_id):
        """
        Retrieve committed evidence and register its receipt.

        All authoritative reads share one database snapshot.

        Registration occurs only after the local database
        connection has been closed.
        """

        require_identifier(request_id, "req_")

        connection = self.connection_factory()

        try:
            if connection.in_transaction:
                raise ReceiptOrchestrationError(
                    "Receipt generation requires a fresh connection"
                )

            connection.execute("BEGIN")

            # 77.13B: Authoritative receipt lifecycle protection
            if self.request_status_provider is not None:
                request = self.request_status_provider(
                    request_id,
                    connection=connection,
                )

                if (
                    not isinstance(request, dict)
                    or request.get("requestId") != request_id
                ):
                    raise ReceiptOrchestrationError(
                        "Authoritative request context unavailable"
                    )

                status = request.get("status")

                if status == "cancelled":
                    raise ReceiptOrchestrationError(
                        "Cancelled requests cannot generate receipts"
                    )

                if status not in (
                    "confirmed",
                    "rejected",
                    "expired",
                ):
                    raise ReceiptOrchestrationError(
                        "Request is not in a finalisable state"
                    )

            finalisation = self.finalisation_provider(
                request_id,
                connection=connection,
            )

            if finalisation is None:
                raise ReceiptOrchestrationError(
                    "Finalisation record not found"
                )

            if not isinstance(finalisation, dict):
                raise ReceiptOrchestrationError(
                    "Invalid finalisation record"
                )

            if finalisation.get("isFinal") is not True:
                raise ReceiptOrchestrationError(
                    "Request has not been finalised"
                )

            required_fields = {
                "requestId",
                "requestHash",
                "outcome",
                "reasonCode",
                "policyVersion",
                "finalisedAt",
            }

            if not required_fields.issubset(finalisation):
                raise ReceiptOrchestrationError(
                    "Incomplete finalisation record"
                )

            if finalisation["requestId"] != request_id:
                raise ReceiptOrchestrationError(
                    "Finalisation request mismatch"
                )

            if self.request_status_provider is not None:
                expected_status = {
                    "DIRECTLY_AUTHORISED": "confirmed",
                    "REJECTED": "rejected",
                    "CORROBORATED_NOT_AUTHORISED": "expired",
                    "UNVERIFIED": "expired",
                }.get(finalisation["outcome"])

                if (
                    expected_status is None
                    or status != expected_status
                    or request.get("requestHash")
                    != finalisation["requestHash"]
                    or request.get("policyVersion")
                    != finalisation["policyVersion"]
                ):
                    raise ReceiptOrchestrationError(
                        "Request and finalisation binding mismatch"
                    )

            direct_decision = (
                self.sender_decision_provider(
                    request_id,
                    connection=connection,
                )
            )

            corroborations = (
                self.corroboration_provider(
                    request_id,
                    connection=connection,
                )
            )

            if (
                direct_decision is not None
                and not isinstance(direct_decision, dict)
            ):
                raise ReceiptOrchestrationError(
                    "Invalid accepted sender decision"
                )

            if not isinstance(corroborations, list):
                raise ReceiptOrchestrationError(
                    "Invalid accepted corroboration collection"
                )

            accepted_evidence = []

            if direct_decision is not None:
                payload = direct_decision.get("signedPayload")

                if (
                    not isinstance(payload, dict)
                    or payload.get("decision")
                    not in ("CONFIRMED", "REJECTED")
                ):
                    raise ReceiptOrchestrationError(
                        "Invalid direct sender evidence"
                    )

                accepted_evidence.append(direct_decision)

            for record in corroborations:
                if not isinstance(record, dict):
                    raise ReceiptOrchestrationError(
                        "Invalid corroboration record"
                    )

                payload = record.get("signedPayload")

                if (
                    not isinstance(payload, dict)
                    or payload.get("decision") != "CORROBORATED"
                    or record.get("verified") is not True
                    or record.get("eligible") is not True
                ):
                    raise ReceiptOrchestrationError(
                        "Corroboration is not accepted evidence"
                    )

                accepted_evidence.append(record)

            receipt = build_receipt(
                receipt_id=derive_receipt_id(request_id),
                request_id=request_id,
                request_hash=finalisation["requestHash"],
                outcome=finalisation["outcome"],
                policy_version=finalisation["policyVersion"],
                reason_code=finalisation["reasonCode"],
                finalised_at=finalisation["finalisedAt"],
                accepted_evidence=accepted_evidence,
            )

            connection.commit()

        except BaseException:
            if connection.in_transaction:
                connection.rollback()

            raise

        finally:
            connection.close()

        # No Cardano network operation occurs while the
        # authoritative database transaction remains open.

        existing = None

        if self.receipt_lookup_provider is not None:
            existing = self.receipt_lookup_provider(
                request_id
            )

        if existing is not None:
            if not isinstance(existing, dict):
                raise ReceiptOrchestrationError(
                    "Invalid existing receipt envelope"
                )

            stored_receipt = existing.get("receipt")

            if not isinstance(stored_receipt, dict):
                raise ReceiptOrchestrationError(
                    "Invalid existing receipt"
                )

            # Preserve the original ID, including receipts
            # created before deterministic ID generation.
            require_identifier(
                stored_receipt.get("receiptId"),
                "rcpt_",
            )

            expected = {
                **receipt,
                "receiptId": stored_receipt["receiptId"],
            }

            from shared.canonical import canonical_serialize

            if (
                canonical_serialize(stored_receipt)
                != canonical_serialize(expected)
            ):
                raise ReceiptOrchestrationError(
                    "Existing receipt conflicts with finalisation"
                )

            receipt = stored_receipt

            cardano = existing.get("cardano")

            if not isinstance(cardano, dict):
                raise ReceiptOrchestrationError(
                    "Invalid existing registration details"
                )

            if cardano.get("status") == "CONFIRMED":
                return existing

        registration = self.registration_provider(receipt)

        if existing is not None:
            if (
                not isinstance(registration, dict)
                or registration.get("salt")
                != existing.get("salt")
                or not isinstance(
                    registration.get("cardano"), dict
                )
                or registration["cardano"].get("commitment")
                != existing["cardano"].get("commitment")
            ):
                raise ReceiptOrchestrationError(
                    "Original receipt commitment was not preserved"
                )

        if existing is not None:
            original_tx_hash = existing["cardano"].get(
                "txHash"
            )

            returned_tx_hash = registration["cardano"].get(
                "txHash"
            )

            if (
                original_tx_hash is not None
                and returned_tx_hash != original_tx_hash
            ):
                raise ReceiptOrchestrationError(
                    "Original Cardano transaction hash was not preserved"
                )

        if not isinstance(registration, dict):
            raise ReceiptOrchestrationError(
                "Invalid receipt registration response"
            )

        if registration.get("receipt") != receipt:
            raise ReceiptOrchestrationError(
                "Registered receipt does not match original receipt"
            )

        return registration
