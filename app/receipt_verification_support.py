
"""Authoritative receipt verification support for Person 4."""

import sqlite3
from app.cardano_client import (
    CardanoClient,
    CardanoClientError,
    validate_receipt_envelope,
)
from app.corroboration_store import (
    get_verified_corroborations,
)

from app.receipt_service import (
    PORTABLE_EVIDENCE_FIELDS,
    ReceiptConstructionError,
    build_receipt,
    require_identifier,
    to_portable_evidence,
    validate_portable_evidence,
    validate_receipt_structure,
)

from shared.canonical import canonical_serialize

def validate_corroboration_evidence(
    evidence,
    *,
    request_id,
):
    """
    Validate the complete portable corroboration record.

    This establishes structural validity only, not
    cryptographic authenticity or historical policy validity.
    """

    if not isinstance(evidence, dict):
        raise ReceiptConstructionError(
            "Invalid corroboration evidence"
        )

    if set(evidence) != set(PORTABLE_EVIDENCE_FIELDS):
        raise ReceiptConstructionError(
            "Invalid portable evidence fields"
        )

    payload = evidence["signedPayload"]

    if not isinstance(payload, dict):
        raise ReceiptConstructionError(
            "Invalid corroboration payload"
        )

    if payload.get("decision") != "CORROBORATED":
        raise ReceiptConstructionError(
            "Invalid corroboration decision"
        )

    validate_portable_evidence(
        evidence,
        request_id=request_id,
        request_hash=payload.get("requestHash"),
        policy_version=payload.get("policyVersion"),
        finalised_at=evidence["acceptedAt"],
    )

    canonical_serialize(evidence)

def verify_corroboration_record(
    *,
    request_id,
    evidence,
    connection=None,
    corroboration_provider=None,
):
    """
    Compare portable corroboration evidence against
    authoritative accepted corroboration storage.

    True:
        An exact accepted evidence record exists.

    False:
        Supplied evidence contradicts authoritative storage
        or is structurally invalid.

    None:
        Authoritative evidence cannot be established.

    A matching record does not independently establish
    historical policy validity or signature authenticity.
    """

    if corroboration_provider is None:
        corroboration_provider = get_verified_corroborations

    try:
        require_identifier(request_id, "req_")

        if not isinstance(evidence, dict):
            return False

        if set(evidence) != set(PORTABLE_EVIDENCE_FIELDS):
            return False

        supplied = to_portable_evidence(evidence)
        payload = supplied["signedPayload"]

        if not isinstance(payload, dict):
            return False

        if payload.get("decision") != "CORROBORATED":
            return False

        if payload.get("requestId") != request_id:
            return False

        member_id = payload.get("corroboratorId")

        if (
            not isinstance(member_id, str)
            or not member_id.strip()
        ):
            return False

        validate_corroboration_evidence(
            supplied,
            request_id=request_id,
        )

        supplied_bytes = canonical_serialize(supplied)

    except (
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
    ):
        return False

    try:
        records = corroboration_provider(
            request_id,
            connection=connection,
        )

        if not isinstance(records, list):
            return None

        matching_records = []
        member_ids = set()

        for record in records:

            if not isinstance(record, dict):
                return None

            if (
                record.get("verified") is not True
                or record.get("eligible") is not True
            ):
                return None

            stored = to_portable_evidence(record)

            validate_corroboration_evidence(
                stored,
                request_id=request_id,
            )

            stored_payload = stored["signedPayload"]

            if not isinstance(stored_payload, dict):
                return None

            if (
                stored_payload.get("requestId") != request_id
                or stored_payload.get("decision")
                != "CORROBORATED"
            ):
                return None

            stored_member_id = stored_payload.get(
                "corroboratorId"
            )

            if (
                not isinstance(stored_member_id, str)
                or not stored_member_id.strip()
                or stored_member_id in member_ids
            ):
                return None

            member_ids.add(stored_member_id)

            if stored_member_id == member_id:
                matching_records.append(stored)

        if not matching_records:
            return False

        return (
            canonical_serialize(matching_records[0])
            == supplied_bytes
        )

    except (
        sqlite3.Error,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        OSError,
        OverflowError,
        RecursionError,
    ):
        return None


