"""Additional evidence security regression contracts."""

import pytest

from pydantic import ValidationError

from app.request_evidence_models import RequestEvidenceResponse
from app import request_evidence_api

from tests.test_request_evidence_http import (
    evidence_http,
    endpoint,
    creation_http_runtime,
    authoritative_http_runtime,
    authoritative_policy_runtime,
    authoritative_request_runtime,
)


def pending():
    return {
        "requestId": "req_123",
        "digitalSignature": "PENDING",
        "requestIntegrity": "VERIFIED",
        "deviceTrustAtSigning": "PENDING",
        "deviceTrustAtAcceptance": "PENDING",
        "currentDeviceTrust": "PENDING",
        "midnightDirect": "NOT_REQUIRED",
        "midnightCorroboration": "PENDING",
        "proofVerificationMode": None,
        "receiptAvailability": "PENDING",
        "receiptId": None,
        "cardanoRegistration": "PENDING",
        "cardanoNetwork": None,
        "cardanoTransactionHash": None,
    }


def test_strict_response_has_exact_fields():
    data = pending()
    result = RequestEvidenceResponse.model_validate(data)
    assert result.model_dump() == data


@pytest.mark.parametrize("field", list(pending()))
def test_missing_response_field_rejected(field):
    data = pending()
    del data[field]

    with pytest.raises(ValidationError):
        RequestEvidenceResponse.model_validate(data)


@pytest.mark.parametrize(
    "changes",
    [
        {"privateKey": "unexpected"},
        {"signedPayload": {}},
        {"digitalSignature": "UNKNOWN"},
        {"requestIntegrity": True},
        {"midnightDirect": "VERIFIED"},
        {"receiptId": "rcpt_unexpected"},
        {"cardanoNetwork": "mainnet"},
        {"cardanoRegistration": "CONFIRMED"},
        {"receiptAvailability": "AVAILABLE"},
        {"proofVerificationMode": " invalid "},
        {"requestId": "invalid\nvalue"},
        {"cardanoTransactionHash": "a" * 64},
    ],
)
def test_invalid_response_rejected(changes):
    data = pending()
    data.update(changes)

    with pytest.raises(ValidationError):
        RequestEvidenceResponse.model_validate(data)


@pytest.mark.parametrize(
    "status",
    ["PENDING", "FAILED", "UNAVAILABLE", "CONFIRMED"],
)
def test_valid_cardano_statuses(status):
    data = pending()
    data.update(
        receiptAvailability="AVAILABLE",
        receiptId="rcpt_test",
        cardanoNetwork="preprod",
        cardanoRegistration=status,
        cardanoTransactionHash=(
            "a" * 64 if status == "CONFIRMED" else None
        ),
    )

    assert (
        RequestEvidenceResponse.model_validate(data)
        .cardanoRegistration == status
    )


def test_confirmed_without_transaction_rejected():
    data = pending()
    data.update(
        receiptAvailability="AVAILABLE",
        receiptId="rcpt_test",
        cardanoNetwork="preprod",
        cardanoRegistration="CONFIRMED",
    )

    with pytest.raises(ValidationError):
        RequestEvidenceResponse.model_validate(data)


def test_unauthenticated_response_no_store(evidence_http):
    _, _, client, _, request_id = evidence_http
    response = client.get(endpoint(request_id))

    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"


def test_validation_failure_no_store(evidence_http):
    _, _, client, headers, _ = evidence_http

    response = client.get(
        endpoint("invalid-request-id"),
        headers=headers,
    )

    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "changes",
    [
        {"privateKey": "MUST_NOT_BE_EXPOSED"},
        {"requestId": "req_wrong"},
        {"digitalSignature": "INVALID"},
    ],
)
def test_invalid_service_response_fails_closed(
    evidence_http,
    monkeypatch,
    changes,
):
    _, _, client, headers, request_id = evidence_http

    async def invalid_evidence(**kwargs):
        result = pending()
        result["requestId"] = request_id
        result.update(changes)
        return result

    monkeypatch.setattr(
        request_evidence_api,
        "build_request_evidence",
        invalid_evidence,
    )

    response = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"
    assert "MUST_NOT_BE_EXPOSED" not in response.text
    assert "privateKey" not in response.text


@pytest.mark.parametrize(
    "character",
    [chr(value) for value in range(32)] + [chr(127)],
)
@pytest.mark.parametrize(
    "field",
    ["requestId", "receiptId", "proofVerificationMode"],
)
def test_evidence_metadata_rejects_control_characters(
    character,
    field,
):
    data = pending()

    if field == "receiptId":
        data.update(
            receiptAvailability="AVAILABLE",
            cardanoRegistration="PENDING",
            cardanoNetwork="preprod",
            receiptId="rcpt_test",
        )

    data[field] = "invalid" + character + "value"

    with pytest.raises(ValidationError):
        RequestEvidenceResponse.model_validate(data)


def test_literal_backslash_is_not_a_newline():
    data = pending()
    data["requestId"] = "invalid" + chr(92) + "nvalue"

    assert "\n" not in data["requestId"]
    assert chr(92) in data["requestId"]
