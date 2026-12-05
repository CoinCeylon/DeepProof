
import asyncio
from contextlib import closing
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app import database, device_registry
from app.receipt_service import (
    derive_receipt_id,
    validate_receipt_structure,
)
from app.integration_adapters import (
    AuthoritativeBaseVerificationDependencies,
)
from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
    SignedEvidence,
)
from decisions.decision_store import (
    get_accepted_sender_decision,
)
from decisions.historical_policy_verification import (
    verify_historical_policy_acceptance,
)
from shared.signatures import verify_signature
from shared.receipt_commitment import (
    compute_receipt_commitment,
)
from tests.test_application_receipt_recovery import (
    ControlledCardanoBoundary,
    build_application,
    recovery_record,
)
from tests.test_finalisation_account_security import snapshot
from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_request_runtime,
    authoritative_policy_runtime,
    authoritative_http_runtime,
)


PORTABLE_FIELDS = (
    "signedPayload",
    "signature",
    "receivedAt",
    "acceptedAt",
    "policyDecisionId",
)


class SignedReceiptBoundary(ControlledCardanoBoundary):

    def register_receipt(self, receipt):
        validate_receipt_structure(receipt)

        request_id = receipt["requestId"]

        request, challenge, finalisation = snapshot(
            request_id
        )

        assert finalisation is not None
        assert finalisation["isFinal"] is True

        expected_status = {
            "DIRECTLY_AUTHORISED": "confirmed",
            "REJECTED": "rejected",
        }[receipt["outcome"]]

        assert request["status"] == expected_status
        assert challenge["state"] == "used"

        for field in (
            "requestHash",
            "policyVersion",
            "outcome",
            "reasonCode",
        ):
            assert receipt[field] == finalisation[field]

        assert receipt["createdAt"] == (
            finalisation["finalisedAt"]
        )

        assert receipt["receiptId"] == (
            derive_receipt_id(request_id)
        )

        with closing(database.get_connection()) as conn:
            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")

            accepted = get_accepted_sender_decision(
                request_id,
                connection=conn,
            )

            assert accepted is not None

            assert receipt["evidence"] == [{
                field: accepted[field]
                for field in PORTABLE_FIELDS
            }]

            assert conn.total_changes == 0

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


@pytest.fixture
def signed_receipt_runtime(creation_http_runtime):
    runtime, _, _, requester_headers = creation_http_runtime

    cardano = SignedReceiptBoundary()
    cardano.confirm = True

    application = build_application(runtime, cardano)

    sender_headers = {
        "Authorization": (
            "Bearer " + runtime.sender["accessToken"]
        ),
    }

    request_id = runtime.request["requestId"]

    _, challenge, _ = snapshot(request_id)

    return (
        runtime,
        application,
        requester_headers,
        sender_headers,
        request_id,
        challenge["challengeId"],
        cardano,
    )


