# Shared types, reason codes and user-facing messages for the policy service.
from __future__ import annotations

import copy
import re
import uuid
from types import MappingProxyType

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, FrozenSet, Mapping, Optional

from ..models.proof import ProofContextBinding, ProofVerificationResult
from ..models.proof import proof_digest as _compute_proof_digest

_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


def _is_sha256_hex(value: Any) -> bool:
    # True for exactly 64 lowercase hex characters. This only checks the format. Whether the
    # digest really matches the data underneath is up to the verification process.
    return isinstance(value, str) and _SHA256_PATTERN.fullmatch(value) is not None


def _is_submission_id(value: Any) -> bool:
    # Checks the agreed sub_<lowercase UUID4> submission ID format.
    if not isinstance(value, str) or not value.startswith("sub_"):
        return False

    raw_uuid = value[4:]

    try:
        parsed = uuid.UUID(raw_uuid, version=4)
    except (ValueError, AttributeError):
        return False

    return str(parsed) == raw_uuid


class DependencyUnavailable(Exception):
    # Raised by the membership / device / request adapters when data can't be READ (service
    # down, inconsistent data). Never used for "record not found", and never wrapped around
    # sqlite errors. Database errors have to propagate so the caller's transaction rolls back.
    pass


class InconsistentRecord(DependencyUnavailable):
    # A stored record that can't be trusted (e.g. naive or reversed timestamps). It's handled
    # as a fail-closed DEPENDENCY_UNAVAILABLE refusal, not a crash, and never as success.
    pass


class Action:
    SELECT_EXPECTED_SENDER = "SELECT_EXPECTED_SENDER"
    DIRECT_SENDER_RESPONSE = "DIRECT_SENDER_RESPONSE"
    CORROBORATE = "CORROBORATE"
    CANCEL_REQUEST = "CANCEL_REQUEST"
    ALL = frozenset({
        SELECT_EXPECTED_SENDER,
        DIRECT_SENDER_RESPONSE,
        CORROBORATE,
        CANCEL_REQUEST,
    })


class Decision:
    # The direct decision made by the expected sender.
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    ALL = frozenset({
        CONFIRMED,
        REJECTED,
    })


class CorroborationResponse:
    # The response an eligible corroborator submits.
    SUPPORTS_REQUEST = "SUPPORTS_REQUEST"
    RAISES_CONCERN = "RAISES_CONCERN"
    ALL = frozenset({
        SUPPORTS_REQUEST,
        RAISES_CONCERN,
    })


class RequestOutcome:
    # The final outcome of a verification request.
    DIRECTLY_AUTHORISED = "DIRECTLY_AUTHORISED"
    REJECTED = "REJECTED"
    CORROBORATED_NOT_AUTHORISED = "CORROBORATED_NOT_AUTHORISED"
    UNVERIFIED = "UNVERIFIED"
    ALL = frozenset({
        DIRECTLY_AUTHORISED,
        REJECTED,
        CORROBORATED_NOT_AUTHORISED,
        UNVERIFIED,
    })


def validate_action_outcome(
    action: Optional[str],
    decision: Optional[str],
    response: Optional[str],
    *,
    required: bool,
) -> None:
    # Check the outcome fields against the policy action.
    #
    # - DIRECT_SENDER_RESPONSE takes a decision only.
    # - CORROBORATE takes a response only.
    # - SELECT_EXPECTED_SENDER and CANCEL_REQUEST take neither.
    #
    # required=True means the outcome that applies must be present. required=False allows a
    # missing outcome, for preliminary evaluations and historical records.
    if decision is not None and (
        not isinstance(decision, str) or decision not in Decision.ALL
    ):
        raise ValueError("Invalid sender decision")

    if response is not None and (
        not isinstance(response, str)
        or response not in CorroborationResponse.ALL
    ):
        raise ValueError("Invalid corroboration response")

    if action is None:
        if decision is not None or response is not None:
            raise ValueError("An outcome cannot be supplied without an action")
        return

    if not isinstance(action, str) or action not in Action.ALL:
        raise ValueError("Invalid action")

    if action == Action.DIRECT_SENDER_RESPONSE:
        if response is not None:
            raise ValueError(
                "Direct sender responses must not contain a corroboration response"
            )
        if required and decision is None:
            raise ValueError("Direct sender responses require CONFIRMED or REJECTED")
    elif action == Action.CORROBORATE:
        if decision is not None:
            raise ValueError(
                "Corroboration actions must not contain a sender decision"
            )
        if required and response is None:
            raise ValueError(
                "Corroboration actions require SUPPORTS_REQUEST or RAISES_CONCERN"
            )
    else:
        if decision is not None or response is not None:
            raise ValueError(
                f"{action} must not contain a sender decision or corroboration response"
            )


class MembershipStatus:
    INVITED = "INVITED"
    INVITATION_ACCEPTED = "INVITATION_ACCEPTED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    REMOVED = "REMOVED"
    INVITATION_EXPIRED = "INVITATION_EXPIRED"


