
from contextlib import closing
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app import database
from app.receipt_service import (
    derive_receipt_id,
    validate_receipt_structure,
)
from decisions.durable_receipt_recovery import (
    AuthoritativeReceiptRecoverySource,
)
from main import create_integrated_app
from policy.services import eligibility_service
from shared.receipt_commitment import (
    compute_receipt_commitment,
)
from tests.test_finalisation_account_security import (
    snapshot,
    advance_past_challenge_expiry,
)
from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_request_runtime,
    authoritative_policy_runtime,
    authoritative_http_runtime,
)


class ControlledCardanoBoundary:

    def __init__(self):
        self.persisted = None
        self.registrations = []
        self.lookups = []
        self.confirm = False

    def get_receipt_by_request_id(self, request_id):
        self.lookups.append(request_id)

        if self.persisted is not None:
            assert (
                self.persisted["receipt"]["requestId"]
                == request_id
            )

        return deepcopy(self.persisted)

    def register_receipt(self, receipt):
        validate_receipt_structure(receipt)

        request_id = receipt["requestId"]

        request, challenge, finalisation = snapshot(
            request_id
        )

        assert finalisation is not None
        assert finalisation["isFinal"] is True
        assert request["status"] == "expired"
        assert challenge["state"] == "expired"

        assert receipt["requestHash"] == finalisation["requestHash"]
        assert receipt["policyVersion"] == finalisation["policyVersion"]
        assert receipt["outcome"] == finalisation["outcome"]
        assert receipt["reasonCode"] == finalisation["reasonCode"]
        assert receipt["createdAt"] == finalisation["finalisedAt"]

        self.registrations.append(deepcopy(receipt))

        if self.persisted is None:
            salt = "ab" * 32

            self.persisted = {
                "receipt": deepcopy(receipt),
                "salt": salt,
                "cardano": {
                    "network": "preprod",
                    "metadataLabel": 2026,
                    "commitment": compute_receipt_commitment(
                        receipt,
                        salt,
                    ),
                    "txHash": "c" * 64,
                    "status": "PENDING",
                },
            }
        else:
            assert self.persisted["receipt"] == receipt

        if self.confirm:
            self.persisted["cardano"]["status"] = "CONFIRMED"

        return deepcopy(self.persisted)


def recovery_record(request_id):
    with closing(database.get_connection()) as conn:
        row = conn.execute(
            '''
            SELECT state, status, attempts
            FROM receipt_recovery
            WHERE request_id = ?
            ''',
            (request_id,),
        ).fetchone()

        return dict(row) if row is not None else None


def build_application(runtime, cardano):
    return create_integrated_app(
        policy_service=eligibility_service,
        cardano_client=cardano,
        enable_account_corroboration=True,
        request_creation_dependencies=runtime.creation_dependencies,
    )


@pytest.fixture
def receipt_runtime(creation_http_runtime):
    runtime, _, body, headers = creation_http_runtime

    cardano = ControlledCardanoBoundary()

    application = build_application(runtime, cardano)

    request_id = runtime.request["requestId"]

    return runtime, application, headers, request_id, cardano


def test_nonfinal_request_does_not_register_receipt(
    receipt_runtime,
):
    runtime, application, headers, request_id, cardano = (
        receipt_runtime
    )

    before = snapshot(request_id)

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 200
    assert response.json()["isFinal"] is False

    assert snapshot(request_id) == before
    assert cardano.registrations == []
    assert cardano.lookups == []
    assert recovery_record(request_id) is None


