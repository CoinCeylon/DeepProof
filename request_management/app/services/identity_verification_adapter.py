
"""DeepProof - Authoritative Identity Verification Adapter.

Owner: Person 2
Reference: Integration Specification v5.4
"""

import sqlite3
from typing import Callable

from request_management.app.models.receipt_verification import (
    SignedEvidence,
)

from request_management.app.services.receipt_consistency_service import (
    validate_signed_payload_contract,
)

from request_management.app.services.receipt_verification_service import (
    normalise_verification_value,
)


# --------------------------------------------------
# 1. Authoritative signing actor resolution
# --------------------------------------------------

class SigningActorResolver:
    """Resolve signing actors using authoritative identity records.

    The caller owns the active SQLite transaction.
    """

    def __init__(
        self,
        *,
        connection: sqlite3.Connection,
        member_lookup: Callable,
    ):
        self._connection = connection
        self._member_lookup = member_lookup

    def resolve(
        self,
        *,
        evidence: SignedEvidence,
        circle_id: str,
        expected_sender_id: str,
    ) -> str | None:

        if not self._connection.in_transaction:
            raise RuntimeError(
                "Active verification snapshot required."
            )

        payload = evidence.signedPayload

        if payload.get("expectedSenderId") != expected_sender_id:
            return None

        decision = payload.get("decision")

        if decision in ("CONFIRMED", "REJECTED"):
            return expected_sender_id

        if decision != "CORROBORATED":
            return None

        member_id = payload.get("corroboratorId")

        if not isinstance(member_id, str) or not member_id.strip():
            return None

        member = self._member_lookup(
            member_id,
            connection=self._connection,
        )

        if not isinstance(member, dict):
            return None

        if member.get("memberId") != member_id:
            return None

        if member.get("circleId") != circle_id:
            return None

        user_id = member.get("userId")

        if not isinstance(user_id, str) or not user_id.strip():
            return None

        if user_id == expected_sender_id:
            return None

        if user_id == payload.get("requesterId"):
            return None

        return user_id


# --------------------------------------------------
# 2. Authoritative device ownership and signature
#    verification
# --------------------------------------------------

class IdentitySignatureVerifier:
    """Verify authoritative signing identity and signatures.

    All database lookups use the caller-owned
    verification snapshot.
    """

    def __init__(
        self,
        *,
        connection: sqlite3.Connection,
        actor_resolver: SigningActorResolver,
        device_ownership_check: Callable,
        public_key_lookup: Callable,
        signature_verifier: Callable,
    ):
        self._connection = connection
        self._actor_resolver = actor_resolver
        self._device_ownership_check = device_ownership_check
        self._public_key_lookup = public_key_lookup
        self._signature_verifier = signature_verifier

    def verify(
        self,
        *,
        evidence: SignedEvidence,
        circle_id: str,
        expected_sender_id: str,
    ) -> bool | None:

        if not self._connection.in_transaction:
            raise RuntimeError(
                "Active verification snapshot required."
            )

        if not validate_signed_payload_contract(evidence):
            return False

        payload = evidence.signedPayload

        actor_id = self._actor_resolver.resolve(
            evidence=evidence,
            circle_id=circle_id,
            expected_sender_id=expected_sender_id,
        )

        if actor_id is None:
            return False

        device_id = payload.get("deviceId")

        if (
            not isinstance(device_id, str)
            or not device_id.strip()
        ):
            return False

        ownership_valid = normalise_verification_value(
            self._device_ownership_check(
                device_id,
                actor_id,
                connection=self._connection,
            )
        )

        if ownership_valid is not True:
            return ownership_valid

        public_key = self._public_key_lookup(
            device_id,
            connection=self._connection,
        )

        if public_key is None:
            return None

        return normalise_verification_value(
            self._signature_verifier(
                payload,
                evidence.signature,
                public_key,
            )
        )

# --------------------------------------------------
# 3. Historical and current device trust verification
# --------------------------------------------------

class IdentityDeviceTrustVerifier:
    """Verify historical and current device trust independently.

    All lookups use the caller-owned SQLite snapshot.
    """

    def __init__(
        self,
        *,
        connection: sqlite3.Connection,
        historical_trust_check: Callable,
        current_trust_check: Callable,
    ):
        self._connection = connection
        self._historical_trust_check = historical_trust_check
        self._current_trust_check = current_trust_check

    def _require_snapshot(self) -> None:

        if not self._connection.in_transaction:
            raise RuntimeError(
                "Active verification snapshot required."
            )

    def verify_historical(
        self,
        *,
        evidence: SignedEvidence,
    ) -> bool | None:

        self._require_snapshot()

        if not validate_signed_payload_contract(evidence):
            return False

        payload = evidence.signedPayload

        device_id = payload.get("deviceId")
        signed_at = payload.get("signedAt")

        if (
            not isinstance(device_id, str)
            or not device_id.strip()
        ):
            return False

        if (
            not isinstance(signed_at, str)
            or not signed_at.strip()
        ):
            return False

        return normalise_verification_value(
            self._historical_trust_check(
                device_id,
                signed_at,
                connection=self._connection,
            )
        )

    def verify_current(
        self,
        *,
        evidence: SignedEvidence,
    ) -> bool | None:

        self._require_snapshot()

        if not validate_signed_payload_contract(evidence):
            return False

        payload = evidence.signedPayload

        device_id = payload.get("deviceId")

        if (
            not isinstance(device_id, str)
            or not device_id.strip()
        ):
            return False

        return normalise_verification_value(
            self._current_trust_check(
                device_id,
                connection=self._connection,
            )
        )