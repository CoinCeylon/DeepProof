
import logging

import pytest
from fastapi.testclient import TestClient

from app import database
from app.cardano_client import CardanoResponseError
from app.receipt_trigger_support import (
    ReceiptAttemptSkipped,
    classify_receipt_failure,
)
from decisions.durable_receipt_recovery import (
    DurableReceiptTrigger,
    AuthoritativeReceiptRecoverySource,
)
from decisions.receipt_trigger import (
    trigger_receipt_after_commit,
)
from tests.test_application_receipt_recovery import (
    receipt_runtime,
    recovery_record,
    build_application,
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


@pytest.mark.parametrize(
    "state,expected_status",
    [
        ("COMPLETE", "ALREADY_COMPLETE"),
        ("IN_PROGRESS", "ALREADY_IN_PROGRESS"),
        ("BLOCKED", "RECOVERY_BLOCKED"),
    ],
)
def test_existing_recovery_state_is_not_service_failure(
    receipt_runtime,
    caplog,
    state,
    expected_status,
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
    assert first.json()["isFinal"] is True
    assert len(cardano.registrations) == 1

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE receipt_recovery
            SET state=?, status=?
            WHERE request_id=?
            """,
            (state, state, request_id),
        )

    original_record = recovery_record(request_id)
    original_snapshot = snapshot(request_id)
    original_lookups = list(cardano.lookups)
    original_registrations = list(cardano.registrations)

    class ForbiddenService:
        def create_receipt_for_request(self, request_id):
            pytest.fail("Suppressed attempt reached receipt service")

    service = DurableReceiptTrigger(ForbiddenService())

    with pytest.raises(ReceiptAttemptSkipped) as caught:
        service.create_receipt_for_request(request_id)

    assert caught.value.state == state
    assert caught.value.status == expected_status

    caplog.clear()

    with caplog.at_level(
        logging.DEBUG,
        logger="decisions.receipt_trigger",
    ):
        result = trigger_receipt_after_commit(
            request_id=request_id,
            receipt_service=service,
        )

    assert result == {
        "requestId": request_id,
        "status": expected_status,
        "retryable": False,
    }

    assert "INVALID_SERVICE_RESPONSE" not in caplog.text

    if state == "BLOCKED":
        assert "operator review required" in caplog.text
    else:
        assert not any(
            record.levelno >= logging.WARNING
            and record.name == "decisions.receipt_trigger"
            for record in caplog.records
        )

    reconstructed = build_application(runtime, cardano)

    with TestClient(reconstructed) as client:
        repeated = client.get(
            f"/api/requests/{request_id}/result",
            headers=headers,
        )

    assert repeated.status_code == 200
    assert repeated.json() == first.json()

    assert recovery_record(request_id) == original_record
    assert snapshot(request_id) == original_snapshot
    assert cardano.lookups == original_lookups
    assert cardano.registrations == original_registrations

    assert request_id not in (
        AuthoritativeReceiptRecoverySource()
        .get_pending_receipt_request_ids()
    )


def test_genuine_invalid_response_remains_failure(
    receipt_runtime,
    caplog,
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
    assert first.json()["isFinal"] is True

    original = snapshot(request_id)

    class InvalidService:
        def create_receipt_for_request(self, request_id):
            raise CardanoResponseError("Invalid test response")

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE receipt_recovery
            SET state='RETRY', status='PENDING'
            WHERE request_id=?
            """,
            (request_id,),
        )

    service = DurableReceiptTrigger(InvalidService())

    caplog.clear()

    with caplog.at_level(
        logging.WARNING,
        logger="decisions.receipt_trigger",
    ):
        result = trigger_receipt_after_commit(
            request_id=request_id,
            receipt_service=service,
        )

    assert result["status"] == "INVALID_SERVICE_RESPONSE"
    assert result["retryable"] is None

    assert "INVALID_SERVICE_RESPONSE" in caplog.text

    assert recovery_record(request_id) == {
        "state": "BLOCKED",
        "status": "INVALID_SERVICE_RESPONSE",
        "attempts": 2,
    }

    assert snapshot(request_id) == original

    assert classify_receipt_failure(
        CardanoResponseError("Invalid response")
    ) == {
        "status": "INVALID_SERVICE_RESPONSE",
        "retryable": None,
    }


@pytest.mark.parametrize(
    "state,expected_status",
    [
        ("COMPLETE", "ALREADY_COMPLETE"),
        ("IN_PROGRESS", "ALREADY_IN_PROGRESS"),
        ("BLOCKED", "RECOVERY_BLOCKED"),
    ],
)
def test_skipped_attempt_preserves_legacy_exception_contract(
    state,
    expected_status,
):
    error = ReceiptAttemptSkipped(state)

    assert isinstance(error, CardanoResponseError)
    assert error.state == state
    assert error.status == expected_status

    assert classify_receipt_failure(error) == {
        "status": expected_status,
        "retryable": False,
    }

    with pytest.raises(CardanoResponseError):
        raise error


def test_skipped_attempt_rejects_invalid_state():
    with pytest.raises(
        ValueError,
        match="INVALID_RECEIPT_RECOVERY_STATE",
    ):
        ReceiptAttemptSkipped("RETRY")


def test_response_error_classification_is_unchanged():
    error = CardanoResponseError("Invalid response")

    assert classify_receipt_failure(error) == {
        "status": "INVALID_SERVICE_RESPONSE",
        "retryable": None,
    }
