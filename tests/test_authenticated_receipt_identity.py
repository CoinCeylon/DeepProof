
"""Authenticated receipt identity integration regression tests."""

from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app import database, clock
import app.integration_adapters as adapters

from app.device_registry import provision_demo_devices
from app.membership_service import provision_demo_memberships
from app.cardano_client import CardanoClient

from request_management.app.models.request import CanonicalRequest
from request_management.app.services.request_locking_service import lock_request
from request_management.app.services.challenge_service import build_challenge
from request_management.app.repositories.request_repository import insert_request
from request_management.app.repositories.challenge_repository import insert_challenge

from request_management.app.routers.receipt_verification import (
    RECEIPT_REQUEST_EXAMPLE,
)

from request_management.app.services.receipt_verification_service import (
    ReceiptVerificationService,
    create_unavailable_cardano_result,
)

from decisions.finalisation_store import save_finalisation
from decisions.request_repository_adapter import (
    AuthoritativeRequestService,
)

from shared.receipt_commitment import compute_receipt_commitment

from main import create_integrated_app


@pytest.mark.parametrize(
    "identity_case,invalid_binding,expected",
    [
        ("matching", False, True),
        ("mismatched", False, False),
        ("unavailable", False, None),
        ("unavailable", True, False),
        ("matching", True, False),
    ],
)
def test_authenticated_receipt_identity(
    monkeypatch,
    tmp_path,
    identity_case,
    invalid_binding,
    expected,
):

    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "receipt_identity.db",
    )

    clock.reset_time()

    try:

        application = create_integrated_app(
            policy_service=object(),
        )

        provision_demo_devices()

        provision_demo_memberships(
            admin_user_id="alex",
            grant_suspend=False,
        )

        canonical = CanonicalRequest.model_validate({
            "schemaVersion": "1.1",
            "requestId": (
                "req_550e8400-e29b-41d4-a716-446655440000"
            ),
            "circleId": "circle_perera",
            "requesterId": "alex",
            "expectedSenderId": "mum",
            "channel": "email",
            "requestType": "money",
            "amountMinor": 485000,
            "currency": "USD",
            "recipientName": "Northbridge Supplies",
            "destinationAccount": "example-account",
            "description": "Please confirm invoice NB-208.",
            "policyVersion": 1,
            "createdAt": clock.now().strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),
        })

        locked = lock_request(canonical)
        challenge = build_challenge(locked)

        request_id = canonical.requestId
        request_service = AuthoritativeRequestService()

        with database.transaction() as conn:

            insert_request(
                locked,
                connection=conn,
            )

            insert_challenge(
                challenge,
                connection=conn,
            )

            assert request_service.update_request_status(
                request_id=request_id,
                status="delivered",
                connection=conn,
            ) is True

            request = request_service.get_request(
                request_id,
                connection=conn,
            )

        clock.advance_time(601)

        finalised_at = clock.now().strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )

        with database.transaction() as conn:

            assert request_service.expire_challenge(
                challenge_id=challenge.challengeId,
                connection=conn,
            ) is True

            assert request_service.update_request_status(
                request_id=request_id,
                status="expired",
                connection=conn,
            ) is True

            save_finalisation(
                request_id=request_id,
                request_hash=request["requestHash"],
                outcome="UNVERIFIED",
                reason_code="NO_CORROBORATION",
                policy_version=1,
                finalised_at=finalised_at,
                connection=conn,
            )

        envelope = deepcopy(RECEIPT_REQUEST_EXAMPLE)

        envelope["receipt"].update({
            "requestId": request_id,
            "requestHash": request["requestHash"],
            "outcome": "UNVERIFIED",
            "reasonCode": "NO_CORROBORATION",
            "evidence": [],
            "createdAt": finalised_at,
        })

        persisted = deepcopy(envelope)

        if identity_case == "mismatched":

            persisted["receipt"]["receiptId"] = (
                "rcpt_550e8400-e29b-41d4-a716-446655440099"
            )

        persisted["cardano"]["commitment"] = (
            compute_receipt_commitment(
                persisted["receipt"],
                persisted["salt"],
            )
        )

        if invalid_binding:

            envelope["receipt"]["requestHash"] = (
                "0" * 64
                if request["requestHash"] != "0" * 64
                else "1" * 64
            )

        envelope["cardano"]["commitment"] = (
            compute_receipt_commitment(
                envelope["receipt"],
                envelope["salt"],
            )
        )

        lookup_calls = []

        def receipt_lookup(self, requested_id):

            lookup_calls.append(requested_id)

            assert requested_id == request_id

            if identity_case == "unavailable":
                return None

            return deepcopy(persisted)

        monkeypatch.setattr(
            CardanoClient,
            "get_receipt_by_request_id",
            receipt_lookup,
        )

        async def unavailable_cardano(self, envelope):

            return create_unavailable_cardano_result(
                envelope,
                "CARDANO_SERVICE_UNAVAILABLE",
            )

        monkeypatch.setattr(
            ReceiptVerificationService,
            "verify_cardano",
            unavailable_cardano,
        )

        snapshot_connections = []

        original_request_lookup = adapters.get_request
        original_finalisation_lookup = (
            adapters.get_finalisation_record
        )

        def check_snapshot(connection):

            assert connection is not None
            assert connection.in_transaction

            assert connection.execute(
                "PRAGMA query_only"
            ).fetchone()[0] == 1

            snapshot_connections.append(connection)

        def tracked_request_lookup(
            request_id,
            *,
            connection=None,
        ):

            check_snapshot(connection)

            return original_request_lookup(
                request_id,
                connection=connection,
            )

        def tracked_finalisation_lookup(
            request_id,
            *,
            connection=None,
        ):

            check_snapshot(connection)

            return original_finalisation_lookup(
                request_id,
                connection=connection,
            )

        monkeypatch.setattr(
            adapters,
            "get_request",
            tracked_request_lookup,
        )

        monkeypatch.setattr(
            adapters,
            "get_finalisation_record",
            tracked_finalisation_lookup,
        )

        with TestClient(application) as client:

            session = client.post(
                "/api/demo/session",
                json={
                    "userId": "dilini",
                    "deviceId": "device_dilini_01",
                },
            )

            assert session.status_code == 200, session.text

            token = session.json()["accessToken"]

            response = client.post(
                "/api/receipts/verify",
                headers={
                    "Authorization": f"Bearer {token}",
                },
                json=envelope,
            )

            assert response.status_code == 200, response.text

            result = response.json()

            assert result["requestBindingValid"] is expected

            assert result["signatureValid"] is None
            assert result["validWhenSigned"] is None
            assert result["trustedNow"] is None
            assert result["historicalAcceptanceValid"] is None

            assert result["outcomeConsistencyValid"] is (
                not invalid_binding
            )

            assert result["cardanoCommitmentValid"] is None

            assert (
                result["cardanoVerification"]["status"]
                == "UNAVAILABLE"
            )

        assert lookup_calls == [request_id]

        assert len(snapshot_connections) >= 2

        assert all(
            conn is snapshot_connections[0]
            for conn in snapshot_connections
        )

    finally:

        clock.reset_time()
