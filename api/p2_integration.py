"""Shared P2 routes; policy-dependent operations fail closed until configured."""
from fastapi import Depends
from app import database
from app.membership_service import get_circle_member
from app.corroboration_store import get_verified_corroborations
from backend.app.routers import requests, challenges, receipt_verification
from backend.app.services.authentication_compatibility import install_authentication
from backend.app.services.request_creation_dependencies import CreationMembership, CreationDependencyError
from backend.app.services.request_api_dependencies import (
    RequestQueryDependencies, AcceptedCorroboration,
    get_request_query_dependencies, get_authenticated_user_id,
)


def membership_lookup(*, circle_id, user_id, connection):
    record = get_circle_member(circle_id, user_id, connection=connection)
    if record is None:
        return None
    return CreationMembership(record['memberId'], record['userId'], record['circleId'], record['status'] == 'ACTIVE')


def requester_name_lookup(*, user_id, connection):
    row = connection.execute('SELECT name FROM users WHERE id = ?', (user_id,)).fetchone()
    return None if row is None else row['name']


def unavailable_device_eligibility(**kwargs):
    raise CreationDependencyError('Authoritative policy eligibility is not configured.')


def accepted_corroborations_lookup(*, request_id, connection):
    return [AcceptedCorroboration(item['signedPayload']['corroboratorId'], item['signedPayload']['response'])
            for item in get_verified_corroborations(request_id, connection=connection)]


def install_p2_routes(application, services):

    from app.integration_adapters import (
        get_integrated_receipt_verification_service,
    )

    install_authentication(
        application,
        services.authentication_service,
    )

    query = RequestQueryDependencies(
        database.get_connection,
        membership_lookup,
        requester_name_lookup,
        unavailable_device_eligibility,
    )

    application.dependency_overrides[
        get_request_query_dependencies
    ] = lambda: query

    application.dependency_overrides[
        receipt_verification.get_receipt_verification_service
    ] = get_integrated_receipt_verification_service

    application.include_router(requests.router)

    application.include_router(challenges.router)

    application.include_router(
        receipt_verification.router,
        dependencies=[
            Depends(get_authenticated_user_id)
        ],
    )