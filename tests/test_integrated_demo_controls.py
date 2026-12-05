"""Person 1 controls tested through the consolidated application."""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app import (
    database,
    clock,
    device_registry,
    membership_service,
)

from main import create_integrated_app


@pytest.fixture
def integrated_controls(tmp_path, monkeypatch):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "integrated-controls.db",
    )

    monkeypatch.setenv("DEEPPROOF_DEMO_AUTH", "1")

    clock.reset_time()

    try:

        device_registry.provision_demo_devices()

        membership_service.provision_demo_memberships(
            admin_user_id="alex",
            grant_suspend=True,
        )

        # Test-only dependencies.
        # These tests must not invoke policy acceptance,
        # corroboration acceptance or receipt registration.

        policy = Mock()
        corroboration = Mock()
        receipt = Mock()

        application = create_integrated_app(
            policy_service=policy,
            corroboration_service=corroboration,
            receipt_service=receipt,
        )

        with TestClient(application) as client:

            yield client, application

        assert not policy.mock_calls
        assert not corroboration.mock_calls
        assert not receipt.mock_calls

    finally:

        clock.reset_time()


def authenticate(client, user, device, previous=None):

    response = client.post(
        "/api/demo/session",
        headers=previous or {},
        json={
            "userId": user,
            "deviceId": device,
        },
    )

    assert response.status_code == 200, response.text

    return {
        "Authorization":
            "Bearer " + response.json()["accessToken"]
    }


def test_integrated_router_registration(integrated_controls):

    client, application = integrated_controls

    paths = application.openapi()["paths"]

    expected_routes = {
        "/api/demo/identities": "get",
        "/api/demo/circle": "get",
        "/api/devices/{device_id}/compromise": "post",
        "/api/time": "get",
        "/api/demo/time/advance": "post",
    }

    for path, method in expected_routes.items():

        assert path in paths
        assert method in paths[path]


def test_integrated_shared_authentication(integrated_controls):

    client, application = integrated_controls

    headers = authenticate(
        client,
        "mum",
        "device_mum_01",
    )

    session = client.get(
        "/api/demo/session",
        headers=headers,
    )

    circle = client.get(
        "/api/demo/circle",
        headers=headers,
    )

    current_time = client.get(
        "/api/time",
        headers=headers,
    )

    assert session.status_code == 200
    assert circle.status_code == 200
    assert current_time.status_code == 200

    assert session.json()["userId"] == "mum"

    assert circle.json()["currentUserId"] == "mum"

    assert (
        circle.json()["currentDeviceId"]
        == "device_mum_01"
    )


def test_integrated_identity_switch(integrated_controls):

    client, application = integrated_controls

    alex_headers = authenticate(
        client,
        "alex",
        "device_alex_01",
    )

    mum_headers = authenticate(
        client,
        "mum",
        "device_mum_01",
        previous=alex_headers,
    )

    old_session = client.get(
        "/api/demo/circle",
        headers=alex_headers,
    )

    new_session = client.get(
        "/api/demo/circle",
        headers=mum_headers,
    )

    assert old_session.status_code == 401

    assert new_session.status_code == 200

    assert new_session.json()["currentUserId"] == "mum"


def test_integrated_circle_inventory(integrated_controls):

    client, application = integrated_controls

    headers = authenticate(
        client,
        "alex",
        "device_alex_01",
    )

    identities = client.get("/api/demo/identities")

    circle = client.get(
        "/api/demo/circle",
        headers=headers,
    )

    assert identities.status_code == 200
    assert circle.status_code == 200

    assert len(identities.json()["identities"]) == 5

    data = circle.json()

    assert data["circleId"] == "circle_perera"

    assert len(data["members"]) == 4

    assert len(data["devices"]) == 5

    assert data["canAdvanceTime"] is True

    for device in data["devices"]:

        assert "privateKey" not in device


def test_integrated_device_ownership(integrated_controls):

    client, application = integrated_controls

    headers = authenticate(
        client,
        "mum",
        "device_mum_01",
    )

    response = client.post(
        "/api/devices/device_alex_01/compromise",
        headers=headers,
    )

    assert response.status_code == 403

    assert (
        response.json()["detail"]["code"]
        == "DEVICE_OWNER_REQUIRED"
    )

    assert device_registry.is_device_trusted_now(
        "device_alex_01"
    )


