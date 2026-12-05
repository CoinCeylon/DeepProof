from unittest.mock import Mock

from app.receipt_service import ReceiptService

from app.receipt_trigger_support import (
    ReceiptTriggerAdapter,
)

from decisions.receipt_integration_adapter import (
    create_authoritative_receipt_service,
    create_authoritative_receipt_trigger,
)


def test_authoritative_receipt_service_factory():

    cardano_client = Mock()

    service = create_authoritative_receipt_service(
        cardano_client=cardano_client,
    )

    assert isinstance(
        service,
        ReceiptService,
    )

    cardano_client.register_receipt.assert_not_called()

    cardano_client.get_receipt_by_request_id.assert_not_called()


def test_authoritative_receipt_trigger_factory():

    cardano_client = Mock()

    trigger = create_authoritative_receipt_trigger(
        cardano_client=cardano_client,
    )

    assert isinstance(
        trigger,
        ReceiptTriggerAdapter,
    )

    assert callable(
        trigger.create_receipt_for_request
    )

    cardano_client.register_receipt.assert_not_called()

    cardano_client.get_receipt_by_request_id.assert_not_called()

import pytest

from contextlib import closing

from app import database

from test_integrated_sender_acceptance import (
    integrated_acceptance,
)

from test_request_repository_integration import (
    integrated_request,
)


@pytest.mark.parametrize(
    "decision,expected_outcome",
    [
        ("CONFIRMED", "DIRECTLY_AUTHORISED"),
        ("REJECTED", "REJECTED"),
    ],
)
def test_actual_receipt_from_committed_evidence(
    integrated_acceptance,
    decision,
    expected_outcome,
):

    (
        client,
        headers,
        service,
        request_id,
        challenge_id,
        receipt,
        observations,
    ) = integrated_acceptance

    response = client.post(
        f"/api/challenges/{challenge_id}/decision",
        headers=headers,
        json={"decision": decision},
    )

    assert response.status_code == 200, response.text

    from fake_cardano import FakeCardanoClient
    cardano_client = FakeCardanoClient()

    trigger = create_authoritative_receipt_trigger(
        cardano_client=cardano_client,
    )

    result = trigger.create_receipt_for_request(
        request_id
    )

    portable = result["receipt"]

    assert portable["requestId"] == request_id

    assert portable["outcome"] == expected_outcome

    assert portable["policyVersion"] == 1

    assert len(portable["evidence"]) == 1

    assert result["cardano"]["status"] == "PENDING"

    with closing(database.get_connection()) as conn:

        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        from decisions.decision_store import (
            get_accepted_sender_decision,
        )

        from decisions.finalisation_store import (
            get_finalisation_record,
        )

        accepted = get_accepted_sender_decision(
            request_id,
            connection=conn,
        )

        finalisation = get_finalisation_record(
            request_id,
            connection=conn,
        )

        assert portable["requestHash"] == (
            finalisation["requestHash"]
        )

        assert portable["createdAt"] == (
            finalisation["finalisedAt"]
        )

        assert portable["reasonCode"] == (
            finalisation["reasonCode"]
        )

        assert portable["evidence"][0] == {
            field: accepted[field]
            for field in (
                "signedPayload",
                "signature",
                "receivedAt",
                "acceptedAt",
                "policyDecisionId",
            )
        }

        assert conn.total_changes == 0
