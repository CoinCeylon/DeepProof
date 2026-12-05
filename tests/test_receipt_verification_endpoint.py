"""
DeepProof - Receipt Verification Endpoint Tests

Owner: Person 2
Reference: Receipt Verification Implementation Plan v3

Tests the combined FastAPI verification endpoint
using simulated verification dependencies.
"""

from copy import deepcopy

import pytest

from fastapi.testclient import TestClient

from request_management.app.main import app

from request_management.app.models.receipt_verification import (
    CardanoVerificationResult,
    ReceiptVerificationResult,
)

from request_management.app.routers.receipt_verification import (
    get_receipt_verification_service,
)


# --------------------------------------------------
# 1. Sample receipt fixture
# --------------------------------------------------

@pytest.fixture
def receipt_payload():

    return {
        "receipt": {
            "version": 1,
            "receiptId": (
                "rcpt_550e8400-e29b-41d4-a716-446655440002"
            ),
            "requestId": (
                "req_550e8400-e29b-41d4-a716-446655440000"
            ),
            "requestHash": "a" * 64,
            "outcome": "DIRECTLY_AUTHORISED",
            "policyVersion": 1,
            "reasonCode": "SENDER_CONFIRMED",
            "evidence": [
                {
                    "signedPayload": {
                        "version": 1,
                        "requestId": (
                            "req_550e8400-e29b-41d4-a716-446655440000"
                        ),
                        "requestHash": "a" * 64,
                        "requesterId": "alex",
                        "expectedSenderId": "mum",
                        "deviceId": "device_mum",
                        "decision": "CONFIRMED",
                        "challengeId": (
                            "ch_550e8400-e29b-41d4-a716-446655440001"
                        ),
                        "challengeCommitment": "b" * 64,
                        "policyVersion": 1,
                        "expiresAt": "2026-11-24T12:10:00Z",
                        "signedAt": "2026-11-24T12:03:00Z",
                    },
                    "signature": "dGVzdA==",
                    "receivedAt": "2026-11-24T12:03:00Z",
                    "acceptedAt": "2026-11-24T12:03:01Z",
                    "policyDecisionId": "policy_decision_test_001",
                }
            ],
            "createdAt": "2026-11-24T12:03:01Z",
        },
        "salt": "c" * 64,
        "cardano": {
            "network": "preprod",
            "metadataLabel": 2026,
            "commitment": "d" * 64,
            "txHash": "e" * 64,
            "status": "CONFIRMED",
        },
    }


# --------------------------------------------------
# 2. Sample verification response
# --------------------------------------------------

@pytest.fixture
def verification_response():

    return {
        "signatureValid": True,
        "requestBindingValid": True,
        "validWhenSigned": True,
        "historicalAcceptanceValid": True,
        "outcomeConsistencyValid": True,
        "trustedNow": True,
        "cardanoCommitmentValid": True,
        "cardanoVerification": {
            "cardanoCommitmentValid": True,
            "status": "VALID",
            "network": "preprod",
            "metadataLabel": 2026,
            "txHash": "e" * 64,
            "computedCommitment": "d" * 64,
            "onChainCommitment": "d" * 64,
            "errorCode": None,
        },
    }


# --------------------------------------------------
# 3. Mock verification service
# --------------------------------------------------

class MockReceiptVerificationService:

    def __init__(self, response):

        self.response = response
        self.calls = 0
        self.received_envelope = None

    async def verify_receipt(self, envelope):

        self.calls += 1
        self.received_envelope = envelope

        return ReceiptVerificationResult.model_validate(
            self.response
        )


# --------------------------------------------------
# 4. FastAPI test client
# --------------------------------------------------

@pytest.fixture
def api_client(verification_response):

    mock_service = MockReceiptVerificationService(
        verification_response
    )

    previous_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[
        get_receipt_verification_service
    ] = lambda: mock_service

    try:

        with TestClient(app) as client:

            yield client, mock_service

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )

# --------------------------------------------------
# 5. Successful endpoint tests
# --------------------------------------------------

def test_endpoint_health_check(api_client):

    client, mock_service = api_client

    response = client.get("/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok",
        "service": "deepProof-receipt-verification",
    }


