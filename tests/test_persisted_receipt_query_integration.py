"""Persisted account and signed receipt HTTP integration."""

from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app import receipt_query_service as service

from tests.test_application_signed_receipts import (
    signed_receipt_runtime,
)

from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_request_runtime,
    authoritative_policy_runtime,
    authoritative_http_runtime,
)

from tests.test_application_receipt_recovery import (
    recovery_record,
)

from tests.test_finalisation_account_security import (
    snapshot,
)


@pytest.fixture
def receipt_http_runtime(
    signed_receipt_runtime,
    monkeypatch,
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

    # Only the external Cardano transport is replaced.
    # Account validation, SQLite persistence, ownership,
    # signatures and receipt consistency remain real.
    monkeypatch.setattr(
        service,
        "CardanoClient",
        lambda **kwargs: cardano,
    )

    with TestClient(application) as client:
        yield (
            client,
            runtime,
            requester_headers,
            sender_headers,
            request_id,
            challenge_id,
            cardano,
        )


def finalise(data, decision="CONFIRMED"):
    (
        client,
        runtime,
        requester_headers,
        sender_headers,
        request_id,
        challenge_id,
        cardano,
    ) = data

    response = client.post(
        f"/api/challenges/{challenge_id}/decision",
        headers=sender_headers,
        json={"decision": decision},
    )

    assert response.status_code == 200
    assert len(cardano.registrations) == 1
    assert cardano.persisted is not None

    return deepcopy(cardano.persisted)


@pytest.mark.parametrize(
    "decision,outcome",
    [
        ("CONFIRMED", "DIRECTLY_AUTHORISED"),
        ("REJECTED", "REJECTED"),
    ],
)
def test_owner_retrieves_original_signed_receipt(
    receipt_http_runtime,
    decision,
    outcome,
):
    data = receipt_http_runtime

    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = data

    original = finalise(data, decision)

    before = snapshot(request_id)
    recovery_before = recovery_record(request_id)
    registrations = deepcopy(cardano.registrations)

    response = client.get(
        f"/api/receipts/{request_id}",
        headers=owner,
    )

    assert response.status_code == 200, response.text
    assert response.json() == original
    assert response.json()["receipt"]["outcome"] == outcome
    assert response.headers["cache-control"] == "no-store"

    assert snapshot(request_id) == before
    assert recovery_record(request_id) == recovery_before
    assert cardano.registrations == registrations


@pytest.mark.parametrize(
    "decision,outcome",
    [
        ("CONFIRMED", "DIRECTLY_AUTHORISED"),
        ("REJECTED", "REJECTED"),
    ],
)
def test_owner_history_matches_persisted_receipt(
    receipt_http_runtime,
    decision,
    outcome,
):
    data = receipt_http_runtime

    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = data

    original = finalise(data, decision)

    before = snapshot(request_id)
    registrations = deepcopy(cardano.registrations)

    response = client.get(
        "/api/receipts?limit=20&offset=0",
        headers=owner,
    )

    assert response.status_code == 200, response.text

    records = response.json()["receipts"]

    matching = [
        record for record in records
        if record["requestId"] == request_id
    ]

    assert len(matching) == 1

    record = matching[0]

    assert record["receiptId"] == (
        original["receipt"]["receiptId"]
    )
    assert record["outcome"] == outcome
    assert record["receiptAvailable"] is True
    assert record["cardanoStatus"] == (
        original["cardano"]["status"]
    )

    assert "evidence" not in record
    assert "salt" not in record
    assert response.headers["cache-control"] == "no-store"

    assert snapshot(request_id) == before
    assert cardano.registrations == registrations


def test_sender_cannot_retrieve_requester_receipt(
    receipt_http_runtime,
):
    data = receipt_http_runtime

    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = data

    original = finalise(data)
    lookups = deepcopy(cardano.lookups)

    response = client.get(
        f"/api/receipts/{request_id}",
        headers=sender,
    )

    assert response.status_code in (403, 404)
    assert original["receipt"]["receiptId"] not in response.text
    assert original["salt"] not in response.text
    assert cardano.lookups == lookups
    assert len(cardano.registrations) == 1


def test_sender_history_excludes_requester_receipt(
    receipt_http_runtime,
):
    data = receipt_http_runtime

    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = data

    original = finalise(data)

    response = client.get(
        "/api/receipts",
        headers=sender,
    )

    assert response.status_code == 200, response.text

    assert all(
        record["requestId"] != request_id
        for record in response.json()["receipts"]
    )

    assert original["receipt"]["receiptId"] not in response.text
    assert original["salt"] not in response.text
    assert len(cardano.registrations) == 1


@pytest.mark.parametrize(
    "endpoint",
    ["history", "detail"],
)
def test_unauthenticated_receipt_access_denied(
    receipt_http_runtime,
    endpoint,
):
    data = receipt_http_runtime

    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = data

    finalise(data)
    lookups = deepcopy(cardano.lookups)

    path = (
        "/api/receipts"
        if endpoint == "history"
        else f"/api/receipts/{request_id}"
    )

    response = client.get(path)

    assert response.status_code in (401, 403)
    assert cardano.lookups == lookups
    assert len(cardano.registrations) == 1


def test_nonfinal_request_has_no_receipt(
    receipt_http_runtime,
):
    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = receipt_http_runtime

    before = snapshot(request_id)

    history = client.get(
        "/api/receipts",
        headers=owner,
    )

    assert history.status_code == 200, history.text

    assert all(
        record["requestId"] != request_id
        for record in history.json()["receipts"]
    )

    detail = client.get(
        f"/api/receipts/{request_id}",
        headers=owner,
    )

    assert detail.status_code == 404
    assert cardano.registrations == []
    assert cardano.lookups == []
    assert snapshot(request_id) == before


def test_missing_stored_receipt_preserves_outcome(
    receipt_http_runtime,
):
    data = receipt_http_runtime

    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = data

    original = finalise(data)
    before = snapshot(request_id)

    cardano.persisted = None

    history = client.get(
        "/api/receipts",
        headers=owner,
    )

    assert history.status_code == 200, history.text

    record = next(
        item for item in history.json()["receipts"]
        if item["requestId"] == request_id
    )

    assert record["outcome"] == original["receipt"]["outcome"]
    assert record["receiptAvailable"] is False
    assert record["receiptId"] is None
    assert record["cardanoStatus"] == "UNAVAILABLE"

    detail = client.get(
        f"/api/receipts/{request_id}",
        headers=owner,
    )

    assert detail.status_code == 503
    assert snapshot(request_id) == before
    assert len(cardano.registrations) == 1


def test_invalid_commitment_not_returned(
    receipt_http_runtime,
):
    data = receipt_http_runtime

    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = data

    original = finalise(data)
    before = snapshot(request_id)

    cardano.persisted["cardano"]["commitment"] = "0" * 64

    response = client.get(
        f"/api/receipts/{request_id}",
        headers=owner,
    )

    assert response.status_code == 503
    assert original["salt"] not in response.text
    assert snapshot(request_id) == before
    assert len(cardano.registrations) == 1


def test_repeated_reads_never_register_again(
    receipt_http_runtime,
):
    data = receipt_http_runtime

    (
        client, _, owner, sender,
        request_id, _, cardano,
    ) = data

    original = finalise(data)
    before = snapshot(request_id)
    recovery_before = recovery_record(request_id)

    for _ in range(3):
        detail = client.get(
            f"/api/receipts/{request_id}",
            headers=owner,
        )

        assert detail.status_code == 200, detail.text
        assert detail.json() == original

        history = client.get(
            "/api/receipts",
            headers=owner,
        )

        assert history.status_code == 200, history.text

    assert len(cardano.registrations) == 1
    assert cardano.persisted == original
    assert snapshot(request_id) == before
    assert recovery_record(request_id) == recovery_before