class Role:
    CIRCLE_ADMIN = "CIRCLE_ADMIN"
    MEMBER = "MEMBER"
    CORROBORATOR = "CORROBORATOR"


class Permission:
    # Person 5 policy permissions.
    INVITE_MEMBER = "INVITE_MEMBER"
    APPROVE_MEMBER = "APPROVE_MEMBER"
    REMOVE_MEMBER = "REMOVE_MEMBER"
    SUSPEND_MEMBER = "SUSPEND_MEMBER"
    DESIGNATE_CORROBORATOR = "DESIGNATE_CORROBORATOR"
    MODIFY_CIRCLE_POLICY = "MODIFY_CIRCLE_POLICY"
    CORROBORATE_REQUEST = "CORROBORATE_REQUEST"

    # Additional permissions supplied by Person 1.
    # These remain distinct and are not aliases.
    APPROVE_MEMBERSHIP = "APPROVE_MEMBERSHIP"
    MANAGE_MEMBER_ROLES = "MANAGE_MEMBER_ROLES"
    MANAGE_CIRCLE_POLICY = "MANAGE_CIRCLE_POLICY"

VALID_ROLES = frozenset({
    Role.CIRCLE_ADMIN,
    Role.MEMBER,
    Role.CORROBORATOR,
})


VALID_PERMISSIONS = frozenset({
    Permission.INVITE_MEMBER,
    Permission.APPROVE_MEMBER,
    Permission.REMOVE_MEMBER,
    Permission.SUSPEND_MEMBER,
    Permission.DESIGNATE_CORROBORATOR,
    Permission.MODIFY_CIRCLE_POLICY,
    Permission.CORROBORATE_REQUEST,
    Permission.APPROVE_MEMBERSHIP,
    Permission.MANAGE_MEMBER_ROLES,
    Permission.MANAGE_CIRCLE_POLICY,
})


class Reason:
    # Success
    ELIGIBLE_SENDER = "ELIGIBLE_SENDER"
    ELIGIBLE_CORROBORATOR = "ELIGIBLE_CORROBORATOR"
    ELIGIBLE_CANCELLATION = "ELIGIBLE_CANCELLATION"
    # Refusals, roughly in the order they're checked
    NOT_A_MEMBER = "NOT_A_MEMBER"
    WRONG_CIRCLE = "WRONG_CIRCLE"
    MEMBER_NOT_ACTIVE = "MEMBER_NOT_ACTIVE"
    IS_REQUESTER = "IS_REQUESTER"
    IS_EXPECTED_SENDER = "IS_EXPECTED_SENDER"
    NOT_EXPECTED_SENDER = "NOT_EXPECTED_SENDER"
    NOT_DESIGNATED = "NOT_DESIGNATED"
    NOT_CORROBORATOR = "NOT_CORROBORATOR"
    MISSING_CORROBORATION_PERMISSION = "MISSING_CORROBORATION_PERMISSION"
    SENDER_NOT_ELIGIBLE = "SENDER_NOT_ELIGIBLE"
    NO_TRUSTED_DEVICE = "NO_TRUSTED_DEVICE"
    DEVICE_NOT_TRUSTED = "DEVICE_NOT_TRUSTED"
    DUPLICATE_MEMBER = "DUPLICATE_MEMBER"
    DECISION_ALREADY_ACCEPTED = "DECISION_ALREADY_ACCEPTED"
    # Corroboration outcome reasons
    THRESHOLD_MET = "THRESHOLD_MET"
    CORROBORATION_CONFLICT = "CORROBORATION_CONFLICT"
    CORROBORATION_CONCERN = "CORROBORATION_CONCERN"
    THRESHOLD_NOT_MET = "THRESHOLD_NOT_MET"
    NO_CORROBORATION = "NO_CORROBORATION"
    REQUEST_EXPIRED = "REQUEST_EXPIRED"
    CORROBORATION_LOCKED = "CORROBORATION_LOCKED"
    PROOF_REQUIRED = "PROOF_REQUIRED"
    PROOF_INVALID = "PROOF_INVALID"
    PROOF_WRONG_CONTEXT = "PROOF_WRONG_CONTEXT"
    PROOF_STALE = "PROOF_STALE"
    REQUEST_CONTEXT_MISMATCH = "REQUEST_CONTEXT_MISMATCH"
    VERIFIER_UNAVAILABLE = "VERIFIER_UNAVAILABLE"
    REQUEST_NOT_DELIVERED = "REQUEST_NOT_DELIVERED"
    CHALLENGE_NOT_ISSUED = "CHALLENGE_NOT_ISSUED"
    REQUEST_CANCELLED = "REQUEST_CANCELLED"
    CANCELLATION_NOT_ALLOWED = "CANCELLATION_NOT_ALLOWED"
    # Lookup / configuration failures
    REQUEST_NOT_FOUND = "REQUEST_NOT_FOUND"
    POLICY_NOT_FOUND = "POLICY_NOT_FOUND"
    POLICY_VERSION_CHANGED = "POLICY_VERSION_CHANGED"
    DEPENDENCY_UNAVAILABLE = "DEPENDENCY_UNAVAILABLE"