@pytest.mark.parametrize(
    "decision,expected_outcome,expected_status",
    [
        (
            "CONFIRMED",
            "DIRECTLY_AUTHORISED",
            "confirmed",
        ),
        (
            "REJECTED",
            "REJECTED",
            "rejected",
        ),
    ],
)
def test_account_signed_receipt(
    signed_receipt_runtime,
    decision,
    expected_outcome,
    expected_status,
):
    (
        runtime,
        application,
        requester_headers,
        sender_headers,
        request_id,
        challenge_id,
        cardano,
    ) = signed_receipt_runtime

    assert cardano.registrations == []
    assert recovery_record(request_id) is None

    with TestClient(application) as client:
        response = client.post(
            f"/api/challenges/{challenge_id}/decision",
            headers=sender_headers,
            json={"decision": decision},
        )

        assert response.status_code == 200

        assert len(cardano.registrations) == 1

        original = deepcopy(cardano.persisted)

        envelope = ReceiptEnvelope.model_validate(original)

        receipt = original["receipt"]

        assert receipt["outcome"] == expected_outcome
        assert len(receipt["evidence"]) == 1

        assert set(receipt["evidence"][0]) == set(
            PORTABLE_FIELDS
        )

        assert receipt["evidence"][0]["signedPayload"][
            "decision"
        ] == decision

        request, challenge, finalisation = snapshot(
            request_id
        )

        assert request["status"] == expected_status
        assert challenge["state"] == "used"
        assert finalisation["outcome"] == expected_outcome

        evidence = SignedEvidence.model_validate(
            receipt["evidence"][0]
        )

        with closing(database.get_connection()) as conn:
            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")

            accepted = get_accepted_sender_decision(
                request_id,
                connection=conn,
            )

            sender = runtime.identities["sender"]

            public_key = device_registry.get_device_public_key(
                sender.device_id,
                connection=conn,
            )

            assert verify_signature(
                accepted["signedPayload"],
                accepted["signature"],
                public_key,
            ) is True

            assert verify_historical_policy_acceptance(
                envelope,
                evidence,
                conn,
            ) is True

            dependencies = (
                AuthoritativeBaseVerificationDependencies(
                    connection=conn,
                )
            )

            async def verify():
                assert await dependencies.verify_receipt_request_binding(
                    envelope
                ) is True

                assert await dependencies.verify_evidence_request_binding(
                    envelope,
                    evidence,
                ) is True

                assert await dependencies.verify_signature(
                    envelope,
                    evidence,
                ) is True

                assert await dependencies.verify_historical_device_trust(
                    envelope,
                    evidence,
                ) is True

                assert await dependencies.verify_current_device_trust(
                    envelope,
                    evidence,
                ) is True

            asyncio.run(verify())

            assert conn.total_changes == 0

        assert recovery_record(request_id) == {
            "state": "COMPLETE",
            "status": "CONFIRMED",
            "attempts": 1,
        }

        result = client.get(
            f"/api/requests/{request_id}/result",
            headers=requester_headers,
        )

        assert result.status_code == 200
        assert result.json()["isFinal"] is True

        assert len(cardano.registrations) == 1

        assert cardano.persisted == original


@pytest.mark.parametrize(
    "decision",
    ["CONFIRMED", "REJECTED"],
)
def test_signed_receipt_survives_device_compromise(
    signed_receipt_runtime,
    decision,
):
    (
        runtime,
        application,
        requester_headers,
        sender_headers,
        request_id,
        challenge_id,
        cardano,
    ) = signed_receipt_runtime

    with TestClient(application) as client:
        response = client.post(
            f"/api/challenges/{challenge_id}/decision",
            headers=sender_headers,
            json={"decision": decision},
        )

        assert response.status_code == 200
        assert len(cardano.registrations) == 1

    original = deepcopy(cardano.persisted)
    original_state = snapshot(request_id)

    envelope = ReceiptEnvelope.model_validate(original)

    evidence = SignedEvidence.model_validate(
        original["receipt"]["evidence"][0]
    )

    runtime.advance()

    sender = runtime.identities["sender"]

    device_registry.mark_device_compromised(
        sender.device_id,
        sender.user_id,
    )

    with closing(database.get_connection()) as conn:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        dependencies = (
            AuthoritativeBaseVerificationDependencies(
                connection=conn,
            )
        )

        async def verify_after_compromise():
            assert await dependencies.verify_historical_device_trust(
                envelope,
                evidence,
            ) is True

            assert await dependencies.verify_current_device_trust(
                envelope,
                evidence,
            ) is False

            assert await dependencies.verify_signature(
                envelope,
                evidence,
            ) is True

        asyncio.run(verify_after_compromise())

        assert verify_historical_policy_acceptance(
            envelope,
            evidence,
            conn,
        ) is True

        accepted = get_accepted_sender_decision(
            request_id,
            connection=conn,
        )

        assert original["receipt"]["evidence"][0] == {
            field: accepted[field]
            for field in PORTABLE_FIELDS
        }

        assert conn.total_changes == 0

    reconstructed = build_application(runtime, cardano)

    with TestClient(reconstructed) as client:
        result = client.get(
            f"/api/requests/{request_id}/result",
            headers=requester_headers,
        )

        assert result.status_code == 200
        assert result.json()["isFinal"] is True

    assert cardano.persisted == original
    assert snapshot(request_id) == original_state
    assert len(cardano.registrations) == 1

    assert recovery_record(request_id)["state"] == "COMPLETE"
    assert recovery_record(request_id)["attempts"] == 1
