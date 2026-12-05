"""DeepProof - Independent Evidence Compatibility.

Owner: Person 2
Reference: Integration Specification v5.4

Adapts authoritative evidence retrieval contracts
without importing other members' implementations.
"""

import sqlite3

from copy import deepcopy
from typing import Protocol

from request_management.app.models.receipt_verification import (
    SignedEvidence,
)

from request_management.app.services.request_api_dependencies import (
    AcceptedCorroboration,
)

from request_management.app.services.receipt_consistency_service import (
    validate_signed_payload_contract,
    is_nonblank_string,
    is_identifier,
)


class EvidenceCompatibilityError(RuntimeError):
    """Malformed authoritative evidence response."""

def require_evidence_snapshot(
    *,
    request_id: str,
    connection: sqlite3.Connection,
) -> None:

    if not is_identifier(request_id, "req_"):

        raise EvidenceCompatibilityError(
            "Invalid request identifier."
        )

    if not connection.in_transaction:

        raise EvidenceCompatibilityError(
            "Active evidence transaction required."
        )

# --------------------------------------------------
# 1. Authoritative retrieval contracts
# --------------------------------------------------

class VerifiedCorroborationsLookup(Protocol):

    def __call__(
        self,
        request_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> list[dict]:
        ...


class AcceptedCorroboratorIdsLookup(Protocol):

    def __call__(
        self,
        request_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> frozenset[str]:
        ...


# --------------------------------------------------
# 2. Evidence field contracts
# --------------------------------------------------

PORTABLE_EVIDENCE_FIELDS = frozenset({
    "signedPayload",
    "signature",
    "receivedAt",
    "acceptedAt",
    "policyDecisionId",
})

CORROBORATION_RECORD_FIELDS = (
    PORTABLE_EVIDENCE_FIELDS
    | {"verified", "eligible"}
)


# --------------------------------------------------
# 3. Convert historical corroboration evidence
# --------------------------------------------------

def convert_corroboration_record(
    record: dict,
    *,
    request_id: str,
) -> SignedEvidence:

    if not is_identifier(request_id, "req_"):

        raise EvidenceCompatibilityError(
            "Invalid request identifier."
        )

    if (
        not isinstance(record, dict)
        or set(record) != CORROBORATION_RECORD_FIELDS
    ):

        raise EvidenceCompatibilityError(
            "Invalid corroboration record structure."
        )

    if (
        record["verified"] is not True
        or record["eligible"] is not True
    ):

        raise EvidenceCompatibilityError(
            "Corroboration was not successfully accepted."
        )

    try:

        evidence = SignedEvidence.model_validate(
            {
                field: deepcopy(record[field])
                for field in PORTABLE_EVIDENCE_FIELDS
            }
        )

    except ValueError as exc:

        raise EvidenceCompatibilityError(
            "Invalid portable evidence."
        ) from exc

    if not validate_signed_payload_contract(evidence):

        raise EvidenceCompatibilityError(
            "Invalid signed corroboration payload."
        )

    payload = evidence.signedPayload

    if payload["decision"] != "CORROBORATED":

        raise EvidenceCompatibilityError(
            "Expected corroboration evidence."
        )

    if payload["requestId"] != request_id:

        raise EvidenceCompatibilityError(
            "Corroboration request binding mismatch."
        )

    if not is_nonblank_string(evidence.signature):

        raise EvidenceCompatibilityError(
            "Missing evidence signature."
        )

    if not is_nonblank_string(
        evidence.policyDecisionId
    ):

        raise EvidenceCompatibilityError(
            "Missing historical policy decision."
        )

    if not (
        payload["signedAt"]
        <= evidence.receivedAt
        <= evidence.acceptedAt
        < payload["expiresAt"]
    ):

        raise EvidenceCompatibilityError(
            "Invalid historical acceptance timestamps."
        )

    return evidence


# --------------------------------------------------
# 4. Validate complete corroboration collection
# --------------------------------------------------

def convert_corroboration_records(
    records: list[dict],
    *,
    request_id: str,
) -> list[SignedEvidence]:

    if not is_identifier(request_id, "req_"):

        raise EvidenceCompatibilityError(
            "Invalid request identifier."
        )

    if not isinstance(records, list):

        raise EvidenceCompatibilityError(
            "Expected corroboration evidence list."
        )

    evidence_entries = []

    seen_members = set()

    seen_policy_decisions = set()

    previous_member = None

    for record in records:

        evidence = convert_corroboration_record(
            record,
            request_id=request_id,
        )

        member_id = evidence.signedPayload[
            "corroboratorId"
        ]

        if member_id in seen_members:

            raise EvidenceCompatibilityError(
                "Duplicate accepted corroborator."
            )

        if evidence.policyDecisionId in seen_policy_decisions:

            raise EvidenceCompatibilityError(
                "Duplicate historical policy decision."
            )

        if (
            previous_member is not None
            and member_id < previous_member
        ):

            raise EvidenceCompatibilityError(
                "Corroboration ordering mismatch."
            )

        seen_members.add(member_id)

        seen_policy_decisions.add(
            evidence.policyDecisionId
        )

        previous_member = member_id

        evidence_entries.append(evidence)

    return evidence_entries


# --------------------------------------------------
# 5. Independent compatibility adapter
# --------------------------------------------------

class CorroborationCompatibilityAdapter:

    def __init__(
        self,
        *,
        verified_lookup: VerifiedCorroborationsLookup,
        accepted_ids_lookup: (
            AcceptedCorroboratorIdsLookup | None
        ) = None,
    ):

        self._verified_lookup = verified_lookup

        self._accepted_ids_lookup = accepted_ids_lookup

    def get_portable_evidence(
        self,
        *,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> list[SignedEvidence]:

        require_evidence_snapshot(
            request_id=request_id,
            connection=connection,
        )

        records = self._verified_lookup(
            request_id,
            connection=connection,
        )

        return convert_corroboration_records(
            records,
            request_id=request_id,
        )

    def get_accepted_corroborations(
        self,
        *,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> list[AcceptedCorroboration]:

        evidence_entries = self.get_portable_evidence(
            request_id=request_id,
            connection=connection,
        )

        return [
            AcceptedCorroboration(
                member_id=evidence.signedPayload[
                    "corroboratorId"
                ],
                response=evidence.signedPayload[
                    "response"
                ],
            )
            for evidence in evidence_entries
        ]

    def get_accepted_corroborator_ids(
        self,
        *,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> frozenset[str]:

        require_evidence_snapshot(
            request_id=request_id,
            connection=connection,
        )

        if self._accepted_ids_lookup is None:

            raise EvidenceCompatibilityError(
                "Accepted corroborator ID lookup "
                "is not configured."
            )

        result = self._accepted_ids_lookup(
            request_id,
            connection=connection,
        )

        if (
            not isinstance(result, frozenset)
            or not all(
                is_nonblank_string(member_id)
                for member_id in result
            )
        ):

            raise EvidenceCompatibilityError(
                "Invalid accepted corroborator IDs."
            )

        return result
