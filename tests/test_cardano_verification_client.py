"""
DeepProof - Cardano HTTP Client Tests

Owner: Person 2

Uses simulated HTTP responses.
No live Cardano service is required.
"""

import asyncio
import json

import httpx
import pytest

from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
)

from request_management.app.services.cardano_verification_client import (
    CardanoVerificationClient,
    CardanoServiceUnavailable,
    CardanoServiceHTTPError,
    CardanoServiceInvalidResponse,
)


# --------------------------------------------------
# 1. Sample receipt fixture
# --------------------------------------------------

@pytest.fixture
def receipt_envelope():
    return ReceiptEnvelope.model_validate({
        "receipt": {
            "version": 1,
            "receiptId": (
                "rcpt_550e8400-e29b-41d4-a716-446655440002"
            ),
            "requestId": (
                "req_550e8400-e29b-41d4-a716-446655440000"
            ),
            "requestHash": "a" * 64,
            "outcome": "UNVERIFIED",
            "policyVersion": 1,
            "reasonCode": "NO_CORROBORATION",
            "evidence": [],
            "createdAt": "2026-11-24T12:10:00Z",
        },
        "salt": "c" * 64,
        "cardano": {
            "network": "preprod",
            "metadataLabel": 2026,
            "commitment": "d" * 64,
            "txHash": "e" * 64,
            "status": "CONFIRMED",
        },
    })


# --------------------------------------------------
# 2. Sample Cardano response
# --------------------------------------------------

@pytest.fixture
def cardano_response():
    return {
        "cardanoCommitmentValid": True,
        "status": "VALID",
        "network": "preprod",
        "metadataLabel": 2026,
        "txHash": "e" * 64,
        "computedCommitment": "d" * 64,
        "onChainCommitment": "d" * 64,
        "errorCode": None,
    }


# --------------------------------------------------
# 3. Successful HTTP communication
# --------------------------------------------------

def test_successful_cardano_request(
    receipt_envelope,
    cardano_response,
):
    def handler(request):
        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    result = asyncio.run(
        client.verify_commitment(receipt_envelope)
    )

    assert result.model_dump(mode="json") == cardano_response


def test_correct_http_method_and_endpoint(
    receipt_envelope,
    cardano_response,
):
    def handler(request):
        assert request.method == "POST"

        assert request.url.path == (
            "/api/cardano/verify-commitment"
        )

        assert request.headers[
            "content-type"
        ].startswith("application/json")

        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    asyncio.run(
        client.verify_commitment(receipt_envelope)
    )


def test_complete_receipt_envelope_sent(
    receipt_envelope,
    cardano_response,
):
    def handler(request):
        received_payload = json.loads(request.content)

        expected_payload = receipt_envelope.model_dump(
            mode="json"
        )

        assert received_payload == expected_payload

        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    asyncio.run(
        client.verify_commitment(receipt_envelope)
    )


def test_configurable_base_url(
    receipt_envelope,
    cardano_response,
):
    def handler(request):
        assert request.url.host == "cardano.test"

        assert request.url.port == 4000

        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        base_url="https://cardano.test:4000/",
        transport=httpx.MockTransport(handler),
    )

    asyncio.run(
        client.verify_commitment(receipt_envelope)
    )


# --------------------------------------------------
# 4. Communication failure tests
# --------------------------------------------------

def test_cardano_service_timeout(receipt_envelope):
    def handler(request):
        raise httpx.ReadTimeout(
            "Simulated timeout",
            request=request,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceUnavailable):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )


def test_cardano_connection_failure(receipt_envelope):
    def handler(request):
        raise httpx.ConnectError(
            "Simulated connection failure",
            request=request,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceUnavailable):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )


@pytest.mark.parametrize(
    "status_code",
    [302, 400, 401, 403, 404, 429, 500, 503],
)
def test_cardano_http_errors(
    receipt_envelope,
    status_code,
):
    def handler(request):
        return httpx.Response(
            status_code,
            json={"error": "Simulated error"},
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceHTTPError):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )


# --------------------------------------------------
# 5. Invalid response tests
# --------------------------------------------------

def test_cardano_invalid_json(receipt_envelope):
    def handler(request):
        return httpx.Response(
            200,
            text="Not valid JSON",
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceInvalidResponse):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )


@pytest.mark.parametrize(
    "invalid_response",
    [
        [],
        "invalid",
        123,
        True,
        None,
    ],
)
def test_cardano_non_object_response(
    receipt_envelope,
    invalid_response,
):
    def handler(request):
        return httpx.Response(
            200,
            content=json.dumps(invalid_response),
            headers={
                "Content-Type": "application/json",
            },
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceInvalidResponse):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )

# --------------------------------------------------
# 6. Detailed response validation tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "cardanoCommitmentValid",
        "status",
        "network",
        "metadataLabel",
        "txHash",
        "computedCommitment",
        "onChainCommitment",
        "errorCode",
    ],
)
def test_cardano_missing_response_field(
    receipt_envelope,
    cardano_response,
    field,
):
    del cardano_response[field]

    def handler(request):
        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceInvalidResponse):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )


@pytest.mark.parametrize(
    "field, value",
    [
        ("network", "mainnet"),
        ("metadataLabel", 9999),
        ("status", "UNKNOWN"),
        ("cardanoCommitmentValid", "true"),
        ("txHash", "invalid-hash"),
        ("computedCommitment", "invalid-hash"),
        ("onChainCommitment", "invalid-hash"),
    ],
)
def test_cardano_invalid_response_field(
    receipt_envelope,
    cardano_response,
    field,
    value,
):
    cardano_response[field] = value

    def handler(request):
        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceInvalidResponse):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )


def test_cardano_response_transaction_mismatch(
    receipt_envelope,
    cardano_response,
):
    cardano_response["txHash"] = "f" * 64

    def handler(request):
        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceInvalidResponse):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )

def test_cardano_response_inconsistent_status(
    receipt_envelope,
    cardano_response,
):
    cardano_response["status"] = "INVALID"

    def handler(request):
        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceInvalidResponse):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )


def test_cardano_response_commitment_mismatch(
    receipt_envelope,
    cardano_response,
):
    cardano_response["onChainCommitment"] = "f" * 64

    def handler(request):
        return httpx.Response(
            200,
            json=cardano_response,
        )

    client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(CardanoServiceInvalidResponse):
        asyncio.run(
            client.verify_commitment(receipt_envelope)
        )


# Authentication configuration for mocked Cardano service tests.
@pytest.fixture(autouse=True)
def configure_mock_cardano_authentication(monkeypatch):
    monkeypatch.setenv(
        "DEEPPROOF_CARDANO_SERVICE_TOKEN",
        "DeepProof_Mock_Test_Token_0123456789",
    )


@pytest.mark.parametrize("url", ["http://remote.example", "https://user:password@remote.example", "ftp://localhost"])
def test_unsafe_cardano_url_refused(url):
    with pytest.raises(ValueError, match="Unsafe Cardano service URL"):
        CardanoVerificationClient(base_url=url)


def test_missing_cardano_token_fails_before_transport(monkeypatch, receipt_envelope):
    monkeypatch.delenv("DEEPPROOF_CARDANO_SERVICE_TOKEN", raising=False)
    def handler(request):
        pytest.fail("Transport must not be called")
    client = CardanoVerificationClient(transport=httpx.MockTransport(handler))
    with pytest.raises(CardanoServiceUnavailable):
        asyncio.run(client.verify_commitment(receipt_envelope))


def test_cardano_bearer_header(receipt_envelope, cardano_response):
    def handler(request):
        assert request.headers["Authorization"] == "Bearer DeepProof_Mock_Test_Token_0123456789"
        return httpx.Response(200, json=cardano_response)
    asyncio.run(CardanoVerificationClient(transport=httpx.MockTransport(handler)).verify_commitment(receipt_envelope))