def test_application_generates_authoritative_receipt(
    receipt_runtime,
):
    runtime, application, headers, request_id, cardano = (
        receipt_runtime
    )

    advance_past_challenge_expiry(runtime, request_id)

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert response.status_code == 200
    assert response.json()["isFinal"] is True

    assert len(cardano.registrations) == 1

    envelope = cardano.persisted
    receipt = envelope["receipt"]

    assert set(receipt) == {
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

    assert receipt["version"] == 1
    assert receipt["receiptId"] == derive_receipt_id(request_id)
    assert receipt["requestId"] == request_id
    assert receipt["outcome"] == "UNVERIFIED"
    assert receipt["reasonCode"] == "NO_CORROBORATION"
    assert receipt["evidence"] == []

    assert envelope["cardano"]["commitment"] == (
        compute_receipt_commitment(
            receipt,
            envelope["salt"],
        )
    )

    assert recovery_record(request_id) == {
        "state": "RETRY",
        "status": "PENDING",
        "attempts": 1,
    }

    assert request_id in (
        AuthoritativeReceiptRecoverySource()
        .get_pending_receipt_request_ids()
    )


def test_pending_receipt_recovery_and_duplicate_prevention(
    receipt_runtime,
):
    runtime, application, headers, request_id, cardano = (
        receipt_runtime
    )

    advance_past_challenge_expiry(runtime, request_id)

    with TestClient(application) as client:
        first = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert first.status_code == 200
    assert first.json()["isFinal"] is True
    assert len(cardano.registrations) == 1

    original = deepcopy(cardano.persisted)
    original_state = snapshot(request_id)

    assert recovery_record(request_id)["state"] == "RETRY"

    cardano.confirm = True

    reconstructed = build_application(runtime, cardano)

    with TestClient(reconstructed) as client:
        second = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

        assert second.status_code == 200
        assert second.json() == first.json()

        assert len(cardano.registrations) == 2

        confirmed = deepcopy(cardano.persisted)

        assert confirmed["cardano"]["status"] == "CONFIRMED"
        assert confirmed["receipt"] == original["receipt"]
        assert confirmed["salt"] == original["salt"]

        for field in ("commitment", "txHash"):
            assert (
                confirmed["cardano"][field]
                == original["cardano"][field]
            )

        assert recovery_record(request_id) == {
            "state": "COMPLETE",
            "status": "CONFIRMED",
            "attempts": 2,
        }

        for _ in range(3):
            repeated = client.get(
                f"/api/requests/{request_id}/result",
                headers=headers,
            )

            assert repeated.status_code == 200
            assert repeated.json() == first.json()

        assert len(cardano.registrations) == 2

    assert cardano.persisted == confirmed
    assert snapshot(request_id) == original_state

    assert request_id not in (
        AuthoritativeReceiptRecoverySource()
        .get_pending_receipt_request_ids()
    )

    assert recovery_record(request_id)["attempts"] == 2


def test_confirmed_receipt_survives_application_reconstruction(
    receipt_runtime,
):
    runtime, application, headers, request_id, cardano = (
        receipt_runtime
    )

    advance_past_challenge_expiry(runtime, request_id)

    cardano.confirm = True

    with TestClient(application) as client:
        first = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert first.status_code == 200
    assert len(cardano.registrations) == 1

    original = deepcopy(cardano.persisted)
    original_state = snapshot(request_id)

    assert recovery_record(request_id) == {
        "state": "COMPLETE",
        "status": "CONFIRMED",
        "attempts": 1,
    }

    reconstructed = build_application(runtime, cardano)

    with TestClient(reconstructed) as client:
        second = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert second.status_code == 200
    assert second.json() == first.json()

    assert len(cardano.registrations) == 1
    assert cardano.persisted == original
    assert snapshot(request_id) == original_state
    assert recovery_record(request_id)["attempts"] == 1


def test_unauthenticated_result_cannot_register_receipt(
    receipt_runtime,
):
    runtime, application, headers, request_id, cardano = (
        receipt_runtime
    )

    advance_past_challenge_expiry(runtime, request_id)

    before = snapshot(request_id)

    with TestClient(application) as client:
        response = client.get(
            f"/api/requests/{request_id}/result"
        )

    assert response.status_code == 401
    assert snapshot(request_id) == before

    assert cardano.registrations == []
    assert cardano.lookups == []
    assert recovery_record(request_id) is None
