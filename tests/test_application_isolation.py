from unittest.mock import Mock

import pytest

from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from app import clock

from main import create_app

from api.dependencies import (
    ApplicationServices,
    configure_services,
    clear_services,
    get_services,
)


def make_services():

    return ApplicationServices(
        request_service=Mock(),
        membership_service=Mock(),
        identity_service=Mock(),
        policy_service=Mock(),
        corroboration_service=Mock(),
        receipt_service=Mock(),
        authentication_service=Mock(),
    )


def make_request(application):

    return Request({
        "type": "http",
        "app": application,
    })


def test_configured_application():

    services = make_services()

    application = create_app(services)

    assert get_services(
        request=make_request(application)
    ) is services


def test_application_isolation():

    first = make_services()
    second = make_services()

    app_one = create_app(first)
    app_two = create_app(second)

    assert get_services(
        request=make_request(app_one)
    ) is first

    assert get_services(
        request=make_request(app_two)
    ) is second


def test_unconfigured_application():

    configured = create_app(make_services())
    unconfigured = create_app()

    assert get_services(
        request=make_request(configured)
    ) is not None

    with pytest.raises(HTTPException) as error:

        get_services(
            request=make_request(unconfigured)
        )

    assert error.value.status_code == 503

    assert error.value.detail["code"] == (
        "INTEGRATION_PENDING"
    )


def test_global_configuration_cannot_leak():

    configure_services(make_services())

    try:

        application = create_app()

        with pytest.raises(HTTPException) as error:

            get_services(
                request=make_request(application)
            )

        assert error.value.status_code == 503

    finally:

        clear_services()


def test_invalid_application_services():

    with pytest.raises(TypeError):

        create_app(object())


def test_shared_clock_default():

    services = make_services()

    assert services.clock_service is clock


def test_health_without_services():

    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok"
    }


@pytest.mark.parametrize(
    "method,path,body",
    [
        (
            "GET",
            "/api/requests/test/review",
            None,
        ),
        (
            "GET",
            "/api/requests/test/result",
            None,
        ),
    ],
)
def test_unconfigured_protected_endpoints(
    method,
    path,
    body,
):

    client = TestClient(create_app())

    response = client.request(
        method,
        path,
        json=body,
    )

    assert response.status_code == 503

    assert response.json()["detail"]["code"] == (
        "INTEGRATION_PENDING"
    )