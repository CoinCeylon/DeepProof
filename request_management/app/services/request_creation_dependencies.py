
"""DeepProof - Independent request creation dependencies."""

import sqlite3

from collections.abc import Callable, Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol


class CreationDependencyError(RuntimeError):
    pass


class CreationForbiddenError(PermissionError):
    pass


class CreationConflictError(ValueError):
    pass


@dataclass(frozen=True)
class CreationEligibility:
    eligible: bool
    reason_code: str
    policy_version: int | None


@dataclass(frozen=True)
class CreationMembership:
    member_id: str
    user_id: str
    circle_id: str
    active: bool


class MembershipLookup(Protocol):

    def __call__(
        self,
        *,
        circle_id: str,
        user_id: str,
        connection: sqlite3.Connection | None,
    ) -> CreationMembership | None:
        ...


class EligibilityLookup(Protocol):

    def __call__(
        self,
        *,
        circle_id: str,
        member_id: str,
        action: str,
        requester_id: str,
        policy_version: int | None,
        connection: sqlite3.Connection | None,
    ) -> CreationEligibility:
        ...


@dataclass(frozen=True)
class CreationDependencies:

    connection_factory: Callable[
        [], sqlite3.Connection
    ]

    membership_lookup: MembershipLookup

    eligibility_lookup: EligibilityLookup

    allowed_request_types: Collection[str]

    supported_currencies: Collection[str]

    recipient_required_types: Collection[str]

    session_validator: Callable[..., None] | None = None


@contextmanager
def creation_transaction(
    connection_factory: Callable[
        [], sqlite3.Connection
    ],
) -> Iterator[sqlite3.Connection]:

    connection = connection_factory()

    try:

        if connection.in_transaction:

            raise CreationDependencyError(
                "Connection factory must return "
                "a fresh connection."
            )

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        yield connection

        connection.commit()

    except BaseException:

        connection.rollback()

        raise

    finally:

        connection.close()