def test_integrated_compromise_history(integrated_controls):

    client, application = integrated_controls

    headers = authenticate(
        client,
        "mum",
        "device_mum_01",
    )

    before = clock.now()

    # Ensure the new trust event occurs in a later second.

    clock.advance_time(2)

    response = client.post(
        "/api/devices/device_mum_02/compromise",
        headers=headers,
    )

    assert response.status_code == 200, response.text

    assert response.json()["changed"] is True

    assert response.json()["sessionInvalidated"] is False

    assert device_registry.is_device_trusted_at(
        "device_mum_02",
        before,
    )

    assert not device_registry.is_device_trusted_now(
        "device_mum_02"
    )

    circle = client.get(
        "/api/demo/circle",
        headers=headers,
    )

    assert circle.status_code == 200

    tablet = next(
        device
        for device in circle.json()["devices"]
        if device["deviceId"] == "device_mum_02"
    )

    assert tablet["status"] == "COMPROMISED"

    assert tablet["trustedNow"] is False

    refused_session = client.post(
        "/api/demo/session",
        json={
            "userId": "mum",
            "deviceId": "device_mum_02",
        },
    )

    assert refused_session.status_code == 403


def test_integrated_shared_clock(integrated_controls):

    client, application = integrated_controls

    services = application.state.services

    assert services.clock_service is clock

    headers = authenticate(
        client,
        "alex",
        "device_alex_01",
    )

    before = services.clock_service.now()

    response = client.post(
        "/api/demo/time/advance",
        headers=headers,
        json={"minutes": 5},
    )

    assert response.status_code == 200, response.text

    after = services.clock_service.now()

    assert (after - before).total_seconds() >= 300

    response = client.post(
        "/api/demo/time/advance",
        headers=headers,
        json={"minutes": 10},
    )

    assert response.status_code == 200

    assert (
        services.clock_service.now() - before
    ).total_seconds() >= 900


def test_integrated_one_minute_clock(integrated_controls):

    client, application = integrated_controls

    services = application.state.services

    assert services.clock_service is clock

    headers = authenticate(
        client,
        "alex",
        "device_alex_01",
    )

    before = services.clock_service.now()

    response = client.post(
        "/api/demo/time/advance",
        headers=headers,
        json={"minutes": 1},
    )

    assert response.status_code == 200, response.text

    assert response.json()["simulated"] is True

    after = services.clock_service.now()

    assert (after - before).total_seconds() >= 60


def test_integrated_clock_permission(integrated_controls):

    client, application = integrated_controls

    headers = authenticate(
        client,
        "mum",
        "device_mum_01",
    )

    response = client.post(
        "/api/demo/time/advance",
        headers=headers,
        json={"minutes": 5},
    )

    assert response.status_code == 403

    assert (
        response.json()["detail"]["code"]
        == "DEMO_ADMIN_REQUIRED"
    )


def test_integrated_transactional_trust(integrated_controls):

    client, application = integrated_controls

    before = clock.now()

    clock.advance_time(2)

    with database.transaction() as connection:

        member = membership_service.get_member_by_id(
            "member_perera_mum",
            connection=connection,
        )

        assert member["status"] == "ACTIVE"

        assert device_registry.device_belongs_to_user(
            "device_mum_02",
            "mum",
            connection=connection,
        )

        assert device_registry.is_device_trusted_now(
            "device_mum_02",
            connection=connection,
        )

        device_registry.mark_device_compromised(
            "device_mum_02",
            "mum",
            connection=connection,
        )

        assert not device_registry.is_device_trusted_now(
            "device_mum_02",
            connection=connection,
        )

        assert device_registry.is_device_trusted_at(
            "device_mum_02",
            before,
            connection=connection,
        )

        assert connection.in_transaction

        assert connection.execute(
            "SELECT 1"
        ).fetchone()[0] == 1

    assert not device_registry.is_device_trusted_now(
        "device_mum_02"
    )


def test_integrated_logout(integrated_controls):

    client, application = integrated_controls

    headers = authenticate(
        client,
        "alex",
        "device_alex_01",
    )

    response = client.delete(
        "/api/demo/session",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["signedOut"] is True

    assert client.get(
        "/api/demo/circle",
        headers=headers,
    ).status_code == 401

    assert client.get(
        "/api/time",
        headers=headers,
    ).status_code == 401