def test_endpoint_successful_verification(
    api_client,
    receipt_payload,
    verification_response,
):

    client, mock_service = api_client

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    assert response.json() == verification_response

    assert mock_service.calls == 1


def test_endpoint_complete_envelope_forwarded(
    api_client,
    receipt_payload,
):

    client, mock_service = api_client

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    assert (
        mock_service.received_envelope.model_dump(
            mode="json"
        )
        == receipt_payload
    )


def test_endpoint_response_contains_all_checks(
    api_client,
    receipt_payload,
):

    client, mock_service = api_client

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    assert set(response.json().keys()) == {
        "signatureValid",
        "requestBindingValid",
        "validWhenSigned",
        "historicalAcceptanceValid",
        "outcomeConsistencyValid",
        "trustedNow",
        "cardanoCommitmentValid",
        "cardanoVerification",
    }


def test_endpoint_openapi_registration(api_client):

    client, mock_service = api_client

    response = client.get("/openapi.json")

    assert response.status_code == 200

    specification = response.json()

    assert "/api/receipts/verify" in specification["paths"]

    assert "post" in specification["paths"][
        "/api/receipts/verify"
    ]

    assert "ReceiptEnvelope" in specification[
        "components"
    ]["schemas"]

    assert "ReceiptVerificationResult" in specification[
        "components"
    ]["schemas"]

# --------------------------------------------------
# 6. Invalid request tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "receipt",
        "salt",
        "cardano",
    ],
)
def test_endpoint_missing_required_field(
    api_client,
    receipt_payload,
    field,
):

    client, mock_service = api_client

    del receipt_payload[field]

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 422

    assert mock_service.calls == 0


@pytest.mark.parametrize(
    "field, value",
    [
        ("version", 2),
        ("requestId", "invalid-request-id"),
        ("receiptId", "invalid-receipt-id"),
        ("requestHash", "invalid-hash"),
        ("outcome", "UNKNOWN"),
        ("createdAt", "invalid-timestamp"),
    ],
)
def test_endpoint_invalid_receipt_field(
    api_client,
    receipt_payload,
    field,
    value,
):

    client, mock_service = api_client

    receipt_payload["receipt"][field] = value

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 422

    assert mock_service.calls == 0


def test_endpoint_invalid_json(api_client):

    client, mock_service = api_client

    response = client.post(
        "/api/receipts/verify",
        content="not-valid-json",
        headers={
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 422

    assert mock_service.calls == 0


def test_endpoint_missing_request_body(api_client):

    client, mock_service = api_client

    response = client.post(
        "/api/receipts/verify"
    )

    assert response.status_code == 422

    assert mock_service.calls == 0

# --------------------------------------------------
# 7. Empty evidence endpoint tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "outcome",
    [
        "DIRECTLY_AUTHORISED",
        "REJECTED",
        "CORROBORATED_NOT_AUTHORISED",
    ],
)
def test_endpoint_rejects_invalid_empty_evidence(
    api_client,
    receipt_payload,
    outcome,
):

    client, mock_service = api_client

    receipt_payload["receipt"]["outcome"] = outcome

    receipt_payload["receipt"]["evidence"] = []

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 400

    assert response.json()["detail"]["code"] == (
        "INVALID_RECEIPT_EVIDENCE"
    )

    assert mock_service.calls == 0


def test_endpoint_accepts_unverified_empty_evidence(
    api_client,
    receipt_payload,
):

    client, mock_service = api_client

    receipt_payload["receipt"]["outcome"] = "UNVERIFIED"

    receipt_payload["receipt"]["evidence"] = []

    mock_service.response["signatureValid"] = None

    mock_service.response["validWhenSigned"] = None

    mock_service.response["trustedNow"] = None

    mock_service.response["historicalAcceptanceValid"] = None

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["signatureValid"] is None

    assert result["validWhenSigned"] is None

    assert result["trustedNow"] is None

    assert result["requestBindingValid"] is True

    assert result["cardanoCommitmentValid"] is True

    assert result["historicalAcceptanceValid"] is None

    assert result["outcomeConsistencyValid"] is True

    assert mock_service.calls == 1

# --------------------------------------------------
# 8. Independent verification response tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "signatureValid",
        "requestBindingValid",
        "validWhenSigned",
        "trustedNow",
    ],
)
def test_endpoint_failed_verification_check(
    api_client,
    receipt_payload,
    field,
):

    client, mock_service = api_client

    mock_service.response[field] = False

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    assert response.json()[field] is False

    assert response.json()[
        "cardanoCommitmentValid"
    ] is True


