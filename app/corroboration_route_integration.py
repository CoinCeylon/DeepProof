"""Account-bound composition for the existing P2 route."""

from typing import Annotated

from fastapi import Depends, Request

from app.account_authentication import (
    AccountAuthenticatedIdentity,
)

from app.corroboration_authoritative_http import (
    accept_authoritative_corroboration_http,
    refusal,
)

from request_management.app.services.authentication_compatibility import (
    get_authoritative_identity,
)


def get_account_corroboration_acceptance(
    request: Request,
    identity: Annotated[
        object,
        Depends(get_authoritative_identity),
    ],
):
    """Retain the backend-authenticated identity for acceptance."""

    keys = request.headers.getlist("idempotency-key")

    def accept(
        *,
        authenticated_user_id,
        authenticated_device_id,
        submission_id,
        received_at,
        request_id,
        response,
        proof,
    ):
        if (
            not isinstance(
                identity,
                AccountAuthenticatedIdentity,
            )
            or identity.simulated is not False
        ):
            return refusal("UNAUTHENTICATED")

        if (
            authenticated_user_id != identity.user_id
            or authenticated_device_id != identity.device_id
        ):
            return refusal("ACCESS_DENIED")

        if len(keys) > 1:
            return refusal("INVALID_IDEMPOTENCY_KEY")

        return accept_authoritative_corroboration_http(
            identity=identity,
            idempotency_key=keys[0] if keys else None,
            submission_id=submission_id,
            received_at=received_at,
            request_id=request_id,
            response=response,
            proof=proof,
        )

    return accept
