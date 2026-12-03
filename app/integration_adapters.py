"""Person 3 protocol adapters; application wiring remains integration work."""
from app import device_registry, membership_service, device_signing

class IdentityServiceAdapter:
    get_device_public_key = staticmethod(device_registry.get_device_public_key)
    is_device_trusted_at = staticmethod(device_registry.is_device_trusted_at)
    is_device_trusted_now = staticmethod(device_registry.is_device_trusted_now)
    sign_as_device = staticmethod(device_signing.sign_as_device)

class MembershipServiceAdapter:
    get_membership = staticmethod(membership_service.get_membership)
    get_device = staticmethod(membership_service.get_device)


def create_receipt_service(
    *,
    finalisation_provider,
    sender_decision_provider,
    connection_factory=None,
    corroboration_provider=None,
    cardano_client=None,
    request_status_provider=None,
):
    """
    Compose the Person 4 receipt service.

    Finalisation and sender decision providers must come from
    the authoritative Person 3 implementation.

    All authoritative reads must use the supplied connection.
    """

    from app.database import get_connection
    from app.corroboration_store import (
        get_verified_corroborations,
    )
    from app.cardano_client import CardanoClient
    from app.receipt_service import ReceiptService

    if connection_factory is None:
        connection_factory = get_connection

    if corroboration_provider is None:
        corroboration_provider = get_verified_corroborations

    if cardano_client is None:
        cardano_client = CardanoClient()

    providers = {
        "connection_factory": connection_factory,
        "finalisation_provider": finalisation_provider,
        "sender_decision_provider": sender_decision_provider,
        "corroboration_provider": corroboration_provider,
        "registration_provider": getattr(
            cardano_client,
            "register_receipt",
            None,
        ),
        "receipt_lookup_provider": getattr(
            cardano_client,
            "get_receipt_by_request_id",
            None,
        ),
    }

    for name, provider in providers.items():
        if not callable(provider):
            raise TypeError(
                f"Invalid receipt service dependency: {name}"
            )

    if request_status_provider is not None:
        if not callable(request_status_provider):
            raise TypeError("Invalid request status provider")

        providers["request_status_provider"] = (
            request_status_provider
        )

    return ReceiptService(**providers)


# --------------------------------------------------
# Authoritative receipt verification integration
# --------------------------------------------------

import asyncio

from backend.app.services.authoritative_verification_dependencies import (
    AuthoritativeVerificationDependencies,
)

from backend.app.services.receipt_verification_service import (
    aggregate_verification_results,
)

from app.receipt_verification_support import (
    verify_finalised_receipt,
    verify_persisted_receipt_identity,
    verify_corroboration_record,
)


class IntegratedReceiptVerificationDependencies(
    AuthoritativeVerificationDependencies
):
    """
    Extend the independent P2 verification adapter with
    authoritative P4 receipt verification.

    The caller retains ownership of the active SQLite
    verification transaction.
    """

    def __init__(
        self,
        *,
        connection,
        finalisation,
        base,
        finalisation_provider,
        sender_decision_provider,
        corroboration_provider,
        receipt_lookup_provider=None,
        historical_check=None,
    ):
        super().__init__(
            connection=connection,
            finalisation=finalisation,
            base=base,
            historical_check=historical_check,
        )

        self._finalisation_provider = finalisation_provider
        self._sender_decision_provider = sender_decision_provider
        self._corroboration_provider = corroboration_provider
        self._receipt_lookup_provider = receipt_lookup_provider

    async def verify_receipt_request_binding(
        self,
        envelope,
    ):
        self._require_snapshot()

        base_result = (
            await super().verify_receipt_request_binding(
                envelope
            )
        )

        identity_result = await asyncio.to_thread(
            verify_persisted_receipt_identity,
            request_id=envelope.receipt.requestId,
            receipt_id=envelope.receipt.receiptId,
            receipt_lookup_provider=self._receipt_lookup_provider,
        )

        return aggregate_verification_results([
            base_result,
            identity_result,
        ])

    async def verify_outcome_consistency(
        self,
        envelope,
    ):
        self._require_snapshot()

        compatibility_result = (
            await super().verify_outcome_consistency(
                envelope
            )
        )

        authoritative_result = verify_finalised_receipt(
            receipt=envelope.receipt.model_dump(
                mode="json"
            ),
            finalisation_provider=self._finalisation_provider,
            sender_decision_provider=self._sender_decision_provider,
            corroboration_provider=self._corroboration_provider,
            connection=self._connection,
        )

        return aggregate_verification_results([
            compatibility_result,
            authoritative_result,
        ])

    async def verify_historical_acceptance(
        self,
        envelope,
        evidence,
    ):
        self._require_snapshot()

        historical_result = (
            await super().verify_historical_acceptance(
                envelope,
                evidence,
            )
        )

        if (
            evidence.signedPayload.get("decision")
            != "CORROBORATED"
        ):
            return historical_result

        corroboration_result = verify_corroboration_record(
            request_id=envelope.receipt.requestId,
            evidence=evidence.model_dump(mode="json"),
            connection=self._connection,
            corroboration_provider=self._corroboration_provider,
        )

        return aggregate_verification_results([
            historical_result,
            corroboration_result,
        ])

        # --------------------------------------------------
# Authoritative P1 and P2 verification dependencies
# --------------------------------------------------

from datetime import datetime

from app.device_registry import (
    get_device_public_key,
    is_device_trusted_at,
    is_device_trusted_now,
)

from shared.signatures import verify_signature

from backend.app.repositories.request_repository import (
    get_request,
)

from backend.app.repositories.challenge_repository import (
    get_challenge_for_request,
)

