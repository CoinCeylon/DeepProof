"""Person 3 protocol adapters; application wiring remains integration work."""
from app import device_registry, membership_service, device_signing
from app import circle_trust_service
from app.historical_trust_service import (
    capture_historical_trust_reference,
)

class IdentityServiceAdapter:
    get_device_public_key = staticmethod(device_registry.get_device_public_key)
    is_device_trusted_at = staticmethod(device_registry.is_device_trusted_at)
    is_device_trusted_now = staticmethod(device_registry.is_device_trusted_now)
    is_circle_device_trusted_now = staticmethod(
        circle_trust_service.is_device_trusted_now
    )
    is_circle_device_trusted_at = staticmethod(
        circle_trust_service.is_device_trusted_at
    )
    capture_historical_trust_reference = staticmethod(
        capture_historical_trust_reference
    )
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

from request_management.app.services.authoritative_verification_dependencies import (
    AuthoritativeVerificationDependencies,
)

from request_management.app.services.receipt_verification_service import (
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

from request_management.app.repositories.request_repository import (
    get_request,
)

from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)

from request_management.app.services.receipt_verification_service import (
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
        """Verify persisted historical trust without current-state substitution."""

        self._require_snapshot()

        from app import clock
        from app.historical_trust_service import (
            validate_historical_trust_reference,
            HistoricalTrustUnavailable,
            HistoricalTrustNotGranted,
            LegacyTrustAssessment,
            assess_legacy_historical_trust,
        )
        from app.membership_service import get_membership
        from decisions.historical_trust_store import (
            get_decision_trust,
        )
        from decisions.decision_store import (
            get_accepted_sender_decision,
        )

        payload = evidence.signedPayload
        request_id = envelope.receipt.requestId

        request = get_request(
            request_id,
            connection=self._connection,
        )

        if request is None:
            return False

        if payload.get("requestId") != request_id:
            return False

        if payload.get("decision") == "CORROBORATED":
            from app.corroboration_receipt_history import (
                verify_corroboration_receipt_history,
            )

            return verify_corroboration_receipt_history(
                envelope,
                evidence,
                connection=self._connection,
            )

        if payload.get("decision") not in (
            "CONFIRMED",
            "REJECTED",
        ):
            return False

        if self._verify_authorised_signer(
            request,
            payload,
        ) is not True:
            return False

        stored = get_accepted_sender_decision(
            request_id,
            connection=self._connection,
        )

        if stored is None:
            return False

        supplied = evidence.model_dump(mode="json")

        for field in (
            "signedPayload",
            "signature",
            "receivedAt",
            "acceptedAt",
            "policyDecisionId",
        ):
            if supplied.get(field) != stored.get(field):
                return False

        references = get_decision_trust(
            request_id=request_id,
            connection=self._connection,
        )

        if references is None:
            # Conservative legacy assessment. Never manufacture references.
            member = get_membership(
                circle_id=request["circleId"],
                user_id=request["expectedSenderId"],
                connection=self._connection,
            )

            if not isinstance(member, dict):
                return None

            member_id = member.get("memberId")

            if not isinstance(member_id, str) or not member_id:
                return None

            try:
                signed = clock.parse_internal_timestamp(
                    payload["signedAt"]
                )
                received = clock.parse_internal_timestamp(
                    stored["receivedAt"]
                )
                accepted = clock.parse_internal_timestamp(
                    stored["acceptedAt"]
                )
                expires = clock.parse_internal_timestamp(
                    payload["expiresAt"]
                )

                if not signed <= received <= accepted < expires:
                    return False

                results = [
                    assess_legacy_historical_trust(
                        user_id=request["expectedSenderId"],
                        member_id=member_id,
                        circle_id=request["circleId"],
                        device_id=payload["deviceId"],
                        signed_at=timestamp,
                        connection=self._connection,
                    )
                    for timestamp in (
                        payload["signedAt"],
                        stored["acceptedAt"],
                    )
                ]

                if any(
                    result == LegacyTrustAssessment.NOT_TRUSTED
                    for result in results
                ):
                    return False

                if all(
                    result == LegacyTrustAssessment.TRUSTED
                    for result in results
                ):
                    return True

                return None

            except HistoricalTrustUnavailable:
                return None

            except HistoricalTrustNotGranted:
                return False

            except (KeyError, TypeError, ValueError):
                return False

        signing = references.get("signingReference")
        acceptance = references.get("acceptanceReference")

        if not isinstance(signing, dict):
            return False

        if not isinstance(acceptance, dict):
            return False

        user_id = request["expectedSenderId"]
        circle_id = request["circleId"]
        device_id = payload["deviceId"]
        member_id = signing.get("memberId")

        if not isinstance(member_id, str) or not member_id:
            return False

        if acceptance.get("memberId") != member_id:
            return False

        try:
            signed = clock.parse_internal_timestamp(
                payload["signedAt"]
            )

            received = clock.parse_internal_timestamp(
                stored["receivedAt"]
            )

            accepted = clock.parse_internal_timestamp(
                stored["acceptedAt"]
            )

            expires = clock.parse_internal_timestamp(
                payload["expiresAt"]
            )

            signing_observed = clock.parse_internal_timestamp(
                signing["observedAt"]
            )

            acceptance_observed = clock.parse_internal_timestamp(
                acceptance["observedAt"]
            )

            if not signed <= received <= accepted < expires:
                return False

            if signing_observed > acceptance_observed:
                return False

            if signing_observed.replace(microsecond=0) != signed:
                return False

            if acceptance_observed.replace(microsecond=0) != accepted:
                return False

            for reference in (signing, acceptance):

                if (
                    reference.get("userId") != user_id
                    or reference.get("memberId") != member_id
                    or reference.get("circleId") != circle_id
                    or reference.get("deviceId") != device_id
                ):
                    return False

                result = validate_historical_trust_reference(
                    reference=reference,
                    user_id=user_id,
                    member_id=member_id,
                    circle_id=circle_id,
                    device_id=device_id,
                    connection=self._connection,
                )

                if result is not True:
                    return False

        except HistoricalTrustUnavailable:
            return None

        except HistoricalTrustNotGranted:
            return False

        except (KeyError, TypeError, ValueError):
            return False

        return True

    async def verify_current_device_trust(
        self,
        envelope,
        evidence,
    ):
        """Check current trust in the authoritative request circle."""

        self._require_snapshot()

        request = get_request(
            envelope.receipt.requestId,
            connection=self._connection,
        )

        if request is None:
            return False

        payload = evidence.signedPayload

        if payload.get("requestId") != request["requestId"]:
            return False

        authorised = self._verify_authorised_signer(
            request,
            payload,
        )

        if authorised is not True:
            return authorised

        return circle_trust_service.is_device_trusted_now(
            device_id=payload["deviceId"],
            circle_id=request["circleId"],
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

from request_management.app.services.evidence_compatibility_service import (
    CorroborationCompatibilityAdapter,
)

from request_management.app.services.finalisation_compatibility_service import (
    FinalisationCompatibilityAdapter,
)

from request_management.app.services.receipt_verification_service import (
    ReceiptVerificationService,
)


async def get_integrated_receipt_verification_service():
    """
    Open and close the verification connection on
    the asynchronous endpoint's owning thread.
    """

    from decisions.historical_policy_verification import (
        verify_historical_policy_acceptance,
    )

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
            historical_check=verify_historical_policy_acceptance,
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