USER_MESSAGES = {
    Reason.ELIGIBLE_SENDER: "",
    Reason.ELIGIBLE_CORROBORATOR: "",
    Reason.ELIGIBLE_CANCELLATION: "",
    Reason.NOT_A_MEMBER: "You are not a member of this circle.",
    Reason.WRONG_CIRCLE: "You do not belong to the circle associated with this request.",
    Reason.MEMBER_NOT_ACTIVE: "Your membership is not active.",
    Reason.IS_REQUESTER: "You cannot respond to your own request.",
    Reason.IS_EXPECTED_SENDER: "The sender cannot corroborate their own request.",
    Reason.NOT_EXPECTED_SENDER: "You are not the expected sender for this request.",
    Reason.NOT_DESIGNATED: "You have not been designated to respond to requests.",
    Reason.NOT_CORROBORATOR: "You are not designated as a corroborator.",
    Reason.MISSING_CORROBORATION_PERMISSION: "You do not have permission to corroborate this request.",
    Reason.SENDER_NOT_ELIGIBLE: "The selected sender is not eligible for this request.",
    Reason.NO_TRUSTED_DEVICE: "This member does not have a currently trusted device.",
    Reason.DEVICE_NOT_TRUSTED: "This device is no longer trusted.",
    Reason.DUPLICATE_MEMBER: "You have already responded to this request.",
    Reason.DECISION_ALREADY_ACCEPTED: "The sender has already decided this request.",
    Reason.THRESHOLD_MET: "The required number of corroborators supported this request, but this does not mean the sender directly authorised it.",
    Reason.CORROBORATION_CONFLICT: "The corroboration responses conflict, so the request could not be verified through corroboration.",
    Reason.CORROBORATION_CONCERN: "A corroborator raised a concern about this request.",
    Reason.THRESHOLD_NOT_MET: "The required number of eligible corroborators did not respond.",
    Reason.NO_CORROBORATION: "No accepted corroboration responses were available.",
    Reason.REQUEST_EXPIRED: "This request has expired.",
    Reason.CORROBORATION_LOCKED: "Corroboration is not currently available.",
    Reason.PROOF_REQUIRED: "A valid eligibility proof is required.",
    Reason.PROOF_INVALID: "Your eligibility proof could not be accepted.",
    Reason.PROOF_WRONG_CONTEXT: "Your proof does not match this request or challenge.",
    Reason.PROOF_STALE: "Your verification result is invalid, modified, expired, or too old. Please try again.",
    Reason.REQUEST_CONTEXT_MISMATCH: "The supplied request information does not match the original request.",
    Reason.VERIFIER_UNAVAILABLE: "Verification could not be completed. Please try again.",
    Reason.REQUEST_NOT_DELIVERED: "This request is no longer available for a new response.",
    Reason.CHALLENGE_NOT_ISSUED: "This challenge is no longer available for a new response.",
    Reason.REQUEST_CANCELLED: "This request has been cancelled.",
    Reason.CANCELLATION_NOT_ALLOWED: "You are not authorised to cancel this request.",
    Reason.REQUEST_NOT_FOUND: "This request could not be found.",
    Reason.POLICY_NOT_FOUND: "The circle policy could not be found.",
    Reason.POLICY_VERSION_CHANGED: "The circle policy changed. Please try again.",
    Reason.DEPENDENCY_UNAVAILABLE: "A required service is temporarily unavailable. Please try again.",
}


