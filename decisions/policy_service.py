import sqlite3
from datetime import datetime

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
    evaluated_at: datetime
    received_at: datetime
    accepted_at: datetime
    submission_id: str | None = None
    decision: str | None = None
    request_hash: str = ""
    response: str | None = None
    proof_ref: str | None = None
    proof_digest: str | None = None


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
        decision: str,
        submission_id: str,
        received_at: datetime,
        connection: sqlite3.Connection | None = None,
    ) -> EligibilityResult:
        ...

    def get_policy_decision(
        self,
        policy_decision_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> PolicyDecisionRecord | None:
        ...

    def record_accepted_policy_decision(
        self, *, connection: sqlite3.Connection,
        result: EligibilityResult, received_at: datetime,
        accepted_at: datetime,
    ) -> PolicyDecisionRecord:
        ...
