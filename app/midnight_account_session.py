"""Authoritative account-session validation for Midnight."""

from app import account_service
from app.account_authentication import (
    AccountAuthenticatedIdentity,
    revalidate_authenticated_identity,
)
from policy.services.proof_generation import ProofGenerationError


def validate_midnight_session(*, principal, circle_id, connection):
    if (
        not isinstance(principal, AccountAuthenticatedIdentity)
        or principal.simulated is not False
    ):
        raise ProofGenerationError("UNAUTHENTICATED")

    if principal.circle_id != circle_id:
        raise ProofGenerationError("ACCESS_DENIED")

    if connection is None or not connection.in_transaction:
        raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

    try:
        current = revalidate_authenticated_identity(
            identity=principal,
            circle_id=circle_id,
            connection=connection,
        )

    except account_service.AccountError as exc:
        if exc.status_code == 401:
            raise ProofGenerationError("UNAUTHENTICATED") from None

        if exc.status_code == 403:
            raise ProofGenerationError("ACCESS_DENIED") from None

        raise ProofGenerationError("DEPENDENCY_UNAVAILABLE") from None

    if not isinstance(current, AccountAuthenticatedIdentity):
        raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

    if (
        current.simulated is not False
        or current.user_id != principal.user_id
        or current.device_id != principal.device_id
        or current.member_id != principal.member_id
        or current.circle_id != circle_id
        or current.membership_status != "ACTIVE"
        or current.device_status != "ACTIVE"
        or current.circle_trust_status != "TRUSTED"
        or current.verification_access_granted is not True
        or current._session_reference != principal._session_reference
    ):
        raise ProofGenerationError("ACCESS_DENIED")

    if not connection.in_transaction:
        raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")