def _verify_finalised_receipt(
    *,
    receipt,
    connection_factory=None,
    finalisation_provider,
    sender_decision_provider,
    corroboration_provider=None,
    connection=None,
):
    """
    Compare a portable receipt against authoritative
    finalisation and the complete accepted evidence set.

    All authoritative reads share one database snapshot.

    This function performs no Cardano operations and
    does not independently verify policy decisions.
    """

    if corroboration_provider is None:
        corroboration_provider = get_verified_corroborations

    try:
        validate_receipt_structure(receipt)
        supplied_bytes = canonical_serialize(receipt)

    except (
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
    ):
        return False

    request_id = receipt["requestId"]

    owns_connection = connection is None
    owns_transaction = False

    try:
        if owns_connection:

            if not callable(connection_factory):
                return None

            connection = connection_factory()

            if connection.in_transaction:
                return None

            connection.execute("BEGIN")
            owns_transaction = True

        else:

            if not connection.in_transaction:
                return None

        finalisation = finalisation_provider(
            request_id,
            connection=connection,
        )

        if not isinstance(finalisation, dict):
            return None

        if finalisation.get("isFinal") is False:
            return False

        if finalisation.get("isFinal") is not True:
            return None

        required_fields = {
            "requestId",
            "requestHash",
            "outcome",
            "reasonCode",
            "policyVersion",
            "finalisedAt",
        }

        if not required_fields.issubset(finalisation):
            return None

        if finalisation["requestId"] != request_id:
            return None

        direct = sender_decision_provider(
            request_id,
            connection=connection,
        )

        corroborations = corroboration_provider(
            request_id,
            connection=connection,
        )

        if not isinstance(corroborations, list):
            return None

        accepted_evidence = []

        if direct is not None:

            if not isinstance(direct, dict):
                return None

            payload = direct.get("signedPayload")

            if (
                not isinstance(payload, dict)
                or payload.get("decision")
                not in ("CONFIRMED", "REJECTED")
            ):
                return None

            accepted_evidence.append(direct)

        for record in corroborations:

            if not isinstance(record, dict):
                return None

            payload = record.get("signedPayload")

            if (
                not isinstance(payload, dict)
                or payload.get("decision")
                != "CORROBORATED"
                or record.get("verified") is not True
                or record.get("eligible") is not True
            ):
                return None

            accepted_evidence.append(record)

        expected_receipt = build_receipt(
            receipt_id=receipt["receiptId"],
            request_id=request_id,
            request_hash=finalisation["requestHash"],
            outcome=finalisation["outcome"],
            policy_version=finalisation["policyVersion"],
            reason_code=finalisation["reasonCode"],
            finalised_at=finalisation["finalisedAt"],
            accepted_evidence=accepted_evidence,
        )

        return (
            canonical_serialize(expected_receipt)
            == supplied_bytes
        )

    except (
        sqlite3.Error,
        ReceiptConstructionError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        OSError,
        OverflowError,
        RecursionError,
    ):
        return None

    finally:
        if owns_connection and connection is not None:
            try:
                if (
                    owns_transaction
                    and connection.in_transaction
                ):
                    connection.rollback()
            finally:
                connection.close()
def verify_finalised_receipt(
    *,
    receipt,
    connection_factory=None,
    finalisation_provider,
    sender_decision_provider,
    corroboration_provider=None,
    connection=None,
):
    """
    Verify authoritative receipt consistency.

    When an active caller-owned connection is supplied,
    all authoritative reads use that connection.

    Caller-owned transactions are never independently
    begun, committed, rolled back or closed.

    When no connection is supplied, connection_factory
    provides a standalone verification connection.

    Database operation and cleanup failures produce
    an indeterminate verification result.
    """

    try:
        return _verify_finalised_receipt(
            receipt=receipt,
            connection_factory=connection_factory,
            finalisation_provider=finalisation_provider,
            sender_decision_provider=sender_decision_provider,
            corroboration_provider=corroboration_provider,
            connection=connection,
        )

    except (
        sqlite3.Error,
        RuntimeError,
        OSError,
    ):
        return None

def verify_persisted_receipt_identity(
    *,
    request_id,
    receipt_id,
    receipt_lookup_provider=None,
):
    """
    Verify receipt identity against authoritative
    persisted receipt storage.

    True:
        The persisted receipt identifier matches.

    False:
        The supplied identifiers are malformed or
        the persisted receipt identifier differs.

    None:
        Authoritative receipt identity cannot be
        established.

    This check does not independently establish
    signature validity, outcome consistency,
    historical acceptance or Cardano confirmation.
    """

    try:
        require_identifier(request_id, "req_")
        require_identifier(receipt_id, "rcpt_")

    except (
        ValueError,
        TypeError,
        KeyError,
    ):
        return False

    try:
        if receipt_lookup_provider is None:
            receipt_lookup_provider = (
                CardanoClient().get_receipt_by_request_id
            )

        if not callable(receipt_lookup_provider):
            return None

        persisted = receipt_lookup_provider(request_id)

        if persisted is None:
            return None

        persisted = validate_receipt_envelope(
            persisted,
            expected_request_id=request_id,
        )

        return (
            persisted["receipt"]["receiptId"]
            == receipt_id
        )

    except (
        CardanoClientError,
        sqlite3.Error,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        OSError,
        OverflowError,
        RecursionError,
    ):
        return None