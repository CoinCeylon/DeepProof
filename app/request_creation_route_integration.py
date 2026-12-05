"""Request-scoped authoritative creation dependencies."""

from dataclasses import replace
from typing import Annotated

from fastapi import Depends, HTTPException

from app.account_authentication import (
    AccountAuthenticatedIdentity,
)

from app.request_creation_session import (
    build_request_creation_session_validator,
)

from request_management.app.models.request import CreateRequestInput

from request_management.app.services.authentication_compatibility import (
    get_authoritative_identity,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationForbiddenError,
)


def build_account_request_creation_dependency(base):

    if not isinstance(base, CreationDependencies):
        raise TypeError(
            "Authoritative creation dependencies required."
        )

    if base.session_validator is not None:
        raise ValueError(
            "Base dependencies must not contain session state."
        )

    def resolve(
        request: CreateRequestInput,
        identity: Annotated[
            object,
            Depends(get_authoritative_identity),
        ],
    ) -> CreationDependencies:

        if (
            not isinstance(
                identity,
                AccountAuthenticatedIdentity,
            )
            or identity.simulated is not False
        ):
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "AUTHENTICATION_REQUIRED",
                    "message": "Account authentication required.",
                },
                headers={
                    "WWW-Authenticate": "Bearer",
                },
            )

        if (
            identity.circle_id != request.circleId
            or identity.membership_status != "ACTIVE"
            or identity.device_status != "ACTIVE"
            or identity.circle_trust_status != "TRUSTED"
            or identity.verification_access_granted is not True
        ):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "REQUEST_CREATION_FORBIDDEN",
                    "message": "Request creation is not authorised.",
                },
            )

        try:
            validator = (
                build_request_creation_session_validator(
                    identity=identity
                )
            )
        except CreationForbiddenError:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "REQUEST_CREATION_FORBIDDEN",
                    "message": "Request creation is not authorised.",
                },
            ) from None

        return replace(
            base,
            session_validator=validator,
        )

    return resolve
