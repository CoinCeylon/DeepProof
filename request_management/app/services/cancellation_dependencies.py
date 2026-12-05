
"""
DeepProof - Cancellation Dependencies

Owner: Person 2

Independent dependency contracts for the
request cancellation lifecycle.

Authoritative policy and finalisation
implementations are supplied during integration.
"""

import sqlite3

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol, Any

from request_management.app.models.request import RequestCancellation
from request_management.app.services.submission_service import SubmissionContext

from request_management.app.services.request_creation_dependencies import (
    MembershipLookup,
    CreationMembership,
)

from datetime import datetime


# --------------------------------------------------
# 1. Cancellation policy evaluation
# --------------------------------------------------

@dataclass(frozen=True)
class CancellationEligibility:

    eligible: bool

    reason_code: str

    policy_version: int

    evaluation_id: str

    submission_id: str

    received_at: datetime

    action: str

    request_id: str

    circle_id: str

    member_id: str

    requester_id: str

    expected_sender_id: str

    device_id: str

    stage: str

    authoritative_result: object


class CancellationEligibilityLookup(Protocol):

    def __call__(
        self,
        *,
        submission_id: str,
        received_at: datetime,
        request_id: str,
        request_hash: str,
        circle_id: str,
        member_id: str,
        requester_id: str,
        expected_sender_id: str,
        authenticated_device_id: str,
        policy_version: int,
        connection: sqlite3.Connection,
    ) -> CancellationEligibility:
        ...


# --------------------------------------------------
# 2. Accepted cancellation policy persistence
# --------------------------------------------------

class CancellationPolicyAcceptance(Protocol):

    def __call__(
        self,
        *,
        submission_id: str,
        received_at: datetime,
        accepted_at: datetime,
        eligibility: CancellationEligibility,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> str:
        """
        Persist the accepted cancellation policy decision.

        Preserve the original authoritative eligibility
        result and original submission context.

        Return the authoritative policy decision ID.

        Must use the supplied transaction without
        committing, rolling back or closing it.
        """
        ...


# --------------------------------------------------
# 3. Authoritative finalisation retrieval
# --------------------------------------------------

class CancellationFinalisationLookup(Protocol):

    def __call__(
        self,
        *,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> dict | None:
        """
        Return authoritative persisted finalisation.

        None means genuinely absent.

        Dependency failures must propagate.
        """
        ...


class CancellationRefusalAudit(Protocol):

    def __call__(
        self,
        *,
        eligibility: CancellationEligibility,
    ) -> None:
        """
        Audit an ordinary policy refusal using the
        original authoritative eligibility result.

        Must only be invoked after the acceptance
        transaction has been released.
        """
        ...


class CancellationIdempotencyCheck(Protocol):

    def __call__(
        self,
        *,
        eligibility: CancellationEligibility,
    ) -> bool:
        """
        Determine whether the authoritative policy
        result represents an idempotent cancellation.

        Must not create additional policy records.
        """
        ...


# --------------------------------------------------
# 3A. Accepted policy decision retrieval
# --------------------------------------------------

class CancellationAcceptedPolicyLookup(Protocol):

    def __call__(
        self,
        *,
        submission_id: str,
        connection: sqlite3.Connection,
    ) -> object | None:
        """
        Retrieve an existing authoritative accepted
        policy decision by its original submission ID.

        None represents genuine absence of an
        accepted policy decision.

        Technical, repository and integrity failures
        must propagate to the caller.

        The supplied connection remains caller-owned.

        This operation must not create policy records,
        commit, roll back or close the transaction.

        The authoritative record structure is supplied
        by Person 5 during integration.
        """
        ...


# --------------------------------------------------
# 4. Cancellation dependency container
# --------------------------------------------------

class CancellationAcceptedPolicyValidator(Protocol):

    def __call__(
        self,
        *,
        record: object,
        request: dict[str, Any],
        membership: CreationMembership,
        authenticated_device_id: str,
        submission: SubmissionContext,
        metadata: RequestCancellation,
    ) -> RequestCancellation:
        """
        Validate the original accepted policy record.

        The integration layer owns the authoritative
        record format and validation implementation.

        Return the original cancellation metadata only
        after successful authoritative validation.

        Validation must not modify persisted state or
        terminate the caller-owned transaction.
        """
        ...


@dataclass(frozen=True)
class CancellationDependencies:

    connection_factory: Callable[
        [], sqlite3.Connection
    ]

    membership_lookup: MembershipLookup

    eligibility_lookup: (
        CancellationEligibilityLookup
    )

    policy_acceptance: (
        CancellationPolicyAcceptance
    )

    finalisation_lookup: (
        CancellationFinalisationLookup
    )

    refusal_audit: CancellationRefusalAudit

    idempotency_check: CancellationIdempotencyCheck

    accepted_policy_lookup: (
        CancellationAcceptedPolicyLookup | None
    ) = None

    accepted_policy_validator: (
        CancellationAcceptedPolicyValidator | None
    ) = None

    # Integrated policy acceptance may require precise UTC time.
    # Standalone callers retain the existing seconds-only contract.
    acceptance_clock: Callable[[], datetime] | None = None


# --------------------------------------------------
# 5. Cancellation transaction management
# --------------------------------------------------

class CancellationTransactionError(RuntimeError):
    """Raised when cancellation transaction setup fails."""


@contextmanager
def cancellation_transaction(
    connection_factory: Callable[
        [], sqlite3.Connection
    ],
) -> Iterator[sqlite3.Connection]:
    """
    Own the local cancellation transaction.

    All authoritative cancellation validation,
    policy acceptance and lifecycle persistence
    must use the yielded connection.

    Commit only after successful completion.

    Roll back on failure and close the owned
    connection when processing finishes.
    """

    connection = connection_factory()

    if not isinstance(
        connection,
        sqlite3.Connection,
    ):

        raise CancellationTransactionError(
            "Connection factory must return "
            "a SQLite connection."
        )

    # Do not take ownership of an existing
    # caller-managed transaction.

    if connection.in_transaction:

        raise CancellationTransactionError(
            "Connection factory must return "
            "a fresh connection."
        )

    try:

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        foreign_keys = connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()

        if foreign_keys != (1,) and (
            foreign_keys is None
            or foreign_keys[0] != 1
        ):

            raise CancellationTransactionError(
                "SQLite foreign key enforcement "
                "could not be enabled."
            )

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        yield connection

        if not connection.in_transaction:

            raise CancellationTransactionError(
                "Cancellation transaction was "
                "terminated unexpectedly."
            )

        connection.commit()

    except BaseException:

        if connection.in_transaction:

            connection.rollback()

        raise

    finally:

        connection.close()