@dataclass(frozen=True)
class MemberRecord:
    member_id: str
    circle_id: str
    user_id: str
    status: str
    roles: FrozenSet[str]
    permissions: FrozenSet[str]

    def __post_init__(self) -> None:
        for name in ("member_id", "circle_id", "user_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        if not isinstance(self.status, str):
            raise ValueError("status must be a string")

        if self.status not in {
            MembershipStatus.INVITED,
            MembershipStatus.INVITATION_ACCEPTED,
            MembershipStatus.PENDING_APPROVAL,
            MembershipStatus.ACTIVE,
            MembershipStatus.SUSPENDED,
            MembershipStatus.REMOVED,
            MembershipStatus.INVITATION_EXPIRED,
        }:
            raise ValueError("Invalid membership status")

        if not isinstance(self.roles, frozenset):
            raise ValueError("roles must be a frozenset")

        if not isinstance(self.permissions, frozenset):
            raise ValueError("permissions must be a frozenset")

        if not self.roles.issubset(VALID_ROLES):
            raise ValueError("Member record contains an invalid role")

        if not self.permissions.issubset(VALID_PERMISSIONS):
            raise ValueError("Member record contains an invalid permission")

class EvaluationStage:
    PRELIMINARY = "PRELIMINARY"
    TRANSACTIONAL = "TRANSACTIONAL"
    ALL = frozenset({PRELIMINARY, TRANSACTIONAL})


class TransactionOutcome:
    NOT_APPLICABLE = "NOT_APPLICABLE"
    COMMITTED = "COMMITTED"
    ROLLED_BACK = "ROLLED_BACK"
    ALL = frozenset({
        NOT_APPLICABLE,
        COMMITTED,
        ROLLED_BACK,
    })

@dataclass(frozen=True)
class RequestContext:
    request_id: str
    circle_id: str
    requester_id: str
    expected_sender_id: str
    request_hash: str
    policy_version: int
    challenge_id: str
    challenge_commitment: str
    created_at: datetime
    expires_at: datetime
    request_status: str
    challenge_state: str
    early_corroboration_requested_at: Optional[datetime] = None
    accepted_corroborator_ids: FrozenSet[str] = frozenset()
    sender_decision_accepted: bool = False

    def __post_init__(self) -> None:
        # The policy service depends on these values for its expiry and unlock decisions.
        for name in ("request_id", "circle_id", "requester_id", "expected_sender_id",
                     "request_hash", "challenge_id", "challenge_commitment"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise InconsistentRecord(f"{name} must be a non-empty string")
        for name in ("request_hash", "challenge_commitment"):
            if not _is_sha256_hex(getattr(self, name)):
                raise InconsistentRecord(f"{name} must be a SHA-256 hex digest")
        if type(self.policy_version) is not int or self.policy_version <= 0:
            raise InconsistentRecord("policy_version must be a positive integer")
        stamps = {"created_at": self.created_at, "expires_at": self.expires_at}
        if self.early_corroboration_requested_at is not None:
            stamps["early_corroboration_requested_at"] = self.early_corroboration_requested_at
        for name, value in stamps.items():
            if not isinstance(value, datetime):
                raise InconsistentRecord(f"{name} must be a datetime")
            if value.tzinfo is None or value.utcoffset() is None:
                raise InconsistentRecord(f"{name} must be timezone-aware")
        if self.expires_at <= self.created_at:
            raise InconsistentRecord("expires_at must be later than created_at")

        if self.early_corroboration_requested_at is not None:
            if not (
                self.created_at
                <= self.early_corroboration_requested_at
                < self.expires_at
            ):
                raise InconsistentRecord(
                    "early_corroboration_requested_at must be within the request lifetime"
                )

        for name, value in (
            ("request_status", self.request_status),
            ("challenge_state", self.challenge_state),
        ):
            if not isinstance(value, str) or not value.strip():
                raise InconsistentRecord(f"{name} must be a non-empty string")

        if not isinstance(self.accepted_corroborator_ids, frozenset):
            raise InconsistentRecord(
                "accepted_corroborator_ids must be a frozenset"
            )

        for member_id in self.accepted_corroborator_ids:
            if not isinstance(member_id, str) or not member_id.strip():
                raise InconsistentRecord(
                    "accepted_corroborator_ids contains an invalid member ID"
                )

        if not isinstance(self.sender_decision_accepted, bool):
            raise InconsistentRecord(
                "sender_decision_accepted must be a boolean"
            )

        if self.request_status not in {
            "created",
            "delivered",
            "confirmed",
            "rejected",
            "expired",
            "cancelled",
        }:
            raise InconsistentRecord(
                f"unknown request_status: {self.request_status!r}"
            )

        if self.challenge_state not in {
            "issued",
            "used",
            "expired",
            "cancelled",
        }:
            raise InconsistentRecord(
                f"unknown challenge_state: {self.challenge_state!r}"
            )

        if (
            self.request_status == "cancelled"
            and self.challenge_state != "cancelled"
        ):
            raise InconsistentRecord(
                "A cancelled request must have a cancelled challenge"
            )

        if (
            self.challenge_state == "cancelled"
            and self.request_status != "cancelled"
        ):
            raise InconsistentRecord(
                "A cancelled challenge must belong to a cancelled request"
            )


@dataclass(frozen=True)
class EligibilityResult:
    # Output of check_eligibility. Nothing in here has been saved.
    eligible: bool
    reason_code: str
    policy_version: Optional[int]
    action: Optional[str] = None
    request_id: Optional[str] = None
    circle_id: Optional[str] = None
    member_id: Optional[str] = None
    requester_id: Optional[str] = None
    expected_sender_id: Optional[str] = None
    device_id: Optional[str] = None
    request_hash: Optional[str] = None
    proof_status: Optional[str] = None
    verification_mode: Optional[str] = None
    proof_ref: Optional[str] = None
    proof_digest: Optional[str] = None
    evaluated_at: Optional[datetime] = None
    received_at: Optional[datetime] = None
    # PRELIMINARY: the first evaluation (including the first proof-verification stage).
    # TRANSACTIONAL: the final re-evaluation inside the active acceptance transaction.
    # Only check_eligibility sets this, and it's covered by the authenticity seal.
    stage: str = EvaluationStage.PRELIMINARY
    # The bound verifier result, kept so stage 2 of the two-stage flow can reuse it.
    verification: Optional[ProofVerificationResult] = field(default=None, repr=False, compare=False)
    # Authenticity seal, set only by check_eligibility. Saving refuses results without a valid seal.
    _seal: str = field(default="", repr=False, compare=False)

    evaluation_id: str = field(default_factory=lambda: "evaluation_" + uuid.uuid4().hex)
    expires_at: Optional[datetime] = None
    # The original sub_<UUID4> submission ID (made at the API boundary and kept across
    # retries). Optional here because SELECT_EXPECTED_SENDER isn't an HTTP decision
    # submission. check_eligibility requires it for request-specific actions. Covered by the
    # authenticity seal.
    submission_id: Optional[str] = None
    # The outcome supplied with the submission. Direct sender actions use decision and
    # corroboration actions use response. Optional because an evaluation can happen before
    # (or without) an outcome.
    decision: Optional[str] = None
    response: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.evaluation_id, str) or not self.evaluation_id.strip():
            raise ValueError("evaluation_id must be a non-empty string")

        if not isinstance(self.stage, str) or self.stage not in EvaluationStage.ALL:
            raise ValueError("Invalid evaluation stage")

        if type(self.eligible) is not bool:
            raise ValueError("eligible must be a boolean")

        if not isinstance(self.reason_code, str) or not self.reason_code.strip():
            raise ValueError("reason_code must be a non-empty string")

        if self.action is not None and (
            not isinstance(self.action, str) or self.action not in Action.ALL
        ):
            raise ValueError("Invalid eligibility action")

        if self.policy_version is not None and (
            type(self.policy_version) is not int or self.policy_version <= 0
        ):
            raise ValueError("policy_version must be a positive integer")

        for name in ("request_id", "circle_id", "member_id"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"{name} must be None or a non-empty string")

        for name in ("evaluated_at", "received_at"):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, datetime):
                    raise ValueError(f"{name} must be a datetime")
                if value.tzinfo is None or value.utcoffset() is None:
                    raise ValueError(f"{name} must be timezone-aware")

        if self.verification is not None and not isinstance(
            self.verification, ProofVerificationResult
        ):
            raise ValueError("verification must be a ProofVerificationResult")

        for name in ("requester_id", "expected_sender_id"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"{name} must be None or a non-empty string")

        for name in (
            "device_id",
            "request_hash",
            "proof_status",
            "verification_mode",
            "proof_ref",
            "proof_digest",
        ):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"{name} must be None or a non-empty string")

        for name in ("request_hash", "proof_digest"):
            value = getattr(self, name)
            if value is not None and not _is_sha256_hex(value):
                raise ValueError(f"{name} must be None or a SHA-256 hex digest")

        if self.expires_at is not None:
            if not isinstance(self.expires_at, datetime):
                raise ValueError("expires_at must be a datetime")

            if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
                raise ValueError("expires_at must be timezone-aware")

        if self.action in {Action.DIRECT_SENDER_RESPONSE, Action.CORROBORATE,
                   Action.CANCEL_REQUEST,
}:
            if not _is_submission_id(self.submission_id):
                raise ValueError(
                    "Accepted request decisions require a valid submission_id"
                )
        elif self.submission_id is not None and not _is_submission_id(
            self.submission_id
        ):
            raise ValueError("submission_id must be None or a valid submission ID")

        # required=False: an evaluation can fail before a decision or response is supplied.
        validate_action_outcome(
            self.action,
            self.decision,
            self.response,
            required=False,
        )

    @property
    def user_message(self) -> str:
        return USER_MESSAGES.get(self.reason_code, "The requested action could not be completed.")



