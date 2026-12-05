"""Standalone account application regression tests."""

from datetime import timedelta

import pytest

from fastapi.testclient import TestClient

from app import database, clock
from app.account_main import create_account_app


PASSWORD = "Synthetic-Application-Test-Password"


@pytest.fixture
def account_application(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "account-application.db",
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    return create_account_app()


def test_account_application_health(account_application):
    with TestClient(account_application) as client:
        response = client.get("/api/health")

        assert response.status_code == 200

        assert response.json() == {
            "status": "ok",
            "mode": "account",
            "scope": "account-foundation",
        }


def test_account_application_required_routes(account_application):
    with TestClient(account_application) as client:
        response = client.get("/openapi.json")

        assert response.status_code == 200

        paths = response.json()["paths"]

        required = {
            "/api/auth/register",
            "/api/auth/login",
            "/api/auth/session",
            "/api/auth/profile",
            "/api/auth/change-password",
            "/api/account/devices/register",
            "/api/account/devices/bind",
            "/api/account/devices",
            "/api/account/identity",
            "/api/account/devices/{deviceId}/compromise",
            "/api/circles",
            "/api/circles/{circleId}/invitations",
            "/api/circles/invitations/accept",
            "/api/account/onboarding-status",
            "/api/circles/{circleId}",
            "/api/circles/{circleId}/membership-applications",
            "/api/circles/{circleId}/membership-applications/{applicationId}/decision",
            "/api/circles/{circleId}/devices/approval-request",
            "/api/circles/{circleId}/devices/pending-approvals",
            "/api/circles/{circleId}/devices/{deviceId}/approval-decision",
        }

        assert required.issubset(paths)

        assert not any(
            path.startswith("/api/demo/")
            for path in paths
        )


def test_account_application_refuses_demo_mode(
    account_application,
    monkeypatch,
):
    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    with pytest.raises(
        RuntimeError,
        match="cannot run in demo mode",
    ):
        with TestClient(account_application):
            pass


def test_account_application_authentication_required(
    account_application,
):
    with TestClient(account_application) as client:
        response = client.get(
            "/api/account/onboarding-status"
        )

        assert response.status_code == 401

        assert response.json()["detail"]["code"] == (
            "UNAUTHENTICATED"
        )


def test_account_application_onboarding(
    account_application,
    monkeypatch,
):
    with TestClient(account_application) as client:
        registered = client.post(
            "/api/auth/register",
            json={
                "fullName": "Synthetic Application User",
                "email": "application@example.test",
                "password": PASSWORD,
                "confirmPassword": PASSWORD,
            },
        )

        assert registered.status_code == 201

        logged_in = client.post(
            "/api/auth/login",
            json={
                "email": "application@example.test",
                "password": PASSWORD,
            },
        )

        assert logged_in.status_code == 200

        token = logged_in.json()["accessToken"]

        device = client.post(
            "/api/account/devices/register",
            headers={
                "Authorization": "Bearer " + token,
            },
            json={
                "deviceName": "Synthetic Test Phone",
                "deviceType": "mobile",
            },
        )

        assert device.status_code == 201

        token = device.json()["accessToken"]

        later = clock.now() + timedelta(seconds=2)

        monkeypatch.setattr(
            clock,
            "now",
            lambda: later,
        )

        circle = client.post(
            "/api/circles",
            headers={
                "Authorization": "Bearer " + token,
            },
            json={
                "circleName": "Synthetic Application Circle",
            },
        )

        assert circle.status_code == 201

        current = client.get(
            "/api/account/onboarding-status",
            headers={
                "Authorization": "Bearer " + token,
            },
        )

        assert current.status_code == 200

        assert current.json()["state"] == (
            "VERIFICATION_READY"
        )

        assert current.json()[
            "verificationAccessGranted"
        ] is True
