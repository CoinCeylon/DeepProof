"""DeepProof - Independent Request API Dependencies.

Owner: Person 2

Protected endpoints remain unavailable until
authoritative dependencies are configured.
"""

from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
)

from request_management.app.services.cancellation_dependencies import (
    CancellationFinalisationLookup,
)

bearer_scheme = HTTPBearer(
    auto_error=False
)


# --------------------------------------------------
# 1. Authentication dependency
# --------------------------------------------------

def get_authenticated_user_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> str:

    if (
        credentials is None
        or not credentials.credentials.strip()
    ):

        raise HTTPException(
            status_code=401,
            detail={
                "code": "AUTHENTICATION_REQUIRED",
                "message": "Authentication is required.",
            },
            headers={
                "WWW-Authenticate": "Bearer",
            },
        )

    # A bearer token alone does not establish identity.
    # Person 1's authoritative authentication service
    # will replace this dependency during integration.

    raise HTTPException(
        status_code=503,
        detail={
            "code": "AUTHENTICATION_UNAVAILABLE",
            "message": (
                "Authoritative authentication "
                "is not configured."
            ),
        },
    )


# --------------------------------------------------
# 2. Request creation dependency
# --------------------------------------------------

def get_request_creation_dependencies(
) -> CreationDependencies:

    raise HTTPException(
        status_code=503,
        detail={
            "code": "DEPENDENCY_UNAVAILABLE",
            "message": (
                "Request creation dependencies "
                "are not configured."
            ),
        },
    )

# --------------------------------------------------
# Request retrieval dependencies
# --------------------------------------------------

import sqlite3

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from request_management.app.services.request_creation_dependencies import (
    MembershipLookup,
)


class RequesterNameLookup(Protocol):

    def __call__(
        self,
        *,
        user_id: str,
        connection: sqlite3.Connection,
    ) -> str | None:
        ...


class SenderDeviceEligibilityLookup(Protocol):

    def __call__(
        self,
        *,
        user_id: str,
        device_id: str,
        circle_id: str,
        request_id: str,
        policy_version: int,
        connection: sqlite3.Connection,
    ) -> bool:
        ...


@dataclass(frozen=True)
class RequestQueryDependencies:

    connection_factory: Callable[
        [], sqlite3.Connection
    ]

    membership_lookup: MembershipLookup

    requester_name_lookup: RequesterNameLookup

    sender_device_eligibility_lookup: (
        SenderDeviceEligibilityLookup
    )


def get_request_query_dependencies(
) -> RequestQueryDependencies:

    raise HTTPException(
        status_code=503,
        detail={
            "code": "DEPENDENCY_UNAVAILABLE",
            "message": (
                "Request retrieval dependencies "
                "are not configured."
            ),
        },
    )


def get_authenticated_device_id(
    user_id: Annotated[
        str,
        Depends(get_authenticated_user_id),
    ],
) -> str:

    # Must originate from authoritative
    # authenticated device/session context.

    raise HTTPException(
        status_code=503,
        detail={
            "code": "DEVICE_CONTEXT_UNAVAILABLE",
            "message": (
                "Authenticated device context "
                "is not configured."
            ),
        },
    )

# --------------------------------------------------
# Waiting status and early corroboration dependencies
# --------------------------------------------------

from typing import Literal


@dataclass(frozen=True)
class AcceptedCorroboration:

    member_id: str

    response: Literal[
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ]


@dataclass(frozen=True)
class RequestPolicySnapshot:

    policy_version: int

    required_corroborations: int

    early_corroboration_allowed: bool


@dataclass(frozen=True)
class AuthoritativeOutcome:

    request_id: str

    request_hash: str

    policy_version: int

    outcome: str

    reason_code: str

    is_final: bool


class AcceptedCorroborationsLookup(Protocol):

    def __call__(
        self,
        *,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> list[AcceptedCorroboration]:
        ...


class RequestPolicySnapshotLookup(Protocol):

    def __call__(
        self,
        *,
        circle_id: str,
        policy_version: int,
        connection: sqlite3.Connection,
    ) -> RequestPolicySnapshot:
        ...


class AuthoritativeOutcomeLookup(Protocol):

    def __call__(
        self,
        *,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> AuthoritativeOutcome:
        ...


from request_management.app.services.request_creation_dependencies import (
    CreationDependencyError,
)


class RequestFinalisationRequired(CreationDependencyError):
    """An authorised request requires committed finalisation."""


class RequestFinalisationCallback(Protocol):

    def __call__(
        self,
        *,
        request_id: str,
    ) -> None:
        ...


@dataclass(frozen=True)
class RequestStatusDependencies:

    query_dependencies: RequestQueryDependencies

    accepted_corroborations_lookup: (
        AcceptedCorroborationsLookup
    )

    policy_snapshot_lookup: (
        RequestPolicySnapshotLookup
    )

    outcome_lookup: AuthoritativeOutcomeLookup

    cancellation_finalisation_lookup: (
        CancellationFinalisationLookup | None
    ) = None

    finalisation_callback: (
        RequestFinalisationCallback | None
    ) = None


def get_request_status_dependencies(
) -> RequestStatusDependencies:

    raise HTTPException(
        status_code=503,
        detail={
            "code": "DEPENDENCY_UNAVAILABLE",
            "message": (
                "Authoritative request status "
                "dependencies are not configured."
            ),
        },
    )

# --------------------------------------------------
# Cancellation dependencies
# --------------------------------------------------

from request_management.app.services.cancellation_dependencies import (
    CancellationDependencies,
)


def get_request_cancellation_dependencies(
) -> CancellationDependencies:

    raise HTTPException(
        status_code=503,
        detail={
            "code": "DEPENDENCY_UNAVAILABLE",
            "message": (
                "Authoritative cancellation "
                "dependencies are not configured."
            ),
        },
    )