"""Security and read-only contracts for request evidence."""

from contextlib import closing
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import database
from app import account_service
from app import request_evidence_api

from tests.test_consolidated_request_creation_http import (
    creation_http_runtime,
    authoritative_http_runtime,
    authoritative_policy_runtime,
    authoritative_request_runtime,
)


EXPECTED_FIELDS = {
    "requestId",
    "digitalSignature",
    "requestIntegrity",
    "deviceTrustAtSigning",
    "deviceTrustAtAcceptance",
    "currentDeviceTrust",
    "midnightDirect",
    "midnightCorroboration",
    "proofVerificationMode",
    "receiptAvailability",
    "receiptId",
    "cardanoRegistration",
    "cardanoNetwork",
    "cardanoTransactionHash",
}


@pytest.fixture
def evidence_http(creation_http_runtime, monkeypatch):

    runtime, application, body, headers = creation_http_runtime

    def forbidden_external_lookup():
        pytest.fail(
            "Pending evidence must not contact Cardano."
        )

    monkeypatch.setattr(
        request_evidence_api,
        "get_evidence_receipt_lookup",
        forbidden_external_lookup,
    )

    request_id = runtime.request["requestId"]

    with TestClient(application) as client:
        yield (
            runtime,
            application,
            client,
            dict(headers),
            request_id,
        )


def endpoint(request_id):
    return f"/api/requests/{request_id}/evidence"


def snapshot():
    tables = (
        "requests",
        "challenges",
        "decisions",
        "decision_historical_trust",
        "corroborations",
        "finalisations",
        "policy_decisions",
        "stored_proofs",
        "receipt_recovery",
        "request_cancellations",
    )

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        return {
            table: [
                tuple(row)
                for row in conn.execute(
                    f"SELECT * FROM {table} ORDER BY rowid"
                ).fetchall()
            ]
            for table in tables
        }


def test_evidence_route_registered(evidence_http):
    _, _, client, _, _ = evidence_http

    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "get" in response.json()["paths"][
        "/api/requests/{requestId}/evidence"
    ]


def test_evidence_requires_authentication(evidence_http):
    _, _, client, _, request_id = evidence_http

    response = client.get(endpoint(request_id))

    assert response.status_code == 401


@pytest.mark.parametrize(
    "token",
    [
        "invalid-token",
        "A" * 43,
        "expired-or-unknown-session",
    ],
)
def test_evidence_rejects_invalid_session(
    evidence_http,
    token,
):
    _, _, client, _, request_id = evidence_http

    response = client.get(
        endpoint(request_id),
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_authorised_requester_receives_evidence(
    evidence_http,
):
    _, _, client, headers, request_id = evidence_http

    response = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"

    data = response.json()

    assert set(data) == EXPECTED_FIELDS
    assert data["requestId"] == request_id
    assert data["requestIntegrity"] == "VERIFIED"
    assert data["midnightDirect"] == "NOT_REQUIRED"


def test_pending_evidence_is_not_falsely_verified(
    evidence_http,
):
    _, _, client, headers, request_id = evidence_http

    response = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    for field in (
        "digitalSignature",
        "deviceTrustAtSigning",
        "deviceTrustAtAcceptance",
        "currentDeviceTrust",
        "midnightCorroboration",
        "receiptAvailability",
        "cardanoRegistration",
    ):
        assert data[field] == "PENDING", field

    for field in (
        "proofVerificationMode",
        "receiptId",
        "cardanoNetwork",
        "cardanoTransactionHash",
    ):
        assert data[field] is None


def test_unknown_request_is_not_found(evidence_http):
    _, _, client, headers, _ = evidence_http

    response = client.get(
        endpoint("req_" + str(uuid4())),
        headers=headers,
    )

    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "request_id",
    [
        "invalid",
        "req_invalid",
        "req_",
    ],
)
def test_malformed_request_identifier(
    evidence_http,
    request_id,
):
    _, _, client, headers, _ = evidence_http

    response = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert response.status_code == 422


def test_revoked_requester_session(evidence_http):
    runtime, _, client, headers, request_id = evidence_http

    before = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert before.status_code == 200

    account_service.logout_account(
        runtime.requester["accessToken"]
    )

    after = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert after.status_code == 401


def test_sender_cannot_read_requester_evidence(
    evidence_http,
):
    runtime, _, client, _, request_id = evidence_http

    sender = runtime.sender

    headers = {
        "Authorization": "Bearer " + sender["accessToken"]
    }

    response = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert response.status_code == 404, response.text
    assert response.headers["cache-control"] == "no-store"


def test_evidence_does_not_modify_records(evidence_http):
    _, _, client, headers, request_id = evidence_http

    before = snapshot()

    for _ in range(3):
        response = client.get(
            endpoint(request_id),
            headers=headers,
        )

        assert response.status_code == 200, response.text

    assert snapshot() == before


def test_denied_evidence_does_not_modify_records(
    evidence_http,
):
    _, _, client, _, request_id = evidence_http

    before = snapshot()

    response = client.get(endpoint(request_id))

    assert response.status_code == 401
    assert snapshot() == before


def test_evidence_does_not_expose_private_fields(
    evidence_http,
):
    _, _, client, headers, request_id = evidence_http

    response = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert set(data) == EXPECTED_FIELDS

    forbidden = (
        "signedPayload",
        "signature",
        "privateKey",
        "accessToken",
        "sessionReference",
        "_session_reference",
        "witness",
        "proof",
        "receiptSalt",
        "credentialCommitment",
    )

    assert not set(forbidden).intersection(data)


def test_repeated_evidence_is_consistent(evidence_http):
    _, _, client, headers, request_id = evidence_http

    first = client.get(
        endpoint(request_id),
        headers=headers,
    )

    second = client.get(
        endpoint(request_id),
        headers=headers,
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()