@pytest.mark.parametrize(
    "field",
    [
        "signatureValid",
        "requestBindingValid",
        "validWhenSigned",
        "trustedNow",
    ],
)
def test_endpoint_nullable_verification_check(
    api_client,
    receipt_payload,
    field,
):

    client, mock_service = api_client

    mock_service.response[field] = None

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    assert response.json()[field] is None


def test_endpoint_cardano_unavailable(
    api_client,
    receipt_payload,
):

    client, mock_service = api_client

    mock_service.response[
        "cardanoCommitmentValid"
    ] = None

    mock_service.response["cardanoVerification"].update({
        "cardanoCommitmentValid": None,
        "status": "UNAVAILABLE",
        "computedCommitment": None,
        "onChainCommitment": None,
        "errorCode": "CARDANO_SERVICE_UNAVAILABLE",
    })

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["signatureValid"] is True

    assert result["requestBindingValid"] is True

    assert result["cardanoCommitmentValid"] is None

    assert result["cardanoVerification"]["status"] == (
        "UNAVAILABLE"
    )


def test_endpoint_cardano_invalid(
    api_client,
    receipt_payload,
):

    client, mock_service = api_client

    mock_service.response[
        "cardanoCommitmentValid"
    ] = False

    mock_service.response["cardanoVerification"].update({
        "cardanoCommitmentValid": False,
        "status": "INVALID",
        "onChainCommitment": "f" * 64,
        "errorCode": "COMMITMENT_MISMATCH",
    })

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["cardanoCommitmentValid"] is False

    assert result["cardanoVerification"]["status"] == (
        "INVALID"
    )

    assert result["signatureValid"] is True


# --------------------------------------------------
# 9. Connected verification workflow tests
# --------------------------------------------------

import json
import httpx

from request_management.app.services.receipt_verification_service import (
    ReceiptVerificationService,
)

from request_management.app.services.cardano_verification_client import (
    CardanoVerificationClient,
)


class WorkflowVerificationDependencies:

    def __init__(
        self,
        receipt_binding=True,
        signature=True,
        evidence_binding=True,
        historical_trust=True,
        historical_acceptance=True,
        outcome_consistency=True,
        current_trust=True,
    ):

        self.receipt_binding = receipt_binding
        self.signature = signature
        self.evidence_binding = evidence_binding
        self.historical_trust = historical_trust
        self.historical_acceptance = historical_acceptance
        self.outcome_consistency = outcome_consistency
        self.current_trust = current_trust

    async def verify_receipt_request_binding(
        self,
        envelope,
    ):
        return self.receipt_binding

    async def verify_signature(
        self,
        envelope,
        evidence,
    ):
        return self.signature

    async def verify_evidence_request_binding(
        self,
        envelope,
        evidence,
    ):
        return self.evidence_binding

    async def verify_historical_device_trust(
        self,
        envelope,
        evidence,
    ):
        return self.historical_trust

    async def verify_historical_acceptance(
        self,
        envelope,
        evidence,
    ):
        return self.historical_acceptance

    async def verify_outcome_consistency(
        self,
        envelope,
    ):
        return self.outcome_consistency

    async def verify_current_device_trust(
        self,
        envelope,
        evidence,
    ):
        return self.current_trust

# --------------------------------------------------
# 9.1 Connected workflow fixture
# --------------------------------------------------

