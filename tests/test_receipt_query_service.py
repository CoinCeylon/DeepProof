"""Receipt query isolation and finalisation-binding tests."""

from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app import receipt_query_service as service


REQUEST_ID = "req_11111111-1111-4111-8111-111111111111"
RECEIPT_ID = "rcpt_22222222-2222-4222-8222-222222222222"

FINALISATION = {
    "requestId": REQUEST_ID,
    "requestHash": "a" * 64,
    "outcome": "DIRECTLY_AUTHORISED",
    "reasonCode": "SENDER_CONFIRMED",
    "policyVersion": 1,
    "isFinal": True,
    "finalisedAt": "2026-12-09T12:00:00Z",
}

ENVELOPE = {
    "receipt": {
        "receiptId": RECEIPT_ID,
        "requestId": REQUEST_ID,
        "requestHash": "a" * 64,
        "outcome": "DIRECTLY_AUTHORISED",
        "reasonCode": "SENDER_CONFIRMED",
        "policyVersion": 1,
        "createdAt": "2026-12-09T12:00:00Z",
    },
    "cardano": {"status": "CONFIRMED"},
}


@pytest.fixture
def boundary(monkeypatch):
    state = SimpleNamespace(
        active=False,
        calls=0,
        authorised=True,
        finalisation=deepcopy(FINALISATION),
    )

    @contextmanager
    def transaction(dependencies):
        assert not state.active
        state.active = True
        try:
            yield object()
        finally:
            state.active = False

    def load(**kwargs):
        assert state.active

        if not state.authorised:
            raise service.ReceiptAccessError("Denied")

        return deepcopy(state.finalisation)

    def lookup(request_id):
        assert not state.active
        assert request_id == REQUEST_ID
        state.calls += 1
        return deepcopy(ENVELOPE)

    monkeypatch.setattr(
        service, "query_transaction", transaction
    )
    monkeypatch.setattr(
        service, "load_receipt_finalisation", load
    )
    monkeypatch.setattr(
        service,
        "validate_receipt_envelope",
        lambda envelope, **kwargs: envelope,
    )

    monkeypatch.setattr(
        service,
        "require_persisted_evidence",
        lambda envelope, connection: None,
    )

    monkeypatch.setattr(
        service,
        "require_receipt_account",
        lambda identity, dependencies, connection: None,
    )

    return state, lookup


def retrieve(lookup):
    return service.retrieve_owned_receipt(
        identity=object(),
        request_id=REQUEST_ID,
        dependencies=SimpleNamespace(
            query_dependencies=object()
        ),
        receipt_lookup=lookup,
    )


def test_original_envelope_returned(boundary):
    state, lookup = boundary
    assert retrieve(lookup) == ENVELOPE
    assert state.calls == 1
    assert not state.active


def test_denied_before_external_lookup(boundary):
    state, lookup = boundary
    state.authorised = False

    with pytest.raises(service.ReceiptAccessError):
        retrieve(lookup)

    assert state.calls == 0


def test_revoked_during_external_lookup(boundary):
    state, lookup = boundary

    def revoked(request_id):
        result = lookup(request_id)
        state.authorised = False
        return result

    with pytest.raises(service.ReceiptAccessError):
        retrieve(revoked)


def test_changed_finalisation_rejected(boundary):
    state, lookup = boundary

    def changed(request_id):
        result = lookup(request_id)
        state.finalisation["policyVersion"] = 2
        return result

    with pytest.raises(service.ReceiptUnavailableError):
        retrieve(changed)


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "different"),
        ("requestHash", "b" * 64),
        ("outcome", "REJECTED"),
        ("reasonCode", "SENDER_REJECTED"),
        ("policyVersion", 2),
        ("createdAt", "2026-12-09T12:01:00Z"),
    ],
)
def test_conflicting_receipt_rejected(boundary, field, value):
    state, lookup = boundary

    def conflicting(request_id):
        result = lookup(request_id)
        result["receipt"][field] = value
        return result

    with pytest.raises(service.ReceiptUnavailableError):
        retrieve(conflicting)


def test_missing_receipt_not_fabricated(boundary):
    with pytest.raises(service.ReceiptUnavailableError):
        retrieve(lambda request_id: None)


def test_external_failure_not_success(boundary):
    def failed(request_id):
        raise OSError("Service unavailable")

    with pytest.raises(service.ReceiptUnavailableError):
        retrieve(failed)


def list_receipts(lookup):
    return service.list_owned_receipts(
        identity=object(),
        dependencies=SimpleNamespace(
            query_dependencies=object()
        ),
        receipt_lookup=lookup,
    )


def test_history_contains_original_outcome(boundary, monkeypatch):
    state, lookup = boundary

    monkeypatch.setattr(
        service,
        "list_owned_receipt_finalisations",
        lambda **kwargs: [deepcopy(FINALISATION)],
    )

    result = list_receipts(lookup)["receipts"][0]

    assert result["outcome"] == FINALISATION["outcome"]
    assert result["receiptId"] == RECEIPT_ID
    assert result["receiptAvailable"] is True
    assert result["cardanoStatus"] == "CONFIRMED"
    assert "receipt" not in result
    assert "evidence" not in result


def test_missing_receipt_preserves_outcome(boundary, monkeypatch):
    monkeypatch.setattr(
        service,
        "list_owned_receipt_finalisations",
        lambda **kwargs: [deepcopy(FINALISATION)],
    )

    result = list_receipts(
        lambda request_id: None
    )["receipts"][0]

    assert result["outcome"] == FINALISATION["outcome"]
    assert result["receiptId"] is None
    assert result["receiptAvailable"] is False
    assert result["cardanoStatus"] == "UNAVAILABLE"


def test_empty_history_does_not_contact_cardano(monkeypatch):
    monkeypatch.setattr(
        service,
        "list_owned_receipt_finalisations",
        lambda **kwargs: [],
    )

    def unexpected(request_id):
        pytest.fail("Unexpected Cardano lookup")

    assert list_receipts(unexpected) == {"receipts": []}


def test_history_reauthorisation_required(boundary, monkeypatch):
    state, lookup = boundary

    def records(**kwargs):
        if state.calls:
            raise service.ReceiptAccessError("Revoked")

        return [deepcopy(FINALISATION)]

    monkeypatch.setattr(
        service,
        "list_owned_receipt_finalisations",
        records,
    )

    with pytest.raises(service.ReceiptAccessError):
        list_receipts(lookup)


def test_history_change_rejected(boundary, monkeypatch):
    state, lookup = boundary

    def records(**kwargs):
        if state.calls:
            return []

        return [deepcopy(FINALISATION)]

    monkeypatch.setattr(
        service,
        "list_owned_receipt_finalisations",
        records,
    )

    with pytest.raises(service.ReceiptUnavailableError):
        list_receipts(lookup)
