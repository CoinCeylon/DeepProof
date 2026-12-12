"""Authoritative options for account request creation."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from app.account_authentication import AccountAuthenticatedIdentity
from app.membership_service import get_circle_members
from request_management.app.services.request_creation_service import (
    evaluate_sender_eligibility,
)
from app.request_creation_session import (
    build_request_creation_session_validator,
)

from request_management.app.services.authentication_compatibility import (
    get_authoritative_identity,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationDependencyError,
    CreationForbiddenError,
    creation_transaction,
)


def build_request_creation_options_router(base):

    if not isinstance(base, CreationDependencies):
        raise TypeError("Authoritative creation dependencies required.")

    router = APIRouter(prefix="/api/request-creation")

    @router.get("/options")
    def get_options(
        response: Response,
        identity: Annotated[
            object,
            Depends(get_authoritative_identity),
        ],
    ):
        response.headers["Cache-Control"] = "no-store"

        if (
            not isinstance(identity, AccountAuthenticatedIdentity)
            or identity.simulated is not False
        ):
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "AUTHENTICATION_REQUIRED",
                    "message": "Account authentication required.",
                },
            )

        if (
            not identity.circle_id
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
            validate = build_request_creation_session_validator(
                identity=identity,
            )

            with creation_transaction(
                base.connection_factory
            ) as connection:

                validate(
                    circle_id=identity.circle_id,
                    authenticated_user_id=identity.user_id,
                    connection=connection,
                )

                circle = connection.execute(
                    "SELECT id, name FROM circles WHERE id = ?",
                    (identity.circle_id,),
                ).fetchone()

                if circle is None:
                    raise CreationDependencyError(
                        "Authoritative circle unavailable."
                    )

                senders = []
                policy_version = None

                for member in get_circle_members(
                    identity.circle_id,
                    connection=connection,
                ):
                    if (
                        member["status"] != "ACTIVE"
                        or member["userId"] == identity.user_id
                    ):
                        continue

                    try:
                        eligibility = evaluate_sender_eligibility(
                            dependencies=base,
                            circle_id=identity.circle_id,
                            member_id=member["memberId"],
                            requester_id=identity.user_id,
                            policy_version=policy_version,
                            connection=connection,
                        )
                    except CreationForbiddenError:
                        continue

                    version = eligibility.policy_version

                    if type(version) is not int or version < 1:
                        raise CreationDependencyError(
                            "Invalid authoritative policy version."
                        )

                    if (
                        policy_version is not None
                        and version != policy_version
                    ):
                        raise CreationDependencyError(
                            "Inconsistent policy version."
                        )

                    policy_version = version

                    user = connection.execute(
                        "SELECT name FROM users WHERE id = ?",
                        (member["userId"],),
                    ).fetchone()

                    if user is None:
                        raise CreationDependencyError(
                            "Authoritative sender unavailable."
                        )

                    senders.append({
                        "value": member["userId"],
                        "label": user["name"],
                    })

                senders.sort(
                    key=lambda item: (
                        item["label"].casefold(),
                        item["value"],
                    )
                )

                rules = {
                    request_type: {
                        "requiresAmount": request_type == "money",
                        "requiresRecipient": (
                            request_type in base.recipient_required_types
                        ),
                        "requiresDestination": (
                            request_type in base.recipient_required_types
                        ),
                    }
                    for request_type in sorted(
                        base.allowed_request_types
                    )
                }

                return {
                    "circles": [{
                        "value": circle["id"],
                        "label": circle["name"],
                    }],
                    "sendersByCircle": {
                        circle["id"]: senders,
                    },
                    "config": {
                        "requesterId": identity.user_id,
                        "requestTypes": rules,
                        "supportedCurrencies": sorted(
                            base.supported_currencies
                        ),
                    },
                }

        except CreationForbiddenError:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "REQUEST_CREATION_FORBIDDEN",
                    "message": "Request creation is not authorised.",
                },
            ) from None

        except Exception:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "DEPENDENCY_UNAVAILABLE",
                    "message": "Request creation options are unavailable.",
                },
            ) from None

    return router