@dataclass(frozen=True)
class StoredProofRecord:
    # Durable record of an original proof submission and its Stage 1 verification history.
    #
    # Immutable. The verification outcome is kept as ordinary historical fields, NOT as a
    # ProofVerificationResult. That type carries a process-local issuer token, so an instance
    # can't be rebuilt from the database after a restart, and a loaded record is history
    # only. Stage 2 does not call the verifier again. It reuses the Stage 1 result held in
    # memory by the policy service and re-checks every other condition inside the acceptance
    # transaction. If that result is missing (for example after a restart) or too old, Stage 2
    # returns PROOF_STALE and the member retries.
    #
    # Only successful Stage 1 verifications are stored.
    submission_id: str
    proof_ref: str
    received_at: datetime
    proof: str
    proof_digest: str
    verification_status: str
    verification_mode: str
    verified_at: datetime
    context_binding: ProofContextBinding
    context_digest: Optional[str] = None
    verifier_key_sha256: Optional[str] = None

    def __post_init__(self) -> None:
        if not _is_submission_id(self.submission_id):
            raise ValueError("submission_id must be a valid submission ID")

        for name in ("proof_ref", "proof", "verification_mode"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        if self.verification_status != "VERIFIED":
            raise ValueError(
                "Stored proof records must represent successful Stage 1 verification"
            )

        if not _is_sha256_hex(self.proof_digest):
            raise ValueError("proof_digest must be a SHA-256 hex digest")

        # The digest has to be the one for the exact stored proof string.
        from .proof import bound_proof_digest

        if not isinstance(self.context_binding, ProofContextBinding):
            raise ValueError("Invalid proof context binding")

        if self.proof_digest != bound_proof_digest(
            self.proof, self.context_binding
        ):
            raise ValueError("proof_digest does not match the stored proof")

        if not isinstance(self.context_binding, ProofContextBinding):
            raise ValueError("context_binding must be a ProofContextBinding")

        if self.context_binding.context_version == 1:
            from ..midnight.context import context_digest
            from ..midnight.proof_engine import VERIFIER_KEY_SHA256

            if self.context_digest != context_digest(
                self.context_binding.as_context()
            ):
                raise ValueError("Stored context digest mismatch")

            if self.verifier_key_sha256 != VERIFIER_KEY_SHA256:
                raise ValueError("Untrusted verifier key")

            if self.verification_mode != "REAL_MIDNIGHT":
                raise ValueError("Invalid native verification mode")

        elif (
            self.context_digest is not None
            or self.verifier_key_sha256 is not None
        ):
            raise ValueError("Unexpected legacy verification metadata")

        for name in ("received_at", "verified_at"):
            value = getattr(self, name)

            if not isinstance(value, datetime):
                raise ValueError(f"{name} must be a datetime")

            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{name} must be timezone-aware")

        if self.verified_at < self.received_at:
            raise ValueError("verified_at cannot be earlier than received_at")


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
    evaluated_at: datetime
    received_at: datetime
    accepted_at: datetime
    proof_status: Optional[str] = None
    verification_mode: Optional[str] = None
    proof_ref: Optional[str] = None
    proof_digest: Optional[str] = None
    request_hash: str = ""
    # Optional on the model so old rows can still be read. The repository requires it for
    # every newly accepted decision.
    submission_id: Optional[str] = None
    # The outcome of the accepted action. Optional on the model so old rows (which have no
    # outcome columns) stay readable. The repository requires the outcome that applies for
    # every NEWLY accepted decision.
    decision: Optional[str] = None
    response: Optional[str] = None

    def __post_init__(self) -> None:
        for name in (
            "policy_decision_id", "request_id", "circle_id",
            "member_id", "device_id", "action", "reason_code"
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        # SELECT_EXPECTED_SENDER is a preliminary eligibility action, never an accepted decision.
        if self.action not in {
            Action.DIRECT_SENDER_RESPONSE,
            Action.CORROBORATE,
            Action.CANCEL_REQUEST,
        }:
            raise ValueError("Invalid accepted decision action")

        if type(self.eligible) is not bool or self.eligible is not True:
            raise ValueError("A policy decision record must represent an eligible action")

        if type(self.policy_version) is not int or self.policy_version <= 0:
            raise ValueError("policy_version must be a positive integer")

        if self.reason_code not in {
            Reason.ELIGIBLE_SENDER,
            Reason.ELIGIBLE_CORROBORATOR,
            Reason.ELIGIBLE_CANCELLATION,
        }:
            raise ValueError("Invalid successful decision reason")

        for name in ("evaluated_at", "received_at", "accepted_at"):
            value = getattr(self, name)
            if not isinstance(value, datetime):
                raise ValueError(f"{name} must be a datetime")
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{name} must be timezone-aware")

        if not isinstance(self.request_hash, str) or not self.request_hash.strip():
            raise ValueError("request_hash must be a non-empty string")

        if not _is_sha256_hex(self.request_hash):
            raise ValueError("request_hash must be a SHA-256 hex digest")

        if self.proof_digest is not None and not _is_sha256_hex(self.proof_digest):
            raise ValueError("proof_digest must be None or a SHA-256 hex digest")

        for name in ("proof_status", "verification_mode", "proof_ref", "proof_digest"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"{name} must be None or a non-empty string")

        if self.submission_id is not None and not _is_submission_id(
            self.submission_id
        ):
            raise ValueError("submission_id must be None or a valid submission ID")

        if self.action == Action.DIRECT_SENDER_RESPONSE:
            if self.reason_code != Reason.ELIGIBLE_SENDER:
                raise ValueError("Direct sender decisions require ELIGIBLE_SENDER")

            if any(
                value is not None
                for value in (
                    self.proof_status,
                    self.verification_mode,
                    self.proof_ref,
                    self.proof_digest,
                )
            ):
                raise ValueError(
                    "Direct sender decisions must not contain corroboration proof details"
                )

        if self.action == Action.CORROBORATE:
            if self.reason_code != Reason.ELIGIBLE_CORROBORATOR:
                raise ValueError("Corroboration decisions require ELIGIBLE_CORROBORATOR")

            if self.proof_status != "VERIFIED":
                raise ValueError(
                    "Corroboration decisions require VERIFIED proof status"
                )

            # proof_ref is the shared reference agreed with Person 4. It has to come from
            # the trusted backend verification result, never straight from frontend input.
            if (
                not self.verification_mode
                or not self.proof_digest
                or not self.proof_ref
            ):
                raise ValueError(
                    "Corroboration decisions require verification mode, proof reference and proof digest"
                )

        if self.action == Action.CANCEL_REQUEST:
            if self.reason_code != Reason.ELIGIBLE_CANCELLATION:
                raise ValueError(
                    "Cancellation decisions require ELIGIBLE_CANCELLATION"
                )

            if any(
                value is not None
                for value in (
                    self.proof_status,
                    self.verification_mode,
                    self.proof_ref,
                    self.proof_digest,
                )
            ):
                raise ValueError(
                    "Cancellation decisions must not contain Midnight proof details"
                )

        # Structure check only (required=False) so old records stay readable. The repository
        # enforces the outcome for NEWLY accepted decisions (required=True).
        validate_action_outcome(
            self.action,
            self.decision,
            self.response,
            required=False,
        )


@dataclass(frozen=True)
class PolicyRefusalRecord:
    refusal_id: str
    evaluation_id: str
    action: str
    circle_id: str
    member_id: str
    reason_code: str
    evaluated_at: datetime
    request_id: Optional[str] = None
    device_id: Optional[str] = None
    policy_version: Optional[int] = None
    proof_status: Optional[str] = None
    verification_mode: Optional[str] = None
    request_hash: Optional[str] = None
    received_at: Optional[datetime] = None
    submission_id: Optional[str] = None
    # The outcome that was submitted when the refusal happened, if there was one.
    decision: Optional[str] = None
    response: Optional[str] = None
    proof_ref: Optional[str] = None
    proof_digest: Optional[str] = None

    def __post_init__(self) -> None:
        for name in (
            "refusal_id", "evaluation_id", "action",
            "circle_id", "member_id", "reason_code"
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        if self.action not in Action.ALL:
            raise ValueError("Invalid refusal action")

        if not isinstance(self.evaluated_at, datetime):
            raise ValueError("evaluated_at must be a datetime")
        if self.evaluated_at.tzinfo is None or self.evaluated_at.utcoffset() is None:
            raise ValueError("evaluated_at must be timezone-aware")

        if self.policy_version is not None:
            if type(self.policy_version) is not int or self.policy_version <= 0:
                raise ValueError("policy_version must be a positive integer")

        if self.request_hash is not None and not _is_sha256_hex(self.request_hash):
            raise ValueError("request_hash must be None or a SHA-256 hex digest")

        if self.proof_digest is not None and not _is_sha256_hex(
            self.proof_digest
        ):
            raise ValueError(
                "proof_digest must be None or a SHA-256 hex digest"
            )

        for name in (
            "request_id",
            "device_id",
            "proof_status",
            "verification_mode",
            "request_hash",
            "proof_ref",
            "proof_digest",
        ):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"{name} must be None or a non-empty string")

        if self.received_at is not None:
            if not isinstance(self.received_at, datetime):
                raise ValueError("received_at must be a datetime")
            if self.received_at.tzinfo is None or self.received_at.utcoffset() is None:
                raise ValueError("received_at must be timezone-aware")

        if self.submission_id is not None and not _is_submission_id(
            self.submission_id
        ):
            raise ValueError("submission_id must be None or a valid submission ID")

        # required=False: a refusal can happen before any outcome was supplied.
        validate_action_outcome(
            self.action,
            self.decision,
            self.response,
            required=False,
        )



@dataclass(frozen=True)
class PolicyPreliminaryEvaluationRecord:
    evaluation_id: str
    circle_id: str
    member_id: str
    action: str
    eligible: bool
    reason_code: str
    evaluated_at: datetime
    policy_version: Optional[int] = None
    request_id: Optional[str] = None
    device_id: Optional[str] = None
    request_hash: Optional[str] = None
    proof_status: Optional[str] = None
    verification_mode: Optional[str] = None
    proof_digest: Optional[str] = None
    received_at: Optional[datetime] = None
    stage: str = EvaluationStage.PRELIMINARY
    transaction_outcome: str = TransactionOutcome.NOT_APPLICABLE
    requester_id: Optional[str] = None
    expected_sender_id: Optional[str] = None
    submission_id: Optional[str] = None
    # The outcome supplied with the submission, if any.
    decision: Optional[str] = None
    response: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.evaluation_id, str) or not self.evaluation_id.strip():
            raise ValueError("evaluation_id must be a non-empty string")

        if not isinstance(self.evaluated_at, datetime):
            raise ValueError("evaluated_at must be a datetime")

        if self.evaluated_at.tzinfo is None or self.evaluated_at.utcoffset() is None:
            raise ValueError("evaluated_at must be timezone-aware")

        if self.received_at is not None:
            if not isinstance(self.received_at, datetime):
                raise ValueError("received_at must be a datetime")
            if self.received_at.tzinfo is None or self.received_at.utcoffset() is None:
                raise ValueError("received_at must be timezone-aware")

        if not isinstance(self.stage, str) or self.stage not in EvaluationStage.ALL:
            raise ValueError("Invalid evaluation stage")

        if (
            not isinstance(self.transaction_outcome, str)
            or self.transaction_outcome not in TransactionOutcome.ALL
        ):
            raise ValueError("Invalid transaction outcome")

        if self.stage == EvaluationStage.PRELIMINARY:
            if self.transaction_outcome != TransactionOutcome.NOT_APPLICABLE:
                raise ValueError("Preliminary evaluations must use NOT_APPLICABLE.")

        if self.stage == EvaluationStage.TRANSACTIONAL:
            if self.transaction_outcome not in {
                TransactionOutcome.COMMITTED,
                TransactionOutcome.ROLLED_BACK,
            }:
                raise ValueError("Transactional evaluations must have a transaction outcome.")

        for name in ("requester_id", "expected_sender_id"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"{name} must be None or a non-empty string")

        for name in ("circle_id", "member_id", "action", "reason_code"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        if self.action not in Action.ALL:
            raise ValueError("Invalid evaluation action")

        if type(self.eligible) is not bool:
            raise ValueError("eligible must be a boolean")

        if self.policy_version is not None:
            if type(self.policy_version) is not int or self.policy_version <= 0:
                raise ValueError("policy_version must be a positive integer")

        for name in ("request_hash", "proof_digest"):
            value = getattr(self, name)
            if value is not None and not _is_sha256_hex(value):
                raise ValueError(f"{name} must be None or a SHA-256 hex digest")

        for name in (
            "request_id", "device_id", "request_hash",
            "proof_status", "verification_mode", "proof_digest"
        ):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"{name} must be None or a non-empty string")

        if self.submission_id is not None and not _is_submission_id(
            self.submission_id
        ):
            raise ValueError("submission_id must be None or a valid submission ID")

        # required=False: a preliminary evaluation can happen before any outcome exists.
        validate_action_outcome(
            self.action,
            self.decision,
            self.response,
            required=False,
        )


def _freeze(value):
    # Recursively swap mappings for read-only mappings and lists for tuples.
    if isinstance(value, Mapping):
        return MappingProxyType({
            key: _freeze(item)
            for key, item in value.items()
        })
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value):
    # Recursively turn read-only mappings and sequences back into plain, independent containers.
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return [_thaw(item) for item in value]
    return copy.deepcopy(value)


