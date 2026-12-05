import sys
import hashlib
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel


def test_python_version():
    assert sys.version_info >= (3, 10)


def test_fastapi_environment():
    app = FastAPI()

    @app.get("/health")
    def health_check():
        return {"status": "ok"}

    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_pydantic_environment():
    class TestModel(BaseModel):
        name: str
        amount: int

    model = TestModel(name="Test", amount=100)

    assert model.name == "Test"
    assert model.amount == 100


def test_request_hash_vector():
    payload = {
        "schemaVersion": "1.0",
        "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
        "circleId": "circle_001",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": (
            "Please confirm the request to transfer USD 4,850.00 "
            "to Northbridge Supplies for invoice NB-208."
        ),
        "createdAt": "2026-11-23T12:00:00Z"
    }

    # Suitable for this specific test vector.
    # Not a replacement for the shared RFC 8785 serializer.
    canonical_json = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False
    )

    calculated_hash = hashlib.sha256(
        canonical_json.encode("utf-8")
    ).hexdigest()

    expected_hash = (
        "b1b1c79d61de2759cbc1ef17a6e09f64a"
        "0f9dd7f1bf8c800feb1197cb0da1d86"
    )

    assert calculated_hash == expected_hash