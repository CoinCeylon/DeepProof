
"""Browser transport regression for integrated request authentication."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI, Depends, HTTPException
from fastapi.testclient import TestClient

from request_management.app.services.authentication_compatibility import (
    install_authentication,
)

from request_management.app.services.request_api_dependencies import (
    get_authenticated_user_id,
    get_authenticated_device_id,
)


def build_client(service):
    app = FastAPI()

    install_authentication(app, service)

    @app.get("/protected")
    def protected(
        user_id: str = Depends(get_authenticated_user_id),
        device_id: str = Depends(get_authenticated_device_id),
    ):
        return {
            "userId": user_id,
            "deviceId": device_id,
        }

    return TestClient(app)


def valid_service():
    service = Mock()
    service.authenticate.return_value = SimpleNamespace(
        user_id="test-user",
        device_id="test-device",
    )
    return service


def test_browser_transport_reaches_authoritative_service():
    service = valid_service()
    client = build_client(service)

    response = client.get(
        "/protected",
        headers={"X-DeepProof-Browser": "1"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "userId": "test-user",
        "deviceId": "test-device",
    }

    service.authenticate.assert_called_once()


def test_legacy_bearer_remains_supported():
    service = valid_service()
    client = build_client(service)

    response = client.get(
        "/protected",
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 200
    service.authenticate.assert_called_once()


def test_missing_authentication_is_rejected():
    service = valid_service()
    client = build_client(service)

    response = client.get("/protected")

    assert response.status_code == 401
    service.authenticate.assert_not_called()


def test_invalid_browser_marker_does_not_bypass_bearer():
    service = valid_service()
    client = build_client(service)

    response = client.get(
        "/protected",
        headers={"X-DeepProof-Browser": "0"},
    )

    assert response.status_code == 401
    service.authenticate.assert_not_called()


@pytest.mark.parametrize(
    "status,code",
    [
        (400, "AMBIGUOUS_AUTHENTICATION"),
        (401, "UNAUTHENTICATED"),
        (403, "DEVICE_NOT_TRUSTED"),
        (409, "SESSION_CONTEXT_CHANGED"),
        (503, "DEPENDENCY_UNAVAILABLE"),
    ],
)
def test_authoritative_rejections_are_preserved(status, code):
    service = valid_service()

    service.authenticate.side_effect = HTTPException(
        status_code=status,
        detail={"code": code},
        headers={"Cache-Control": "no-store"},
    )

    client = build_client(service)

    response = client.get(
        "/protected",
        headers={"X-DeepProof-Browser": "1"},
    )

    assert response.status_code == status
    assert response.json()["detail"]["code"] == code
    assert response.headers["Cache-Control"] == "no-store"

    if status == 401:
        assert response.headers["WWW-Authenticate"] == "Bearer"

    service.authenticate.assert_called_once()


@pytest.mark.parametrize(
    "user_id,device_id",
    [
        ("", "test-device"),
        ("test-user", ""),
        ("test-user", None),
    ],
)
def test_malformed_authoritative_identity_is_rejected(
    user_id, device_id
):
    service = valid_service()

    service.authenticate.return_value = SimpleNamespace(
        user_id=user_id,
        device_id=device_id,
    )

    client = build_client(service)

    response = client.get(
        "/protected",
        headers={"X-DeepProof-Browser": "1"},
    )

    assert response.status_code == 503


def test_mixed_transport_rejection_is_preserved():
    service = valid_service()

    service.authenticate.side_effect = HTTPException(
        400,
        detail={"code": "AMBIGUOUS_AUTHENTICATION"},
    )

    client = build_client(service)

    response = client.get(
        "/protected",
        headers={
            "X-DeepProof-Browser": "1",
            "Authorization": "Bearer test-token",
        },
    )

    assert response.status_code == 400
    assert (
        response.json()["detail"]["code"]
        == "AMBIGUOUS_AUTHENTICATION"
    )

    service.authenticate.assert_called_once()