@dataclass(frozen=True)
class PolicyAuditRecord:
    audit_id: str
    circle_id: str
    changed_by: str
    previous_policy_version: Optional[int]
    new_policy_version: int
    previous_settings: Optional[Mapping[str, Any]]
    new_settings: Mapping[str, Any]
    changed_at: datetime

    def __post_init__(self) -> None:
        for name in ("audit_id", "circle_id", "changed_by"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        if type(self.new_policy_version) is not int or self.new_policy_version <= 0:
            raise ValueError("new_policy_version must be a positive integer")

        if self.previous_policy_version is not None:
            if (
                type(self.previous_policy_version) is not int
                or self.previous_policy_version <= 0
            ):
                raise ValueError("previous_policy_version must be a positive integer")

            if self.new_policy_version <= self.previous_policy_version:
                raise ValueError(
                    "new_policy_version must be greater than previous_policy_version"
                )

        if self.previous_settings is not None and not isinstance(
            self.previous_settings, Mapping
        ):
            raise ValueError("previous_settings must be a mapping or None")

        if not isinstance(self.new_settings, Mapping):
            raise ValueError("new_settings must be a mapping")

        if self.new_settings.get("circle_id") != self.circle_id:
            raise ValueError("New settings circle_id does not match audit circle_id")

        if self.new_settings.get("policy_version") != self.new_policy_version:
            raise ValueError("New settings version does not match new_policy_version")

        if self.previous_settings is not None:
            if self.previous_settings.get("circle_id") != self.circle_id:
                raise ValueError("Previous settings circle_id does not match audit circle_id")

            if self.previous_settings.get("policy_version") != self.previous_policy_version:
                raise ValueError("Previous settings version does not match previous_policy_version")

        if not isinstance(self.changed_at, datetime):
            raise ValueError("changed_at must be a datetime")

        if self.changed_at.tzinfo is None or self.changed_at.utcoffset() is None:
            raise ValueError("changed_at must be timezone-aware")

        # Old settings must not be changeable once the record exists, so keep independent,
        # deeply read-only copies (frozen=True alone doesn't protect nested dicts).
        object.__setattr__(
            self,
            "previous_settings",
            None if self.previous_settings is None
            else _freeze(_thaw(self.previous_settings)),
        )
        object.__setattr__(
            self,
            "new_settings",
            _freeze(_thaw(self.new_settings)),
        )


@dataclass(frozen=True)
class PolicySnapshotRecord:
    # Immutable snapshot of the policy configuration for one circle and version.
    circle_id: str
    policy_version: int
    settings: Mapping[str, Any]
    created_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.circle_id, str) or not self.circle_id.strip():
            raise ValueError("circle_id must be a non-empty string")

        if type(self.policy_version) is not int or self.policy_version <= 0:
            raise ValueError("policy_version must be a positive integer")

        if not isinstance(self.settings, Mapping):
            raise ValueError("settings must be a mapping")

        if self.settings.get("circle_id") != self.circle_id:
            raise ValueError("Snapshot circle_id does not match its settings")

        if self.settings.get("policy_version") != self.policy_version:
            raise ValueError("Snapshot policy_version does not match its settings")

        if not isinstance(self.created_at, datetime):
            raise ValueError("created_at must be a datetime")

        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware")

        # Hold an independent, deeply immutable copy of the policy settings.
        object.__setattr__(
            self,
            "settings",
            _freeze(_thaw(self.settings)),
        )