"""Integration boundaries for account membership activation.

The consolidated application supplies authoritative Person 5
policy and credential provisioning callbacks.

Callbacks must reuse the supplied connection without
committing, rolling back or closing the caller's transaction.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import Callable
from uuid import uuid4

from app import clock
from app import membership_service


CREDENTIAL_VALIDITY_DAYS = 365


class CredentialProvisioningUnavailable(RuntimeError):
    """Explicit recoverable credential provisioning failure."""


@dataclass(frozen=True)
class OnboardingHooks:
    initialize_circle_policy: Callable
    provision_credential: Callable

    def __post_init__(self):
        if not callable(self.initialize_circle_policy):
            raise TypeError(
                "Authoritative policy initializer required."
            )

        if not callable(self.provision_credential):
            raise TypeError(
                "Authoritative credential provisioner required."
            )


def _require_transaction(connection):
    if not connection.in_transaction:
        raise RuntimeError(
            "Active caller-owned transaction required."
        )


def initialize_new_circle_policy(
    *,
    hooks,
    circle_id,
    creator_member_id,
    connection,
):
    """Initialize mandatory policy using the caller's transaction."""

    _require_transaction(connection)

    if not isinstance(hooks, OnboardingHooks):
        raise TypeError("Onboarding hooks required.")

    creator = membership_service.get_member_by_id(
        creator_member_id,
        connection=connection,
    )

    if (
        creator is None
        or creator["circleId"] != circle_id
        or creator["status"] != "ACTIVE"
        or "CIRCLE_ADMIN" not in creator["roles"]
        or "MANAGE_CIRCLE_POLICY"
            not in creator["permissions"]
    ):
        raise RuntimeError(
            "Invalid circle creator membership."
        )

    hooks.initialize_circle_policy(
        circle_id=circle_id,
        creator_member_id=creator_member_id,
        connection=connection,
    )

    _require_transaction(connection)


def provision_activated_member(
    *,
    hooks,
    member_id,
    connection,
):
    """Attempt credential provisioning for an eligible member.

    An explicitly recoverable provisioning failure rolls back
    only the provisioning savepoint.

    Unexpected failures must propagate to the outer transaction.
    """

    _require_transaction(connection)

    if not isinstance(hooks, OnboardingHooks):
        raise TypeError("Onboarding hooks required.")

    member = membership_service.get_member_by_id(
        member_id,
        connection=connection,
    )

    if (
        member is None
        or member["status"] != "ACTIVE"
        or "MEMBER" not in member["roles"]
        or "CORROBORATE_REQUEST"
            not in member["permissions"]
    ):
        raise RuntimeError(
            "Member is not eligible for credential provisioning."
        )

    expires_at = clock.now() + timedelta(
        days=CREDENTIAL_VALIDITY_DAYS
    )

    savepoint = "onboarding_" + uuid4().hex

    connection.execute(
        f"SAVEPOINT {savepoint}"
    )

    try:
        hooks.provision_credential(
            connection=connection,
            member_id=member_id,
            expires_at=expires_at,
        )

        _require_transaction(connection)

    except CredentialProvisioningUnavailable:
        connection.execute(
            f"ROLLBACK TO SAVEPOINT {savepoint}"
        )

        connection.execute(
            f"RELEASE SAVEPOINT {savepoint}"
        )

        return False

    except BaseException:
        connection.execute(
            f"ROLLBACK TO SAVEPOINT {savepoint}"
        )

        connection.execute(
            f"RELEASE SAVEPOINT {savepoint}"
        )

        raise

    connection.execute(
        f"RELEASE SAVEPOINT {savepoint}"
    )

    return True
