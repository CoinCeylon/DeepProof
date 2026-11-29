import sqlite3

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class EligibilityResult:

    eligible: bool
    reason_code: str
    policy_version: int
    proof_status: str | None
    policy_decision_id: str | None


@dataclass(frozen=True)
class PolicyDecisionRecord:

    policy_decision_id: str
    request_id: str
    circle_id: str
    member_id: str
    device_id: str
    action: str
    eligible: bool
    reason_code: str
    policy_version: int
    proof_status: str | None
    verification_mode: str | None
    evaluated_at: str
    received_at: str | None
    accepted_at: str | None


class PolicyService(Protocol):

    def check_eligibility(
        self,
        *,
        circle_id: str,
        member_id: str,
        action: str,
        requester_id: str | None = None,
        request_id: str | None = None,
        expected_sender_id: str | None = None,
        device_id: str | None = None,
        proof: object | None = None,
        connection: sqlite3.Connection | None = None,
    ) -> EligibilityResult:
        ...

    def get_policy_decision(
        self,
        policy_decision_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> PolicyDecisionRecord | None:
        ...

    def record_policy_acceptance(
        self,
        *,
        policy_decision_id: str,
        received_at: str,
        accepted_at: str,
        connection: sqlite3.Connection,
    ) -> None:
        """
        Persist acceptance metadata for an eligible
        policy decision within the caller's transaction.

        Must not independently commit, roll back,
        or close the supplied connection.

        Existing accepted metadata must not be
        overwritten with different values.
        """
        ...