from backend.app.services.receipt_verification_service import (
    UnavailableVerificationDependencies,
)

from app.membership_service import get_member_by_id
from app.device_registry import get_device_by_id
class AuthoritativeBaseVerificationDependencies(
    UnavailableVerificationDependencies
):
    """
    Read-only P1 and P2 verification against the
    caller-owned authoritative database snapshot.
    """

    def __init__(self, *, connection):
        self._connection = connection

    def _require_snapshot(self):
        if not self._connection.in_transaction:
            raise RuntimeError(
                "Active verification snapshot required."
            )

    def _verify_authorised_signer(self, request, payload):

        self._require_snapshot()

        decision = payload["decision"]

        if decision in ("CONFIRMED", "REJECTED"):

            expected_user_id = request["expectedSenderId"]

        elif decision == "CORROBORATED":

            member = get_member_by_id(
                payload["corroboratorId"],
                connection=self._connection,
            )

            if member is None:
                return None

            if member["memberId"] != payload["corroboratorId"]:
                return False

            if member["circleId"] != request["circleId"]:
                return False

            expected_user_id = member["userId"]

            if expected_user_id in (
                request["requesterId"],
                request["expectedSenderId"],
            ):
                return False

        else:
            return False

        device = get_device_by_id(
            payload["deviceId"],
            connection=self._connection,
        )

        if device is None:
            return None

        if device["deviceId"] != payload["deviceId"]:
            return False

        return device["ownerId"] == expected_user_id

    async def verify_receipt_request_binding(
        self,
        envelope,
    ):
        self._require_snapshot()

        receipt = envelope.receipt

        request = get_request(
            receipt.requestId,
            connection=self._connection,
        )

        if request is None:
            return False

        return (
            request["requestId"] == receipt.requestId
            and request["requestHash"] == receipt.requestHash
            and request["policyVersion"] == receipt.policyVersion
        )

    async def verify_evidence_request_binding(
        self,
        envelope,
        evidence,
    ):
        self._require_snapshot()

        receipt = envelope.receipt
        payload = evidence.signedPayload

        request = get_request(
            receipt.requestId,
            connection=self._connection,
        )

        challenge = get_challenge_for_request(
            receipt.requestId,
            connection=self._connection,
        )

        if request is None or challenge is None:
            return False

        request_fields = (
            "requestId",
            "requestHash",
            "requesterId",
            "expectedSenderId",
            "policyVersion",
        )

        if any(
            payload.get(field) != request[field]
            for field in request_fields
        ):
            return False

        challenge_fields = (
            "requestId",
            "requestHash",
            "requesterId",
            "expectedSenderId",
            "challengeId",
            "challengeCommitment",
            "expiresAt",
        )

        if any(
            payload.get(field) != challenge[field]
            for field in challenge_fields
        ):
            return False

        if not (
            challenge["issuedAt"]
            <= payload["signedAt"]
            < challenge["expiresAt"]
        ):
            return False

        return self._verify_authorised_signer(
            request,
            payload,
        )

    async def verify_signature(
        self,
        envelope,
        evidence,
    ):
        self._require_snapshot()

        public_key = get_device_public_key(
            evidence.signedPayload["deviceId"],
            connection=self._connection,
        )

        if public_key is None:
            return None

        return verify_signature(
            evidence.signedPayload,
            evidence.signature,
            public_key,
        )

    async def verify_historical_device_trust(
        self,
        envelope,
        evidence,
    ):
        self._require_snapshot()

        payload = evidence.signedPayload

        signed_at = datetime.fromisoformat(
            payload["signedAt"].replace(
                "Z", "+00:00"
            )
        )

        return is_device_trusted_at(
            payload["deviceId"],
            signed_at,
            connection=self._connection,
        )

    async def verify_current_device_trust(
        self,
        envelope,
        evidence,
    ):
        self._require_snapshot()

        return is_device_trusted_now(
            evidence.signedPayload["deviceId"],
            connection=self._connection,
        )

    # --------------------------------------------------
# Request-scoped integrated verification service
# --------------------------------------------------

from app import database

from app.corroboration_store import (
    get_verified_corroborations,
    get_accepted_corroborator_ids,
)

from decisions.decision_store import (
    get_accepted_sender_decision,
)

from decisions.finalisation_store import (
    get_finalisation_record,
)

from backend.app.services.evidence_compatibility_service import (
    CorroborationCompatibilityAdapter,
)

from backend.app.services.finalisation_compatibility_service import (
    FinalisationCompatibilityAdapter,
)

from backend.app.services.receipt_verification_service import (
    ReceiptVerificationService,
)


async def get_integrated_receipt_verification_service():
    """
    Open and close the verification connection on
    the asynchronous endpoint's owning thread.
    """

    connection = database.get_connection()

    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("BEGIN")

        corroborations = CorroborationCompatibilityAdapter(
            verified_lookup=get_verified_corroborations,
            accepted_ids_lookup=get_accepted_corroborator_ids,
        )

        finalisation = FinalisationCompatibilityAdapter(
            finalisation_lookup=get_finalisation_record,
            sender_lookup=get_accepted_sender_decision,
            corroborations=corroborations,
        )

        base = AuthoritativeBaseVerificationDependencies(
            connection=connection,
        )

        dependencies = IntegratedReceiptVerificationDependencies(
            connection=connection,
            finalisation=finalisation,
            base=base,
            finalisation_provider=get_finalisation_record,
            sender_decision_provider=get_accepted_sender_decision,
            corroboration_provider=get_verified_corroborations,
            historical_check=None,
        )

        yield ReceiptVerificationService(
            dependencies=dependencies,
        )

    finally:
        try:
            if connection.in_transaction:
                connection.rollback()
        finally:
            connection.close()