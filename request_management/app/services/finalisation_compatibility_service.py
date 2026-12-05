"""Person 2 independent authoritative finalisation compatibility (v5.4)."""
import sqlite3
from copy import deepcopy
from typing import Protocol

from request_management.app.models.receipt_verification import ReceiptEnvelope, SignedEvidence
from request_management.app.services.request_api_dependencies import AuthoritativeOutcome
from request_management.app.services.evidence_compatibility_service import (
    EvidenceCompatibilityError, CorroborationCompatibilityAdapter,
    PORTABLE_EVIDENCE_FIELDS,
)
from request_management.app.services.receipt_consistency_service import (
    FINAL_OUTCOME_REASONS, is_identifier, is_sha256_hex, is_policy_version,
    is_utc_timestamp, is_nonblank_string, validate_signed_payload_contract,
    validate_local_outcome_consistency,
)


class FinalisationLookup(Protocol):
    def __call__(self, request_id: str, connection: sqlite3.Connection | None = None) -> dict | None: ...


class AcceptedSenderLookup(Protocol):
    def __call__(self, request_id: str, connection: sqlite3.Connection | None = None) -> dict | None: ...


FINALISATION_FIELDS = frozenset({
    'requestId', 'requestHash', 'outcome', 'reasonCode', 'policyVersion',
    'isFinal', 'finalisedAt',
})


def validate_finalisation_record(record: dict, *, request_id: str) -> dict:
    if not is_identifier(request_id, 'req_'):
        raise EvidenceCompatibilityError('Invalid request ID.')
    if not isinstance(record, dict) or set(record) != FINALISATION_FIELDS:
        raise EvidenceCompatibilityError('Invalid finalisation structure.')
    if (record['requestId'] != request_id
        or not is_sha256_hex(record['requestHash'])
        or not is_policy_version(record['policyVersion'])
        or record['isFinal'] is not True
        or not is_utc_timestamp(record['finalisedAt'])
        or not is_nonblank_string(record['outcome'])
        or not is_nonblank_string(record['reasonCode'])
        or record['reasonCode'] not in FINAL_OUTCOME_REASONS.get(record['outcome'], ())):
        raise EvidenceCompatibilityError('Invalid authoritative finalisation.')
    return deepcopy(record)


def convert_direct_record(record: dict, *, request_id: str) -> SignedEvidence:
    if not is_identifier(request_id, 'req_'):
        raise EvidenceCompatibilityError('Invalid request ID.')
    if not isinstance(record, dict) or set(record) != PORTABLE_EVIDENCE_FIELDS:
        raise EvidenceCompatibilityError('Invalid direct evidence structure.')
    try:
        evidence = SignedEvidence.model_validate(deepcopy(record))
    except ValueError as exc:
        raise EvidenceCompatibilityError('Invalid direct evidence.') from exc
    if not validate_signed_payload_contract(evidence):
        raise EvidenceCompatibilityError('Invalid direct payload.')
    p = evidence.signedPayload
    if (p['decision'] not in ('CONFIRMED', 'REJECTED')
        or p['requestId'] != request_id
        or not is_nonblank_string(evidence.signature)
        or not is_nonblank_string(evidence.policyDecisionId)
        or not p['signedAt'] <= evidence.receivedAt <= evidence.acceptedAt < p['expiresAt']):
        raise EvidenceCompatibilityError('Invalid accepted direct evidence.')
    return evidence


class FinalisationCompatibilityAdapter:
    def __init__(self, *, finalisation_lookup: FinalisationLookup,
                 sender_lookup: AcceptedSenderLookup,
                 corroborations: CorroborationCompatibilityAdapter):
        self._finalisation_lookup = finalisation_lookup
        self._sender_lookup = sender_lookup
        self._corroborations = corroborations

    @staticmethod
    def _require_snapshot(request_id: str, connection: sqlite3.Connection) -> None:
        if not is_identifier(request_id, 'req_') or not connection.in_transaction:
            raise EvidenceCompatibilityError('Valid request and active transaction required.')

    def get_finalisation(self, *, request_id: str, connection: sqlite3.Connection) -> dict | None:
        self._require_snapshot(request_id, connection)
        record = self._finalisation_lookup(request_id, connection=connection)
        return None if record is None else validate_finalisation_record(record, request_id=request_id)

    def get_final_outcome(self, *, request_id: str, connection: sqlite3.Connection) -> AuthoritativeOutcome | None:
        """Missing finalisation is not an independently inferred provisional outcome."""
        r = self.get_finalisation(request_id=request_id, connection=connection)
        if r is None:
            return None
        return AuthoritativeOutcome(request_id=r['requestId'], request_hash=r['requestHash'],
            policy_version=r['policyVersion'], outcome=r['outcome'],
            reason_code=r['reasonCode'], is_final=True)

    def get_complete_evidence(self, *, request_id: str, connection: sqlite3.Connection) -> list[SignedEvidence]:
        self._require_snapshot(request_id, connection)
        direct = self._sender_lookup(request_id, connection=connection)
        entries = [] if direct is None else [convert_direct_record(direct, request_id=request_id)]
        entries.extend(self._corroborations.get_portable_evidence(request_id=request_id, connection=connection))
        ids = [e.policyDecisionId for e in entries]
        if len(ids) != len(set(ids)):
            raise EvidenceCompatibilityError('Duplicate accepted policy decision.')
        return entries

    def check_outcome_consistency(self, envelope: ReceiptEnvelope, *, connection: sqlite3.Connection) -> bool:
        """Compare finalisation and complete evidence; caller maps dependency errors to None."""
        receipt = envelope.receipt
        r = self.get_finalisation(request_id=receipt.requestId, connection=connection)
        if r is None:
            return False
        if any(getattr(receipt, field) != r[field] for field in (
            'requestId', 'requestHash', 'outcome', 'reasonCode', 'policyVersion')):
            return False
        if receipt.createdAt != r['finalisedAt']:
            return False
        entries = self.get_complete_evidence(request_id=receipt.requestId, connection=connection)
        if [e.model_dump() for e in entries] != [e.model_dump() for e in receipt.evidence]:
            return False
        if any(e.acceptedAt > receipt.createdAt for e in entries):
            return False
        return validate_local_outcome_consistency(envelope)
