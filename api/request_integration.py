"""Shared P2 routes; policy-dependent operations fail closed until configured."""
from fastapi import Depends
from app import database
from app.membership_service import get_circle_member
from app.corroboration_store import get_verified_corroborations
from request_management.app.routers import requests, challenges, receipt_verification
from request_management.app.services.authentication_compatibility import install_authentication
from request_management.app.services.request_creation_dependencies import CreationMembership, CreationDependencyError
from request_management.app.services.request_api_dependencies import (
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


def install_p2_routes(
    application,
    services,
    *,
    enable_account_corroboration=False,
    request_creation_dependencies=None,
):

    from app.integration_adapters import (
        get_integrated_receipt_verification_service,
    )

    install_authentication(
        application,
        services.authentication_service,
    )

    if request_creation_dependencies is not None:
        from request_management.app.services.request_creation_dependencies import (
            CreationDependencies,
        )
        from request_management.app.services.request_api_dependencies import (
            get_request_creation_dependencies,
        )

        if not isinstance(
            request_creation_dependencies,
            CreationDependencies,
        ):
            raise TypeError(
                "Authoritative request creation dependencies required."
            )

        from app.account_authentication import (
            AccountAuthenticationService,
        )

        from app.request_creation_route_integration import (
            build_account_request_creation_dependency,
        )

        if isinstance(
            services.authentication_service,
            AccountAuthenticationService,
        ):
            application.dependency_overrides[
                get_request_creation_dependencies
            ] = build_account_request_creation_dependency(
                request_creation_dependencies
            )

            from app.request_creation_options import (
                build_request_creation_options_router,
            )

            application.include_router(
                build_request_creation_options_router(
                    request_creation_dependencies
                )
            )
        else:
            application.dependency_overrides[
                get_request_creation_dependencies
            ] = lambda: request_creation_dependencies

    query = RequestQueryDependencies(
        database.get_connection,
        membership_lookup,
        requester_name_lookup,
        unavailable_device_eligibility,
    )

    application.dependency_overrides[
        get_request_query_dependencies
    ] = lambda: query

    from app.account_authentication import AccountAuthenticationService
    if isinstance(services.authentication_service, AccountAuthenticationService) and enable_account_corroboration:
        from app.request_account_dependencies import install_account_dependencies
        install_account_dependencies(application, requester_name_lookup, accepted_corroborations_lookup, services)

    application.dependency_overrides[
        receipt_verification.get_receipt_verification_service
    ] = get_integrated_receipt_verification_service

    from request_management.app.routers import corroborations

    if enable_account_corroboration:
        from app.account_authentication import (
            AccountAuthenticationService,
        )

        from app.corroboration_route_integration import (
            get_account_corroboration_acceptance,
        )

        if not isinstance(
            services.authentication_service,
            AccountAuthenticationService,
        ):
            raise RuntimeError(
                "Account authentication required for corroboration"
            )

        application.dependency_overrides[
            corroborations.get_corroboration_acceptance
        ] = get_account_corroboration_acceptance

    application.include_router(corroborations.router)

    if (
        isinstance(
            services.authentication_service,
            AccountAuthenticationService,
        )
        and enable_account_corroboration
    ):
        from app.request_evidence_api import router as evidence_router

        application.include_router(evidence_router)

        from app.account_integration import _route_keys
        from app.receipt_query_api import router as receipt_query_router

        existing_routes = _route_keys(application.routes)
        receipt_routes = _route_keys(receipt_query_router.routes)

        if existing_routes & receipt_routes:
            raise RuntimeError("Duplicate receipt query route registration")

        application.include_router(receipt_query_router)

        from app.challenge_history_api import router as history_router

        application.include_router(history_router)

    application.include_router(requests.router)

    application.include_router(challenges.router)

    application.include_router(
        receipt_verification.router,
        dependencies=[
            Depends(get_authenticated_user_id)
        ],
    )
