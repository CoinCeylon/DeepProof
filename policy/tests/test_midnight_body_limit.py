import pytest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from policy.api.body_limit import (
    MidnightBodyLimitMiddleware,
)


PATH = "/api/midnight/requests/req_1/proof"


@pytest.fixture
def client():
    app = FastAPI()

    app.add_middleware(
        MidnightBodyLimitMiddleware,
        max_bytes=4096,
    )

    @app.post(PATH)
    async def generate(request: Request):
        return {
            "length": len(await request.body())
        }

    @app.post("/api/other")
    async def other(request: Request):
        return {
            "length": len(await request.body())
        }

    with TestClient(app) as test_client:
        yield test_client


def test_normal_body(client):
    response = client.post(
        PATH,
        json={"response": "SUPPORTS_REQUEST"},
    )

    assert response.status_code == 200


def test_exact_limit(client):
    response = client.post(
        PATH,
        content=b"x" * 4096,
    )

    assert response.status_code == 200
    assert response.json()["length"] == 4096


def test_oversized_body(client):
    response = client.post(
        PATH,
        content=b"x" * 4097,
    )

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == (
        "REQUEST_TOO_LARGE"
    )


def test_false_content_length(client):
    response = client.post(
        PATH,
        content=b"x" * 5000,
        headers={"Content-Length": "10"},
    )

    assert response.status_code == 413


def test_streamed_oversized_body(client):
    def chunks():
        yield b"x" * 3000
        yield b"x" * 3000

    response = client.post(
        PATH,
        content=chunks(),
    )

    assert response.status_code == 413


def test_unrelated_endpoint_unchanged(client):
    response = client.post(
        "/api/other",
        content=b"x" * 5000,
    )

    assert response.status_code == 200
    assert response.json()["length"] == 5000
