"""Independent Person 2 adapter; historical checks use injected contracts."""
import sqlite3
from typing import Protocol

from request_management.app.models.receipt_verification import ReceiptEnvelope, SignedEvidence, VerificationValue
from request_management.app.services.finalisation_compatibility_service import FinalisationCompatibilityAdapter
from request_management.app.services.receipt_verification_service import (
    VerificationDependencies, normalise_verification_value,
)
from request_management.app.services.receipt_consistency_service import (
    validate_local_request_binding, validate_acceptance_timestamps,
)


class HistoricalAcceptanceCheck(Protocol):
    def __call__(self, envelope: ReceiptEnvelope, evidence: SignedEvidence, *,
                 connection: sqlite3.Connection) -> VerificationValue: ...


class AuthoritativeVerificationDependencies:
    """Request-scoped adapter. Caller owns the active read snapshot.

    The historical callback must validate persisted policy, actor, action,
    original version, acceptance timestamps and historical trust at acceptance.
    It must not re-evaluate current eligibility. None means unavailable.
    Other checks are delegated to the existing verification dependency contract.
    """
    def __init__(self, *, connection: sqlite3.Connection,
                 finalisation: FinalisationCompatibilityAdapter,
                 base: VerificationDependencies,
                 historical_check: HistoricalAcceptanceCheck | None = None):
        self._connection = connection
        self._finalisation = finalisation
        self._base = base
        self._historical_check = historical_check

    def _require_snapshot(self):
        if not self._connection.in_transaction:
            raise RuntimeError('Active verification snapshot required.')

    async def verify_receipt_request_binding(self, envelope):
        self._require_snapshot()
        return await self._base.verify_receipt_request_binding(envelope)

    async def verify_signature(self, envelope, evidence):
        self._require_snapshot()
        return await self._base.verify_signature(envelope, evidence)

    async def verify_evidence_request_binding(self, envelope, evidence):
        self._require_snapshot()
        return await self._base.verify_evidence_request_binding(envelope, evidence)

    async def verify_historical_device_trust(self, envelope, evidence):
        self._require_snapshot()
        return await self._base.verify_historical_device_trust(envelope, evidence)

    async def verify_current_device_trust(self, envelope, evidence):
        self._require_snapshot()
        return await self._base.verify_current_device_trust(envelope, evidence)

    async def verify_outcome_consistency(self, envelope):
        self._require_snapshot()
        return self._finalisation.check_outcome_consistency(envelope, connection=self._connection)

    async def verify_historical_acceptance(self, envelope, evidence):
        self._require_snapshot()
        if not validate_local_request_binding(envelope, evidence) or not validate_acceptance_timestamps(envelope, evidence):
            return False
        records = self._finalisation.get_complete_evidence(
            request_id=envelope.receipt.requestId, connection=self._connection)
        if not any(record.model_dump() == evidence.model_dump() for record in records):
            return False
        if self._historical_check is None:
            return None
        return normalise_verification_value(self._historical_check(
            envelope, evidence, connection=self._connection))
