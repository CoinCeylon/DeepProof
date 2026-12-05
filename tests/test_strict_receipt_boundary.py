from copy import deepcopy
from unittest.mock import Mock

import pytest

from test_cardano_receipt_trigger_support import (
    make_envelope,
    REQUEST_ID,
)

from shared.receipt_commitment import (
    compute_receipt_commitment,
)

from decisions.receipt_trigger import (
    trigger_receipt_after_commit,
)


@pytest.fixture
def receipt_context(monkeypatch):

    envelope = make_envelope()

    portable = envelope["receipt"]

    finalisation = {
        "requestId": REQUEST_ID,
        "requestHash": portable["requestHash"],
        "outcome": portable["outcome"],
        "policyVersion": portable["policyVersion"],
        "reasonCode": portable["reasonCode"],
        "finalisedAt": portable["createdAt"],
        "isFinal": True,
    }

    monkeypatch.setattr(
        "decisions.receipt_trigger.get_finalisation_record",
        lambda request_id: finalisation,
    )

    return envelope, finalisation


def trigger(envelope):

    service = Mock()

    service.create_receipt_for_request.return_value = (
        envelope
    )

    return trigger_receipt_after_commit(
        request_id=REQUEST_ID,
        receipt_service=service,
    )


@pytest.mark.parametrize(
    "status",
    [
        "PENDING",
        "CONFIRMED",
        "FAILED",
        "UNAVAILABLE",
    ],
)
def test_preserves_registration_status(
    receipt_context,
    status,
):

    envelope, finalisation = receipt_context

    envelope["cardano"]["status"] = status

    result = trigger(envelope)

    assert result["status"] == "TRIGGERED"

    assert (
        result["receiptResult"]["cardano"]["status"]
        == status
    )


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        {},
        [],
        {"requestId": REQUEST_ID},
        {"receipt": None},
    ],
)
def test_rejects_incomplete_envelope(
    receipt_context,
    invalid,
):

    result = trigger(invalid)

    assert result["status"] == (
        "INVALID_SERVICE_RESPONSE"
    )

    assert result["retryable"] is None


def test_rejects_invalid_commitment(
    receipt_context,
):

    envelope, finalisation = receipt_context

    envelope["cardano"]["commitment"] = "d" * 64

    result = trigger(envelope)

    assert result["status"] == (
        "INVALID_SERVICE_RESPONSE"
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestHash", "b" * 64),
        ("policyVersion", 2),
        ("reasonCode", "THRESHOLD_NOT_MET"),
        ("createdAt", "2026-11-26T12:11:00Z"),
    ],
)
def test_rejects_finalisation_binding_mismatch(
    receipt_context,
    field,
    value,
):

    envelope, finalisation = receipt_context

    original = deepcopy(finalisation)

    envelope["receipt"][field] = value

    envelope["cardano"]["commitment"] = (
        compute_receipt_commitment(
            envelope["receipt"],
            envelope["salt"],
        )
    )

    result = trigger(envelope)

    assert result["status"] == (
        "INVALID_SERVICE_RESPONSE"
    )

    assert finalisation == original