@pytest.fixture
def workflow_client(verification_response):

    dependencies = WorkflowVerificationDependencies()

    cardano_response = deepcopy(
        verification_response["cardanoVerification"]
    )

    captured_requests = []

    def handler(request):

        captured_requests.append({
            "method": request.method,
            "path": request.url.path,
            "body": json.loads(request.content),
        })

        return httpx.Response(
            200,
            json=cardano_response,
        )

    cardano_client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=cardano_client,
    )

    previous_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[
        get_receipt_verification_service
    ] = lambda: service

    try:

        with TestClient(app) as client:

            yield (
                client,
                dependencies,
                cardano_response,
                captured_requests,
            )

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )

# --------------------------------------------------
# 9.2 Successful connected verification
# --------------------------------------------------

def test_workflow_all_checks_pass(
    workflow_client,
    receipt_payload,
    verification_response,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    assert response.json() == verification_response

    assert len(requests) == 1


def test_workflow_complete_receipt_forwarded(
    workflow_client,
    receipt_payload,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    assert len(requests) == 1

    assert requests[0]["method"] == "POST"

    assert requests[0]["path"] == (
        "/api/cardano/verify-commitment"
    )

    assert requests[0]["body"] == receipt_payload

# --------------------------------------------------
# 9.3 Independent security verification results
# --------------------------------------------------

@pytest.mark.parametrize(
    "dependency_field, response_field",
    [
        ("signature", "signatureValid"),
        ("receipt_binding", "requestBindingValid"),
        ("evidence_binding", "requestBindingValid"),
        ("historical_trust", "validWhenSigned"),
        ("current_trust", "trustedNow"),
    ],
)
@pytest.mark.parametrize(
    "verification_value",
    [False, None],
)
def test_workflow_independent_security_results(
    workflow_client,
    receipt_payload,
    dependency_field,
    response_field,
    verification_value,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    setattr(
        dependencies,
        dependency_field,
        verification_value,
    )

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    verification_fields = [
        "signatureValid",
        "requestBindingValid",
        "validWhenSigned",
        "trustedNow",
        "cardanoCommitmentValid",
    ]

    for field in verification_fields:

        expected = (
            verification_value
            if field == response_field
            else True
        )

        assert result[field] is expected

    assert result["cardanoVerification"]["status"] == (
        "VALID"
    )

    assert len(requests) == 1

# --------------------------------------------------
# 9.4 Empty evidence connected workflow
# --------------------------------------------------

@pytest.mark.parametrize(
    "receipt_binding",
    [True, False, None],
)
def test_workflow_empty_evidence(
    workflow_client,
    receipt_payload,
    receipt_binding,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    receipt_payload["receipt"]["outcome"] = "UNVERIFIED"

    receipt_payload["receipt"]["evidence"] = []

    dependencies.receipt_binding = receipt_binding

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["signatureValid"] is None

    assert result["validWhenSigned"] is None

    assert result["trustedNow"] is None

    assert result["requestBindingValid"] is receipt_binding

    assert result["cardanoCommitmentValid"] is True

    assert len(requests) == 1


@pytest.mark.parametrize(
    "outcome",
    [
        "DIRECTLY_AUTHORISED",
        "REJECTED",
        "CORROBORATED_NOT_AUTHORISED",
    ],
)
def test_workflow_invalid_empty_evidence(
    workflow_client,
    receipt_payload,
    outcome,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    receipt_payload["receipt"]["outcome"] = outcome

    receipt_payload["receipt"]["evidence"] = []

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 400

    assert response.json()["detail"]["code"] == (
        "INVALID_RECEIPT_EVIDENCE"
    )

    assert len(requests) == 0

# --------------------------------------------------
# 9.5 Cardano status connected workflow
# --------------------------------------------------

@pytest.mark.parametrize(
    "status, validity",
    [
        ("VALID", True),
        ("INVALID", False),
        ("PENDING", None),
        ("MISSING", None),
        ("UNAVAILABLE", None),
    ],
)
def test_workflow_cardano_status(
    workflow_client,
    receipt_payload,
    status,
    validity,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    cardano["status"] = status

    cardano["cardanoCommitmentValid"] = validity

    if status == "INVALID":

        cardano["onChainCommitment"] = "f" * 64

    if status == "MISSING":

        receipt_payload["cardano"]["txHash"] = None

        cardano["txHash"] = None

    if status in ("PENDING", "MISSING", "UNAVAILABLE"):

        cardano["onChainCommitment"] = None

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["signatureValid"] is True

    assert result["requestBindingValid"] is True

    assert result["validWhenSigned"] is True

    assert result["trustedNow"] is True

    assert result["cardanoCommitmentValid"] is validity

    assert result["cardanoVerification"]["status"] == status

    assert (
        result["cardanoVerification"]["cardanoCommitmentValid"]
        is validity
    )

    assert len(requests) == 1

# --------------------------------------------------
# 10. Connected Cardano failure tests
# --------------------------------------------------

@pytest.fixture
def failure_workflow_client(verification_response):

    dependencies = WorkflowVerificationDependencies()

    cardano_response = deepcopy(
        verification_response["cardanoVerification"]
    )

    failure_settings = {
        "scenario": "connection_error",
    }

    captured_requests = []

    def handler(request):

        captured_requests.append(request)

        scenario = failure_settings["scenario"]

        if scenario == "connection_error":

            raise httpx.ConnectError(
                "Simulated connection failure",
                request=request,
            )

        if scenario == "timeout":

            raise httpx.ReadTimeout(
                "Simulated request timeout",
                request=request,
            )

        if scenario == "http_error":

            return httpx.Response(
                failure_settings["status_code"],
                json={"error": "Simulated HTTP failure"},
            )

        if scenario == "invalid_json":

            return httpx.Response(
                200,
                content=b"not-valid-json",
            )

        if scenario == "non_object":

            return httpx.Response(
                200,
                json=["invalid", "response"],
            )

        response_data = deepcopy(cardano_response)

        if scenario == "missing_field":

            del response_data["status"]

        elif scenario == "inconsistent_status":

            response_data["cardanoCommitmentValid"] = False

        elif scenario == "commitment_mismatch":

            response_data["onChainCommitment"] = "f" * 64

        elif scenario == "transaction_mismatch":

            response_data["txHash"] = "f" * 64

        elif scenario == "invalid_network":

            response_data["network"] = "mainnet"

        else:

            raise AssertionError(
                f"Unknown failure scenario: {scenario}"
            )

        return httpx.Response(
            200,
            json=response_data,
        )

    cardano_client = CardanoVerificationClient(
        transport=httpx.MockTransport(handler),
    )

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=cardano_client,
    )

    previous_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[
        get_receipt_verification_service
    ] = lambda: service

    try:

        with TestClient(app) as client:

            yield (
                client,
                dependencies,
                failure_settings,
                captured_requests,
            )

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )

# --------------------------------------------------
# 10.1 Communication and response failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "scenario, expected_error_code",
    [
        (
            "connection_error",
            "CARDANO_SERVICE_UNAVAILABLE",
        ),
        (
            "timeout",
            "CARDANO_SERVICE_UNAVAILABLE",
        ),
        (
            "invalid_json",
            "CARDANO_INVALID_RESPONSE",
        ),
        (
            "non_object",
            "CARDANO_INVALID_RESPONSE",
        ),
        (
            "missing_field",
            "CARDANO_INVALID_RESPONSE",
        ),
        (
            "inconsistent_status",
            "CARDANO_INVALID_RESPONSE",
        ),
        (
            "commitment_mismatch",
            "CARDANO_INVALID_RESPONSE",
        ),
        (
            "transaction_mismatch",
            "CARDANO_INVALID_RESPONSE",
        ),
        (
            "invalid_network",
            "CARDANO_INVALID_RESPONSE",
        ),
    ],
)
def test_workflow_cardano_failure(
    failure_workflow_client,
    receipt_payload,
    scenario,
    expected_error_code,
):

    client, dependencies, settings, requests = (
        failure_workflow_client
    )

    settings["scenario"] = scenario

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["signatureValid"] is True
    assert result["requestBindingValid"] is True
    assert result["validWhenSigned"] is True
    assert result["trustedNow"] is True

    assert result["cardanoCommitmentValid"] is None

    cardano = result["cardanoVerification"]

    assert cardano["status"] == "UNAVAILABLE"

    assert cardano["cardanoCommitmentValid"] is None

    assert cardano["errorCode"] == expected_error_code

    assert cardano["network"] == "preprod"

    assert cardano["metadataLabel"] == 2026

    assert cardano["txHash"] == (
        receipt_payload["cardano"]["txHash"]
    )

    assert cardano["computedCommitment"] is None

    assert cardano["onChainCommitment"] is None

    assert len(requests) == 1

# --------------------------------------------------
# 10.2 HTTP error response handling
# --------------------------------------------------

@pytest.mark.parametrize(
    "status_code",
    [
        400,
        401,
        403,
        404,
        429,
        500,
        502,
        503,
    ],
)
def test_workflow_cardano_http_error(
    failure_workflow_client,
    receipt_payload,
    status_code,
):

    client, dependencies, settings, requests = (
        failure_workflow_client
    )

    settings["scenario"] = "http_error"

    settings["status_code"] = status_code

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["signatureValid"] is True
    assert result["requestBindingValid"] is True
    assert result["validWhenSigned"] is True
    assert result["trustedNow"] is True

    assert result["cardanoCommitmentValid"] is None

    assert result["cardanoVerification"]["status"] == (
        "UNAVAILABLE"
    )

    assert result["cardanoVerification"]["errorCode"] == (
        "CARDANO_SERVICE_HTTP_ERROR"
    )

    assert len(requests) == 1

# --------------------------------------------------
# 10.3 Simultaneous verification failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "dependency_field, response_field",
    [
        ("signature", "signatureValid"),
        ("receipt_binding", "requestBindingValid"),
        ("evidence_binding", "requestBindingValid"),
        ("historical_trust", "validWhenSigned"),
        ("current_trust", "trustedNow"),
    ],
)
@pytest.mark.parametrize(
    "verification_value",
    [False, None],
)
def test_workflow_simultaneous_failures(
    failure_workflow_client,
    receipt_payload,
    dependency_field,
    response_field,
    verification_value,
):

    client, dependencies, settings, requests = (
        failure_workflow_client
    )

    settings["scenario"] = "connection_error"

    setattr(
        dependencies,
        dependency_field,
        verification_value,
    )

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    security_fields = [
        "signatureValid",
        "requestBindingValid",
        "validWhenSigned",
        "trustedNow",
    ]

    for field in security_fields:

        expected = (
            verification_value
            if field == response_field
            else True
        )

        assert result[field] is expected

    assert result["cardanoCommitmentValid"] is None

    assert result["cardanoVerification"]["status"] == (
        "UNAVAILABLE"
    )

    assert result["cardanoVerification"]["errorCode"] == (
        "CARDANO_SERVICE_UNAVAILABLE"
    )

    assert len(requests) == 1

# --------------------------------------------------
# 11. Critical acceptance scenario tests
# --------------------------------------------------

# --------------------------------------------------
# 11.1 T15 - Historical and current device trust
# --------------------------------------------------

@pytest.mark.parametrize(
    "historical_trust, current_trust",
    [
        (True, True),
        (True, False),
        (True, None),
        (False, True),
        (False, False),
        (False, None),
        (None, True),
        (None, False),
        (None, None),
    ],
)
def test_acceptance_t15_device_trust(
    workflow_client,
    receipt_payload,
    historical_trust,
    current_trust,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    original_receipt = deepcopy(receipt_payload)

    dependencies.historical_trust = historical_trust

    dependencies.current_trust = current_trust

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["validWhenSigned"] is historical_trust

    assert result["trustedNow"] is current_trust

    assert result["signatureValid"] is True

    assert result["requestBindingValid"] is True

    assert result["cardanoCommitmentValid"] is True

    assert len(requests) == 1

    assert requests[0]["body"] == original_receipt

    assert receipt_payload == original_receipt

    assert "outcome" not in result

# --------------------------------------------------
# 11.2 T18 - Receipt preservation
# --------------------------------------------------

@pytest.mark.parametrize(
    "reverse_keys",
    [True, False],
)
@pytest.mark.parametrize(
    "reverse_evidence",
    [True, False],
)
def test_acceptance_t18_receipt_preservation(
    workflow_client,
    receipt_payload,
    reverse_keys,
    reverse_evidence,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    receipt_payload["receipt"]["outcome"] = (
        "CORROBORATED_NOT_AUTHORISED"
    )

    first_evidence = deepcopy(
        receipt_payload["receipt"]["evidence"][0]
    )

    second_evidence = deepcopy(first_evidence)

    first_evidence["signedPayload"].update({
        "deviceId": "device_corroborator_1",
        "corroboratorId": "corroborator_1",
        "decision": "CORROBORATED",
    })

    second_evidence["signedPayload"].update({
        "deviceId": "device_corroborator_2",
        "corroboratorId": "corroborator_2",
        "decision": "CORROBORATED",
    })

    first_evidence["signature"] = "dGVzdDE="

    second_evidence["signature"] = "dGVzdDI="

    evidence_entries = [
        first_evidence,
        second_evidence,
    ]

    if reverse_evidence:

        evidence_entries.reverse()

    if reverse_keys:

        for evidence in evidence_entries:

            evidence["signedPayload"] = dict(
                reversed(
                    list(
                        evidence["signedPayload"].items()
                    )
                )
            )

    receipt_payload["receipt"]["evidence"] = (
        evidence_entries
    )

    original_receipt = deepcopy(receipt_payload)

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    assert len(requests) == 1

    forwarded = requests[0]["body"]

    assert forwarded == original_receipt

    assert forwarded["salt"] == original_receipt["salt"]

    assert forwarded["receipt"]["evidence"] == (
        original_receipt["receipt"]["evidence"]
    )

    for actual, expected in zip(
        forwarded["receipt"]["evidence"],
        original_receipt["receipt"]["evidence"],
    ):

        assert actual["signature"] == (
            expected["signature"]
        )

        assert actual["signedPayload"] == (
            expected["signedPayload"]
        )

    assert receipt_payload == original_receipt

# --------------------------------------------------
# 11.3 T19 - Independent security failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "signature, receipt_binding, evidence_binding, expected_binding",
    [
        (False, True, True, True),
        (True, False, True, False),
        (True, True, False, False),
        (False, False, True, False),
        (False, True, False, False),
        (False, False, False, False),
        (None, True, True, True),
        (True, None, True, None),
        (True, True, None, None),
        (False, None, True, None),
        (None, False, True, False),
        (None, None, None, None),
    ],
)
def test_acceptance_t19_independent_verification(
    workflow_client,
    receipt_payload,
    signature,
    receipt_binding,
    evidence_binding,
    expected_binding,
):

    client, dependencies, cardano, requests = (
        workflow_client
    )

    dependencies.signature = signature

    dependencies.receipt_binding = receipt_binding

    dependencies.evidence_binding = evidence_binding

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["signatureValid"] is signature

    assert result["requestBindingValid"] is (
        expected_binding
    )

    assert result["validWhenSigned"] is True

    assert result["trustedNow"] is True

    assert result["cardanoCommitmentValid"] is True

    assert result["cardanoVerification"]["status"] == (
        "VALID"
    )

    assert (
        result["cardanoVerification"]["computedCommitment"]
        ==
        result["cardanoVerification"]["onChainCommitment"]
    )

    assert "outcome" not in result

    assert len(requests) == 1

# --------------------------------------------------
# 12. Swagger documentation tests
# --------------------------------------------------

from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
)


@pytest.fixture
def verification_operation(api_client):

    client, mock_service = api_client

    response = client.get("/openapi.json")

    assert response.status_code == 200

    return response.json()["paths"][
        "/api/receipts/verify"
    ]["post"]


def test_swagger_request_example_valid(
    verification_operation,
):

    example = verification_operation[
        "requestBody"
    ]["content"]["application/json"]["examples"][
        "sample_receipt"
    ]["value"]

    envelope = ReceiptEnvelope.model_validate(example)

    assert envelope.receipt.createdAt == (
        "2026-11-24T12:03:01Z"
    )

    assert envelope.receipt.version == 1


@pytest.mark.parametrize(
    "example_name",
    [
        "all_checks_pass",
        "device_suspended",
        "invalid_signature",
        "cardano_unavailable",
    ],
)
def test_swagger_response_examples_valid(
    verification_operation,
    example_name,
):

    example = verification_operation[
        "responses"
    ]["200"]["content"]["application/json"][
        "examples"
    ][example_name]["value"]

    result = ReceiptVerificationResult.model_validate(
        example
    )

    assert result.cardanoCommitmentValid is (
        result.cardanoVerification.cardanoCommitmentValid
    )


def test_swagger_documents_http_400(
    verification_operation,
):

    response = verification_operation[
        "responses"
    ]["400"]

    example = response["content"][
        "application/json"
    ]["example"]

    assert example["detail"]["code"] == (
        "INVALID_RECEIPT_EVIDENCE"
    )


def test_swagger_preserves_http_422(
    verification_operation,
):

    assert "422" in verification_operation["responses"]


def test_swagger_matching_commitments(
    verification_operation,
):

    examples = verification_operation[
        "responses"
    ]["200"]["content"]["application/json"]["examples"]

    for example in examples.values():

        cardano = example["value"]["cardanoVerification"]

        if cardano["status"] == "VALID":

            assert cardano["computedCommitment"] == (
                cardano["onChainCommitment"]
            )
# --------------------------------------------------
# 11A Batch 2 - Extended verification endpoint tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "dependency_field, response_field",
    [
        (
            "historical_acceptance",
            "historicalAcceptanceValid",
        ),
        (
            "outcome_consistency",
            "outcomeConsistencyValid",
        ),
    ],
)
@pytest.mark.parametrize(
    "value",
    [True, False, None],
)
def test_workflow_extended_verification(
    workflow_client,
    receipt_payload,
    dependency_field,
    response_field,
    value,
):
    client, dependencies, cardano, requests = (
        workflow_client
    )

    setattr(
        dependencies,
        dependency_field,
        value,
    )

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result[response_field] is value

    assert result["signatureValid"] is True
    assert result["requestBindingValid"] is True
    assert result["validWhenSigned"] is True
    assert result["trustedNow"] is True
    assert result["cardanoCommitmentValid"] is True

    assert len(requests) == 1


@pytest.mark.parametrize(
    "field",
    [
        "historicalAcceptanceValid",
        "outcomeConsistencyValid",
    ],
)
def test_extended_response_fields_required(
    verification_response,
    field,
):
    from pydantic import ValidationError

    del verification_response[field]

    with pytest.raises(ValidationError):
        ReceiptVerificationResult.model_validate(
            verification_response
        )


@pytest.mark.parametrize(
    "field",
    [
        "historicalAcceptanceValid",
        "outcomeConsistencyValid",
    ],
)
@pytest.mark.parametrize(
    "value",
    ["true", "false", 1, 0, [], {}],
)
def test_extended_response_fields_strict(
    verification_response,
    field,
    value,
):
    from pydantic import ValidationError

    verification_response[field] = value

    with pytest.raises(ValidationError):
        ReceiptVerificationResult.model_validate(
            verification_response
        )


def test_extended_openapi_required_fields(
    api_client,
):
    client, _ = api_client

    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()["components"][
        "schemas"
    ]["ReceiptVerificationResult"]

    assert "historicalAcceptanceValid" in (
        schema["required"]
    )

    assert "outcomeConsistencyValid" in (
        schema["required"]
    )


def test_extended_workflow_cardano_unavailable(
    failure_workflow_client,
    receipt_payload,
):
    client, dependencies, settings, requests = (
        failure_workflow_client
    )

    settings["scenario"] = "connection_error"

    dependencies.historical_acceptance = True
    dependencies.outcome_consistency = False

    response = client.post(
        "/api/receipts/verify",
        json=receipt_payload,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["historicalAcceptanceValid"] is True
    assert result["outcomeConsistencyValid"] is False
    assert result["cardanoCommitmentValid"] is None

    assert len(requests) == 1


# Authentication configuration for mocked Cardano service tests.
@pytest.fixture(autouse=True)
def configure_mock_cardano_authentication(monkeypatch):
    monkeypatch.setenv(
        "DEEPPROOF_CARDANO_SERVICE_TOKEN",
        "DeepProof_Mock_Test_Token_0123456789",
    )
