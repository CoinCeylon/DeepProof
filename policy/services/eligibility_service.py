# check_eligibility: the one authoritative eligibility function (P30).
#
# check_eligibility only EVALUATES and never writes. Saving things is handled separately:
# - record_accepted_policy_decision(): inserts the full successful record inside the
#   caller's acceptance transaction, once acceptedAt is known.
# - record_policy_refusal() / audit_refusal(): audit of refusals, kept apart from a
#   rolled-back acceptance.
#
# Two-stage Midnight verification (agreed with Persons 1, 3 and 4):
# - Stage 1, outside any write lock: check_eligibility(..., proof=p) -> result.verification
# - Stage 2, inside the acceptance transaction:
#     check_eligibility(
#         ..., proof=p, verified_proof=stage1.verification,
#         received_at=original_received_at, connection=conn
#     )
#   Stage 2 re-checks EVERY condition that can change (membership, role, device trust,
#   duplicates, accepted sender decision, expiry, unlock). The only thing it skips is calling
#   the verifier. It accepts the stage 1 result only if THIS service issued it (process-local
#   registry), it is bound to the exact context and proof, and it is still fresh.
#
# Order of checks for request-specific actions (first failure wins, PT23):
# 1. request exists, circle matches, policy snapshot exists (only the request record is
#    read so far)
# 2. membership: exists, same circle, ACTIVE
# 3. only now is the challenge read and tied to the request, then the requester / expected
#    sender passed in by the caller are matched against the request
# 3a. a repeated cancellation (CANCEL_REQUEST on an already cancelled request) is handled
#     here, idempotently, BEFORE any accepted evidence is read (see
#     is_idempotent_cancellation)
# 3b. CANCEL_REQUEST only: an existing Person 3 finalisation record blocks cancellation
# 3c. Person 2's authoritative timing status is loaded and checked once (expiry and the
#     effective corroboration unlock time, never worked out again from policy durations)
# 3d. only after that are the accepted corroborators and the accepted sender decision
#     looked up
# 4. lifecycle: decision accepted, expired, status, challenge state, received_at / server
#    time before expiry (taken from the timing status)
# 5. DIRECT_SENDER_RESPONSE: is the expected sender, device trusted
#    CORROBORATE: not requester, not expected sender, role + permission, device trusted,
#    not a duplicate, unlocked (received_at >= corroborationAvailableAt), then proof
#
# Repeated cancellation (contract for the workflow / API layer):
#   A second CANCEL_REQUEST from the original requester returns an INELIGIBLE result with
#   reason_code REQUEST_CANCELLED. It never becomes eligible again, so no second policy
#   decision can be recorded. The workflow should spot it with
#   is_idempotent_cancellation(result), return the existing cancelled state (Person 2 owns
#   it), and must NOT call audit_refusal() or touch the cancellation timestamp.
#
# Membership, device and request data come from other owners through the Protocols below,
# so this module can be tested with fakes and wired to the real components later.
from __future__ import annotations

import dataclasses
import hashlib
import hmac
import logging
import os
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import (
    Callable, ContextManager, Dict, Iterable, Iterator, List, Mapping, Optional, Protocol,
)

from ..repositories import policy_repository as repo
from ..models.policy_models import _is_submission_id
from ..models.policy_models import (
    Action, DependencyUnavailable, EligibilityResult, EvaluationStage, InconsistentRecord,
    MemberRecord,
    PolicyDecisionRecord, PolicyRefusalRecord, Reason, RequestContext,
    PolicyPreliminaryEvaluationRecord, validate_action_outcome,
    StoredProofRecord,
)
from ..models.proof import (
    REJECTED, UNAVAILABLE, VERIFIED, MidnightProofSubmission, ProofContextBinding,
    ProofVerificationResult, ProofVerifier, proof_digest, validate_verification_result,
    _validate_submission_binding,
)

from ..services.policy_config_service import Policy

logger = logging.getLogger(__name__)

def _utc_datetime(value: datetime) -> datetime:
    # Convert a timezone-aware datetime to UTC, keeping full precision.
    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a datetime")

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware")

    return value.astimezone(timezone.utc)


def _timestamp_to_seconds(value: datetime) -> datetime:
    # UTC at the agreed exchange precision (whole seconds).
    # Only use this when comparing against a value that came in as a second-precision
    # string. Everywhere else, internal timestamps keep their full precision.
    return _utc_datetime(value).replace(microsecond=0)


# ---------------- interfaces owned by other people ----------------
class MembershipSource(Protocol):
    def get_member_by_id(self, member_id: str, connection: Optional[sqlite3.Connection] = None) -> Optional[MemberRecord]:
        # One authoritative record per membership ID, or None. Raise DependencyUnavailable
        # if it can't be read.
        #
        # Person 1's service returns camelCase records. The adapter maps memberId, circleId,
        # userId, status, roles and permissions onto MemberRecord. Person 1's data is never
        # changed to fit.
        ...

    def get_circle_members(self, circle_id: str, connection: Optional[sqlite3.Connection] = None) -> List[MemberRecord]: ...


class DeviceSource(Protocol):
    def get_user_devices(
        self,
        user_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> Iterable[object]:
        # Device records for the user: objects with device_id, or mappings with deviceId /
        # device_id.
        #
        # Typed as Iterable[object] because that's all the service uses. Tighten it once
        # Person 1's DeviceRecord type is agreed.
        ...

    def device_belongs_to_user(
        self,
        device_id: str,
        user_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> bool:
        ...

    def is_device_trusted_now(
        self,
        device_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> bool:
        ...


    def is_circle_device_trusted_now(
        self,
        *,
        device_id: str,
        circle_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> bool:
        ...


class RequestSource(Protocol):
    def get_request(
        self,
        request_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> Optional[dict]:
        ...

    def get_challenge_for_request(
        self,
        request_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> Optional[dict]:
        ...

    def get_accepted_corroborator_ids(
        self,
        request_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> frozenset[str]:
        ...

    def has_accepted_sender_decision(
        self,
        request_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> bool:
        ...

    def get_waiting_timing_status(
        self,
        *,
        request_id: str,
        connection: sqlite3.Connection,
    ) -> dict | None:
        ...


class FinalisationSource(Protocol):
    def get_finalisation_record(
        self,
        request_id: str,
        connection: Optional[sqlite3.Connection] = None,
    ) -> Optional[dict]:
        # Returns the finalisation record for a request, if there is one.
        ...


@dataclass
class PolicyDependencies:
    memberships: MembershipSource
    devices: DeviceSource
    requests: RequestSource
    finalisations: FinalisationSource
    verifier: ProofVerifier
    now: Callable[[], datetime]  # the shared clock's now()
    get_connection: Callable[[], sqlite3.Connection]
    transaction: Callable[[], ContextManager[sqlite3.Connection]]
    # Normal config only accepts genuine Midnight results. Tests opt in to fakes here.
    allowed_verification_modes: frozenset = frozenset({"REAL_MIDNIGHT"})
    verifier_timeout_seconds: float = 8.0      # keep below the 10 s SQLite busy timeout
    max_concurrent_verifications: int = 4      # caps stuck verifier calls, see _call_verifier_bounded
    max_proof_age_seconds: float = 120.0       # how long a stage 1 result can wait for stage 2
    max_decision_age_seconds: float = 30.0     # how old an eligibility result can be when recorded (P16.9)


_deps: Optional[PolicyDependencies] = None
_executor: Optional[ThreadPoolExecutor] = None
_slots: Optional[threading.BoundedSemaphore] = None


def configure(deps: PolicyDependencies) -> None:
    global _deps, _executor, _slots
    if _executor is not None:
        _executor.shutdown(wait=False)
    _deps = deps
    _executor = ThreadPoolExecutor(max_workers=deps.max_concurrent_verifications,
                                   thread_name_prefix="proof-verify")
    _slots = threading.BoundedSemaphore(deps.max_concurrent_verifications)


def get_dependencies() -> PolicyDependencies:
    if _deps is None:
        raise RuntimeError("policy service is not configured; call configure() first")
    return _deps


@contextmanager
def _read_connection(connection: Optional[sqlite3.Connection]) -> Iterator[sqlite3.Connection]:
    # Use the caller's connection as it is, or open one and close it afterwards.
    if connection is not None:
        yield connection
    else:
        with closing(get_dependencies().get_connection()) as owned:
            if not owned.in_transaction:
                owned.execute("BEGIN")
            try:
                yield owned
            finally:
                if owned.in_transaction:
                    owned.rollback()


def _parse_request_timestamp(value: Optional[str], field_name: str) -> Optional[datetime]:
    # Parse an authoritative UTC timestamp coming from P2.

    if value is None:
        return None

    if not isinstance(value, str) or not value.strip():
        raise DependencyUnavailable(
            f"Invalid {field_name} returned by request service"
        )

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DependencyUnavailable(
            f"Invalid {field_name} returned by request service"
        ) from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DependencyUnavailable(
            f"{field_name} must be timezone-aware"
        )

    # Inside the service every authoritative timestamp is UTC, whatever offset the owner used.
    return parsed.astimezone(timezone.utc)


def _require_request_timestamp(value: Optional[str], field_name: str) -> datetime:
    parsed = _parse_request_timestamp(value, field_name)

    if parsed is None:
        raise DependencyUnavailable(
            f"{field_name} is missing from the request or challenge record"
        )

    return parsed


def _load_waiting_timing_status(
    deps: PolicyDependencies,
    request_id: str,
    connection: sqlite3.Connection,
    ctx: RequestContext,
    policy: Policy,
    evaluated_at: datetime,
) -> dict:
    # Load and check Person 2's authoritative request timing status.
    #
    # Person 2 owns the request / challenge timing lifecycle, so expiry and the effective
    # corroboration unlock time (which already includes an accepted early-corroboration
    # request) come from here and are never rebuilt from policy durations.
    #
    # Returns UTC datetimes under snake_case keys: server_time, expires_at,
    # corroboration_available_at and corroboration_available. Anything missing, belonging to
    # another request or policy version, or out of line with the request / challenge records
    # raises DependencyUnavailable (fail closed).
    timing = deps.requests.get_waiting_timing_status(
        request_id=request_id,
        connection=connection,
    )

    if not isinstance(timing, Mapping):
        raise DependencyUnavailable(
            "The request timing service returned an invalid record"
        )

    required_fields = (
        "requestId",
        "requestStatus",
        "challengeState",
        "serverTime",
        "expiresAt",
        "corroborationAvailableAt",
        "corroborationAvailable",
        "policyVersion",
    )

    if any(field not in timing for field in required_fields):
        raise DependencyUnavailable(
            "The request timing service returned an incomplete record"
        )

    if timing["requestId"] != request_id:
        raise DependencyUnavailable(
            "The timing record belongs to a different request"
        )

    if type(timing["policyVersion"]) is not int:
        raise DependencyUnavailable(
            "The timing service returned an invalid policy version"
        )

    if timing["policyVersion"] != policy.policy_version:
        raise DependencyUnavailable(
            "The timing record uses a different policy version"
        )

    if timing["requestStatus"] != ctx.request_status:
        raise DependencyUnavailable(
            "Request lifecycle status differs between the request and timing services"
        )

    if timing["challengeState"] != ctx.challenge_state:
        raise DependencyUnavailable(
            "Challenge lifecycle state differs between the challenge and timing services"
        )

    server_time = _utc_datetime(
        _require_request_timestamp(timing["serverTime"], "serverTime")
    )

    # The two services read the shared clock a moment apart, so the timing service can be a
    # little later than this evaluation but never earlier. server_time comes in with second
    # precision while evaluated_at keeps microseconds, so compare at the agreed precision.
    if _timestamp_to_seconds(server_time) < _timestamp_to_seconds(evaluated_at):
        raise DependencyUnavailable(
            "The request timing service returned a time earlier than the policy evaluation"
        )

    expires_at = _utc_datetime(
        _require_request_timestamp(timing["expiresAt"], "expiresAt")
    )

    if expires_at != _utc_datetime(ctx.expires_at):
        raise DependencyUnavailable(
            "The timing service expiry does not match the challenge expiry"
        )

    available_at = _utc_datetime(
        _require_request_timestamp(
            timing["corroborationAvailableAt"], "corroborationAvailableAt"
        )
    )

    if available_at < _utc_datetime(ctx.created_at) or available_at > expires_at:
        raise DependencyUnavailable(
            "The corroboration availability time is outside the request lifetime"
        )

    available = timing["corroborationAvailable"]

    if type(available) is not bool:
        raise DependencyUnavailable(
            "The timing service returned an invalid corroborationAvailable value"
        )

    return {
        "server_time": server_time,
        "expires_at": expires_at,
        "corroboration_available_at": available_at,
        "corroboration_available": available,
    }


# ---------------- authenticity seals ----------------
# App-level safeguards, not a security boundary. They stop hand-built or edited results
# (dataclasses.replace included) from being saved or reused. They are process-local, so
# nothing can be carried between processes.
_SEAL_KEY = os.urandom(32)


def _text(p) -> str:
    if p is None:
        return "\x00none"
    return p.isoformat() if isinstance(p, datetime) else repr(p)


def _verification_parts(v: Optional[ProofVerificationResult]) -> tuple:
    if v is None:
        return (None,)

    b = v.context_binding

    return (
        v.status,
        v.reason_code,
        v.proof_ref,
        v.verification_mode,
        v.proof_digest,
        v.verified_at,
        b.circle_id,
        b.action,
        b.request_id,
        b.request_hash,
        b.member_id,
        b.device_id,
        b.challenge_id,
        b.challenge_commitment,
        b.policy_version,
        b.response,
        b.context_version,
        b.requester_id,
        b.expected_sender_id,
        b.expires_at,
        b.credential_id,
        b.credential_commitment,
        b.commitment_version,
        b.credential_version,
    )


def _verification_seal(v: ProofVerificationResult) -> str:
    payload = "\x1f".join(_text(p) for p in _verification_parts(v)).encode("utf-8")
    return hmac.new(_SEAL_KEY, payload, hashlib.sha256).hexdigest()


# Verification results this service got from the verifier itself. Stage 2 only accepts
# these, so a result made with issue_result() or edited with dataclasses.replace() by a
# caller can't be passed in as verified_proof (P25.9). Keyed by id(); the value holds the
# result and a monotonic timestamp that is only used for pruning.
_ISSUED_LOCK = threading.Lock()
_issued_verifications: Dict[int, tuple] = {}
_ISSUED_TTL_SECONDS = 600.0
_ISSUED_MAX = 10_000


def _remember_verification(v: ProofVerificationResult) -> None:
    # The exact result object is held (strong reference), so its id() can't be reused while
    # the entry exists, and a look-alike result with identical contents is NOT recognised.
    now = time.monotonic()
    key = id(v)
    with _ISSUED_LOCK:
        expired = [
            k
            for k, (_obj, timestamp) in _issued_verifications.items()
            if now - timestamp > _ISSUED_TTL_SECONDS
        ]
        for k in expired:
            del _issued_verifications[k]
        while len(_issued_verifications) >= _ISSUED_MAX:
            del _issued_verifications[next(iter(_issued_verifications))]
        _issued_verifications[key] = (v, now)


def _was_issued_by_service(v: ProofVerificationResult) -> bool:
    with _ISSUED_LOCK:
        entry = _issued_verifications.get(id(v))

    if entry is None:
        return False

    registered_object, timestamp = entry

    return (
        registered_object is v
        and (time.monotonic() - timestamp) <= _ISSUED_TTL_SECONDS
    )


# A TRANSACTIONAL result is tied to the connection (the active acceptance transaction) it
# was evaluated on, so a decision can only be recorded on that same connection. This is
# process-local, like the verification registry above. sqlite3.Connection doesn't support
# weak references, so the connection object itself is kept (and compared by identity) until
# the entry expires.
_BOUND_LOCK = threading.Lock()
_bound_evaluations: Dict[str, tuple] = {}


def _bind_evaluation_to_connection(evaluation_id: str, connection: sqlite3.Connection) -> None:
    now = time.monotonic()
    with _BOUND_LOCK:
        expired = [k for k, (_c, t) in _bound_evaluations.items() if now - t > _ISSUED_TTL_SECONDS]
        for k in expired:
            del _bound_evaluations[k]
        while len(_bound_evaluations) >= _ISSUED_MAX:
            del _bound_evaluations[next(iter(_bound_evaluations))]
        _bound_evaluations[evaluation_id] = (connection, now)


def _require_bound_connection(evaluation_id: str, connection: sqlite3.Connection) -> None:
    with _BOUND_LOCK:
        entry = _bound_evaluations.get(evaluation_id)

    if entry is None or (time.monotonic() - entry[1]) > _ISSUED_TTL_SECONDS:
        raise ValueError(
            "the eligibility result was not evaluated on an active acceptance transaction, "
            "or its binding has expired"
        )

    bound_connection, _created = entry

    if bound_connection is not connection:
        raise InconsistentRecord(
            "Stage 2 must use the same database connection as the decision being recorded"
        )


def _checked_bool(value, name: str) -> bool:
    # Adapters have to return real booleans. A truthy string must never grant eligibility.
    if type(value) is not bool:
        raise DependencyUnavailable(f"{name} did not return a boolean")
    return value


def _seal_payload(r: EligibilityResult) -> bytes:
    parts = (
        r.evaluation_id,
        r.eligible,
        r.reason_code,
        r.policy_version,
        r.action,
        r.request_id,
        r.circle_id,
        r.member_id,
        r.requester_id,
        r.expected_sender_id,
        r.device_id,
        r.request_hash,
        r.submission_id,
        r.decision,
        r.response,
        r.proof_status,
        r.verification_mode,
        r.proof_ref,
        r.proof_digest,
        r.evaluated_at,
        r.received_at,
        r.stage,
        r.expires_at,
        *_verification_parts(r.verification),
    )
    return "\x1f".join(_text(p) for p in parts).encode("utf-8")


def _compute_seal(r: EligibilityResult) -> str:
    return hmac.new(_SEAL_KEY, _seal_payload(r), hashlib.sha256).hexdigest()


def _is_authentic(r: EligibilityResult) -> bool:
    return bool(r._seal) and hmac.compare_digest(r._seal, _compute_seal(r))


def is_idempotent_cancellation(result: EligibilityResult) -> bool:
    # True when the result is a repeated cancellation by the original requester.
    #
    # This tells the workflow / API layer (Person 4) that the request is ALREADY cancelled
    # and the caller was authenticated as the original requester. The workflow must:
    # - return the existing cancelled state (owned by Person 2)
    # - NOT call audit_refusal() / record_policy_refusal() (no extra audit entry)
    # - NOT create another policy decision
    # - NOT change the cancellation timestamp
    #
    # A cancellation attempt from anyone but the original requester is reported as
    # CANCELLATION_NOT_ALLOWED, so it is never treated as idempotent and is audited as usual.
    # Results that didn't come from check_eligibility (or were edited) are never recognised.
    return (
        _is_authentic(result)
        and result.action == Action.CANCEL_REQUEST
        and not result.eligible
        and result.reason_code == Reason.REQUEST_CANCELLED
    )


def _load_request_evidence(deps: PolicyDependencies, request_id: str, connection: sqlite3.Connection):
    # Look up the accepted corroborator IDs and whether the sender has already decided.
    #
    # Only read this after the request, circle, policy snapshot, membership and requester /
    # expected sender context have been checked (and after a repeated cancellation has been
    # handled).
    accepted_corroborator_ids = deps.requests.get_accepted_corroborator_ids(request_id, connection=connection)
    sender_decision_accepted = deps.requests.has_accepted_sender_decision(request_id, connection=connection)

    # Unexpected data from the evidence owners counts as a dependency failure and is never used.
    if isinstance(accepted_corroborator_ids, (str, bytes)):
        raise DependencyUnavailable("The accepted corroborator lookup returned invalid data")

    try:
        ids = frozenset(accepted_corroborator_ids)
    except TypeError as exc:
        raise DependencyUnavailable("The accepted corroborator lookup returned invalid data") from exc

    if not all(isinstance(i, str) and i.strip() for i in ids):
        raise DependencyUnavailable("The accepted corroborator lookup returned an invalid member ID")

    if type(sender_decision_accepted) is not bool:
        raise DependencyUnavailable("The accepted sender decision lookup did not return a boolean")

    return ids, sender_decision_accepted


def _validate_request_head(request, request_id: str):
    # Check only the request fields needed for the first P30 checks (circle, policy, hash).
    try:
        if request["requestId"] != request_id:
            raise DependencyUnavailable("The request service returned a different request")
        circle_id = request["circleId"]
        request_hash = request["requestHash"]
        policy_version = request["policyVersion"]
    except (KeyError, TypeError) as exc:
        raise DependencyUnavailable("The authoritative request record is incomplete or invalid") from exc

    if not isinstance(circle_id, str) or not circle_id.strip():
        raise DependencyUnavailable("Invalid circleId returned by request service")
    if not isinstance(request_hash, str) or not request_hash.strip():
        raise DependencyUnavailable("Invalid requestHash returned by request service")
    if type(policy_version) is not int or policy_version <= 0:
        raise DependencyUnavailable("Invalid policyVersion returned by request service")

    return circle_id, request_hash, policy_version


def _load_request_context(deps: PolicyDependencies, request_id: str, connection: sqlite3.Connection,
                          include_evidence: bool = True, request: Optional[dict] = None) -> Optional[RequestContext]:
    # Build a fresh RequestContext from the authoritative P2, P3 and P4 records.
    #
    # Every lookup uses the caller's connection. Nothing about the lifecycle state is reused
    # from an earlier eligibility evaluation.
    #
    # include_evidence=False skips the accepted-corroborator and accepted-sender-decision
    # lookups (the context then carries empty defaults). _evaluate() loads them later, in
    # P30 order.
    # request: a request record that was already fetched, so it isn't read twice.

    if request is None:
        request = deps.requests.get_request(request_id, connection=connection)

    if request is None:
        return None

    # Fail closed on malformed dependency responses instead of letting an AttributeError escape.
    if not isinstance(request, Mapping):
        raise DependencyUnavailable("The request service returned an invalid record")

    challenge = deps.requests.get_challenge_for_request(request_id, connection=connection)

    if challenge is None:
        raise DependencyUnavailable("The challenge associated with the request could not be retrieved")

    if not isinstance(challenge, Mapping):
        raise DependencyUnavailable("The challenge service returned an invalid record")

    created_at = _require_request_timestamp(request.get("createdAt"), "createdAt")
    issued_at = _require_request_timestamp(challenge.get("issuedAt"), "issuedAt")

    # Compare the actual instants, not the strings: "Z" and "+00:00" for the same time must match.
    if _utc_datetime(issued_at) != _utc_datetime(created_at):
        raise DependencyUnavailable(
            "Challenge issue time does not match request creation time."
        )

    if include_evidence:
        accepted_corroborator_ids, sender_decision_accepted = _load_request_evidence(
            deps, request_id, connection
        )
    else:
        accepted_corroborator_ids, sender_decision_accepted = frozenset(), False

    try:
        context = RequestContext(
            request_id=request["requestId"],
            circle_id=request["circleId"],
            requester_id=request["requesterId"],
            expected_sender_id=request["expectedSenderId"],
            request_hash=request["requestHash"],
            policy_version=request["policyVersion"],
            challenge_id=challenge["challengeId"],
            challenge_commitment=challenge["challengeCommitment"],
            created_at=created_at,
            expires_at=_require_request_timestamp(challenge.get("expiresAt"), "expiresAt"),
            request_status=request["status"],
            challenge_state=challenge["state"],
            early_corroboration_requested_at=_parse_request_timestamp(request.get("earlyCorroborationRequestedAt"), "earlyCorroborationRequestedAt"),
            accepted_corroborator_ids=frozenset(accepted_corroborator_ids),
            sender_decision_accepted=sender_decision_accepted,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise DependencyUnavailable("The authoritative request or challenge record is incomplete or invalid") from exc

    if context.request_id != request_id:
        raise DependencyUnavailable("The request service returned a different request")

    if challenge.get("requestId") != request_id:
        raise DependencyUnavailable("The challenge is not bound to the requested request")

    if challenge.get("requestHash") != context.request_hash:
        raise DependencyUnavailable("The challenge request hash does not match the request")

    if challenge.get("requesterId") != context.requester_id:
        raise DependencyUnavailable("The challenge requester does not match the request")

    if challenge.get("expectedSenderId") != context.expected_sender_id:
        raise DependencyUnavailable("The challenge expected sender does not match the request")

    return context


# ---------------- evaluation ----------------
@dataclass(frozen=True)
class _Outcome:
    eligible: bool
    reason: str
    policy_version: Optional[int] = None
    request_id: Optional[str] = None
    request_hash: Optional[str] = None
    device_id: Optional[str] = None
    proof_status: Optional[str] = None
    verification_mode: Optional[str] = None
    proof_ref: Optional[str] = None
    proof_digest: Optional[str] = None
    verification: Optional[ProofVerificationResult] = None
    expires_at: Optional[datetime] = None
    requester_id: Optional[str] = None
    expected_sender_id: Optional[str] = None
    decision: Optional[str] = None
    response: Optional[str] = None


def _membership_stage(
    deps,
    member_id: str,
    circle_id: str,
    conn,
    policy: Policy,
) -> MemberRecord | str:
    record = deps.memberships.get_member_by_id(member_id, connection=conn)

    if record is None:
        return Reason.NOT_A_MEMBER

    # The adapter has to return the record we asked for. Never carry on with another member's.
    if record.member_id != member_id:
        raise InconsistentRecord("Membership service returned a different member ID")

    if record.circle_id != circle_id:
        return Reason.WRONG_CIRCLE

    if record.status != policy.eligible_status:
        return Reason.MEMBER_NOT_ACTIVE

    return record


def _device_ok(deps, record: MemberRecord, device_id: Optional[str], conn) -> bool:
    # The submitted device must belong to the member and be trusted RIGHT NOW. A current
    # compromise or revocation counts, it's not enough that it was trusted at some earlier point.
    if not device_id:
        return False
    if not _checked_bool(
        deps.devices.device_belongs_to_user(device_id, record.user_id, connection=conn),
        "device_belongs_to_user",
    ):
        return False
    return _checked_bool(
        deps.devices.is_circle_device_trusted_now(
            device_id=device_id,
            circle_id=record.circle_id,
            connection=conn,
        ),
        "is_circle_device_trusted_now",
    )


def _device_identifier(device) -> str:
    # The device_id from a device record returned by get_user_devices (object or mapping).
    if isinstance(device, Mapping):
        value = device.get("deviceId", device.get("device_id"))
    else:
        value = getattr(device, "device_id", None)

    if not isinstance(value, str) or not value.strip():
        raise DependencyUnavailable("A device record has no valid device ID")

    return value



def _call_verifier_bounded(deps, proof: MidnightProofSubmission, binding: ProofContextBinding):
    slots = _slots
    executor = _executor

    if slots is None or executor is None:
        logger.error("Proof verifier is not configured; failing closed")
        return None

    if not slots.acquire(blocking=False):
        logger.warning("All proof verification slots are busy; failing closed")
        return None

    try:
        future = executor.submit(
            deps.verifier.verify,
            proof,
            binding,
        )
    except Exception:
        slots.release()
        logger.exception("Could not start proof verification")
        return None

    future.add_done_callback(
        lambda _f, s=slots: s.release()
    )

    try:
        return future.result(
            timeout=deps.verifier_timeout_seconds
        )
    except Exception:
        logger.exception("Proof verification failed or timed out")
        return None

def _normalised_verified_at(result) -> Optional[datetime]:
    # verified_at as UTC, or None if it's missing, malformed or timezone-naive.
    value = getattr(result, "verified_at", None)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(timezone.utc)


def _verification_is_complete(result: ProofVerificationResult) -> bool:
    # A verifier response with missing or inconsistent fields is treated as UNAVAILABLE.
    try:
        if result.status not in (VERIFIED, REJECTED, UNAVAILABLE):
            return False
        if not isinstance(result.verification_mode, str) or not result.verification_mode.strip():
            return False
        if not isinstance(result.context_binding, ProofContextBinding):
            return False
        digest = result.proof_digest
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)
        ):
            return False
        if _normalised_verified_at(result) is None:
            return False
        if result.status == VERIFIED and (
            not isinstance(result.proof_ref, str) or not result.proof_ref.strip()
        ):
            return False
        return True
    except Exception:
        return False


def _proof_stage(deps, conn, ctx: RequestContext, policy: Policy, record: MemberRecord, device_id: str, proof: Optional[MidnightProofSubmission],
                 verified_proof: Optional[ProofVerificationResult], require_preverified_proof: bool, now: datetime, base: dict) -> _Outcome:
    pv = policy.policy_version

    def refuse(reason, **kw):
        return _Outcome(False, reason, pv, **{**base, **kw})

    if proof is None:
        return refuse(Reason.PROOF_REQUIRED)

    # The submitted metadata has to agree with the authoritative request. This only catches
    # inconsistent metadata. It isn't a cryptographic binding unless the circuit takes these
    # values as inputs.
    if not (
        proof.circle_id == ctx.circle_id
        and proof.action == Action.CORROBORATE
        and proof.request_id == ctx.request_id
        and proof.request_hash == ctx.request_hash
        and proof.challenge_id == ctx.challenge_id
        and proof.challenge_commitment == ctx.challenge_commitment
        and proof.policy_version == pv
    ):
        return refuse(Reason.PROOF_WRONG_CONTEXT)

    context_fields = {}

    from policy.midnight.policy_verifier import NativePolicyVerifier
    from policy.midnight.native_verifier import NativeMidnightVerifier
    from policy.models.proof import bound_proof_digest

    if isinstance(deps.verifier, NativePolicyVerifier):
        if conn is None or not conn.in_transaction:
            return refuse(
                Reason.VERIFIER_UNAVAILABLE,
                proof_status=UNAVAILABLE,
            )

        if deps.verifier.credential_registry is None:
            return refuse(
                Reason.VERIFIER_UNAVAILABLE,
                proof_status=UNAVAILABLE,
            )

        adapter = NativeMidnightVerifier(
            engine=deps.verifier.engine,
            credential_registry=deps.verifier.credential_registry,
        )

        try:
            credential = adapter.load_credential(
                member_id=record.member_id,
                checked_at=now,
                connection=conn,
            )

            context_fields = {
                "context_version": 1,
                "requester_id": ctx.requester_id,
                "expected_sender_id": ctx.expected_sender_id,
                "expires_at": ctx.expires_at.astimezone(
                    timezone.utc
                ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "credential_id": credential["credentialId"],
                "credential_commitment": credential["credentialCommitment"],
                "commitment_version": credential["commitmentVersion"],
                "credential_version": credential["credentialVersion"],
            }

        except (ValueError, KeyError, TypeError):
            return refuse(
                Reason.PROOF_INVALID,
                proof_status=REJECTED,
            )

    binding = ProofContextBinding(
        circle_id=ctx.circle_id,
        action=Action.CORROBORATE,
        request_id=ctx.request_id,
        request_hash=ctx.request_hash,
        member_id=record.member_id,
        device_id=device_id,
        challenge_id=ctx.challenge_id,
        challenge_commitment=ctx.challenge_commitment,
        policy_version=pv,
        response=proof.response,
        **context_fields,
    )

    try:
        digest = bound_proof_digest(proof.proof, binding)
    except ValueError:
        return refuse(
            Reason.PROOF_INVALID,
            proof_status=REJECTED,
        )

    if verified_proof is None:
        if require_preverified_proof:
            raise ValueError(
                "Stage 2 requires the preverified Stage 1 proof result"
            )

        result = _call_verifier_bounded(deps, proof, binding)

        # Only a complete result gets registered. Sealing reads the binding and other
        # fields, so a malformed result has to be rejected first (it fails closed further down).
        if isinstance(result, ProofVerificationResult) and _verification_is_complete(result):
            # Note that WE got this result from the verifier (see _issued_verifications).
            _remember_verification(result)
    else:
        if not isinstance(verified_proof, ProofVerificationResult):
            raise ValueError(
                "verified_proof must be a valid Stage 1 verification result"
            )

        result = verified_proof

        if not _verification_is_complete(result):
            return refuse(Reason.VERIFIER_UNAVAILABLE, proof_status=UNAVAILABLE)

        # P25.9: only a result this service got from the verifier itself can be reused. One
        # built or edited by a caller is refused, and so is one from another process or one
        # that has outlived the registry. The member can just try again.
        if not _was_issued_by_service(result):
            return refuse(Reason.PROOF_STALE)

    if not isinstance(result, ProofVerificationResult):  # None, timeout, error or unexpected type: fail closed
        return refuse(Reason.VERIFIER_UNAVAILABLE, proof_status=UNAVAILABLE)

    # Incomplete or malformed verifier responses fail closed and can never become eligible.
    if not _verification_is_complete(result):
        return refuse(Reason.VERIFIER_UNAVAILABLE, proof_status=UNAVAILABLE)

    # The result has to belong to the exact submitted proof and the authoritative binding.
    # This only checks consistency. Real Midnight verification is the verifier's job.
    try:
        validate_verification_result(result, proof, binding)
    except TypeError:
        return refuse(
            Reason.VERIFIER_UNAVAILABLE,
            proof_status=UNAVAILABLE,
        )
    except ValueError:
        return refuse(
            Reason.PROOF_WRONG_CONTEXT,
            proof_status=REJECTED,
            verification_mode=result.verification_mode,
            proof_digest=digest,
        )

    if verified_proof is not None:
        verified_at = _normalised_verified_at(result)

        if verified_at is None:
            return refuse(Reason.VERIFIER_UNAVAILABLE, proof_status=UNAVAILABLE)

        assert verified_at is not None  # only here to keep the type checker happy

        age = (now - verified_at).total_seconds()

        if age < 0 or age > deps.max_proof_age_seconds:
            return refuse(Reason.PROOF_STALE)

    mode = result.verification_mode
    if mode not in deps.allowed_verification_modes:
        return refuse(Reason.VERIFIER_UNAVAILABLE, proof_status=UNAVAILABLE, verification_mode=mode)

    if result.context_binding != binding or result.proof_digest != digest:
        return refuse(Reason.PROOF_WRONG_CONTEXT, verification_mode=mode, proof_digest=digest)

    fields = dict(verification_mode=mode, proof_ref=result.proof_ref, proof_digest=digest, verification=result)
    if result.status == VERIFIED:
        return _Outcome(True, Reason.ELIGIBLE_CORROBORATOR, pv,
                **{**base, **fields, "proof_status": VERIFIED, "expires_at": ctx.expires_at})
    if result.status == REJECTED:
        reason = Reason.PROOF_WRONG_CONTEXT if result.reason_code == Reason.PROOF_WRONG_CONTEXT else Reason.PROOF_INVALID
        return refuse(reason, proof_status=REJECTED, **fields)
    return refuse(Reason.VERIFIER_UNAVAILABLE, proof_status=UNAVAILABLE, **fields)


def _evaluate(deps, conn, circle_id, member_id, action, requester_id, request_id, expected_sender_id,
              device_id, proof, verified_proof, require_preverified_proof, expected_policy_version,
              received_at, now, *,
              generation_preflight=False) -> _Outcome:
    # ---- selecting an expected sender (before any request exists) ----
    if action == Action.SELECT_EXPECTED_SENDER:
        policy = repo.get_current_policy(conn, circle_id)
        if policy is None:
            return _Outcome(False, Reason.POLICY_NOT_FOUND)
        pv = policy.policy_version
        if expected_policy_version is not None and expected_policy_version != pv:
            return _Outcome(False, Reason.POLICY_VERSION_CHANGED, pv)
        membership = _membership_stage(deps, member_id, circle_id, conn, policy)
        if isinstance(membership, str):
            return _Outcome(False, membership, pv)

        record = membership

        # These are user IDs, not membership IDs. P09: the expected sender can never be the
        # requester, whatever the policy settings say.
        if record.user_id == requester_id:
            return _Outcome(False, Reason.IS_REQUESTER, pv)
        # The sender needs at least one device that is trusted right now. If the lookup can't
        # be completed it raises DependencyUnavailable and fails closed. It's never read as "untrusted".
        user_devices = deps.devices.get_user_devices(record.user_id, connection=conn)

        if user_devices is None or isinstance(user_devices, (str, bytes)):
            raise DependencyUnavailable("The user device lookup returned invalid data")

        try:
            user_devices = list(user_devices)
        except TypeError as exc:
            raise DependencyUnavailable("The user device lookup returned invalid data") from exc

        has_trusted_device = any(
            _checked_bool(
                deps.devices.is_circle_device_trusted_now(
                    device_id=_device_identifier(device),
                    circle_id=circle_id,
                    connection=conn,
                ),
                "is_circle_device_trusted_now",
            )
            for device in user_devices
        )
        if not has_trusted_device:
            return _Outcome(False, Reason.NO_TRUSTED_DEVICE, pv)
        return _Outcome(True, Reason.ELIGIBLE_SENDER, pv)

    # ---- request-specific actions ----
    if request_id is None:
        raise ValueError(f"{action} requires request_id")
    # Only the request record is read first. The challenge is read after the circle, policy
    # snapshot and membership have been checked, and the accepted evidence after that.
    request = deps.requests.get_request(request_id, connection=conn)
    if request is None:
        return _Outcome(False, Reason.REQUEST_NOT_FOUND)

    request_circle_id, request_hash, request_pv = _validate_request_head(request, request_id)

    early_base = dict(request_id=request_id, request_hash=request_hash, device_id=device_id)

    def refuse_early(reason, pv=request_pv, **kw):
        return _Outcome(False, reason, pv, **{**early_base, **kw})

    if circle_id != request_circle_id:
        return refuse_early(Reason.WRONG_CIRCLE)

    # Load the frozen policy version this request was made under.
    policy = repo.get_policy_version(conn, request_circle_id, request_pv)

    if policy is None:
        return refuse_early(Reason.POLICY_NOT_FOUND)

    pv = policy.policy_version

    # Membership is checked BEFORE any request lifecycle or context detail is revealed.
    membership = _membership_stage(deps, member_id, request_circle_id, conn, policy)

    if isinstance(membership, str):
        return refuse_early(membership, pv)

    record = membership

    ctx = _load_request_context(deps, request_id, connection=conn, include_evidence=False, request=request)
    if ctx is None:
        return _Outcome(False, Reason.REQUEST_NOT_FOUND)

    # From here on, results carry the AUTHORITATIVE requester and expected sender.
    base = dict(request_id=ctx.request_id, request_hash=ctx.request_hash, device_id=device_id,
                expires_at=ctx.expires_at, requester_id=ctx.requester_id,
                expected_sender_id=ctx.expected_sender_id)

    def refuse(reason, pv=ctx.policy_version, **kw):
        return _Outcome(False, reason, pv, **{**base, **kw})

    if requester_id is not None and requester_id != ctx.requester_id:
        return refuse(Reason.REQUEST_CONTEXT_MISMATCH, pv)
    if expected_sender_id is not None and expected_sender_id != ctx.expected_sender_id:
        return refuse(Reason.REQUEST_CONTEXT_MISMATCH, pv)

    # A repeated cancellation is handled on its own and idempotently. The caller still has to
    # be the original requester, but the request is NEVER made eligible again, so no second
    # policy decision gets created. A REQUEST_CANCELLED result for CANCEL_REQUEST tells the
    # workflow to return the existing cancelled state (owned by Person 2) and not to write a
    # refusal audit entry or touch the cancellation timestamp (see is_idempotent_cancellation).
    #
    # This runs BEFORE the accepted evidence is loaded. It only needs the request status and
    # the authenticated membership, so a failure in the evidence lookups can't turn an
    # idempotent repeat into DEPENDENCY_UNAVAILABLE.
    #
    # It also runs before the expiry arithmetic on purpose: a repeat after the request has
    # expired still reports the existing cancelled state. (Confirm this with Person 2.)
    if action == Action.CANCEL_REQUEST and ctx.request_status == "cancelled":
        if record.user_id != ctx.requester_id:
            return refuse(Reason.CANCELLATION_NOT_ALLOWED, pv)
        return refuse(Reason.REQUEST_CANCELLED, pv)

    # If Person 3 already has an authoritative verification finalisation, cancellation is
    # blocked, whether the outcome was approved or rejected. This comes after the idempotent
    # repeat above, so an already cancelled request never depends on this lookup.
    if action == Action.CANCEL_REQUEST:
        finalisation = deps.finalisations.get_finalisation_record(
            request_id,
            connection=conn,
        )

        if finalisation is not None:
            if not isinstance(finalisation, Mapping):
                raise DependencyUnavailable(
                    "The finalisation service returned an invalid record"
                )

            if finalisation.get("requestId") != request_id:
                raise DependencyUnavailable(
                    "The finalisation service returned a record for a different request"
                )

            return refuse(Reason.CANCELLATION_NOT_ALLOWED, pv)

    # Person 2's authoritative timing (expiry and effective corroboration unlock), loaded once.
    timing_status = _load_waiting_timing_status(
        deps,
        request_id,
        conn,
        ctx,
        policy,
        now,
    )

    # Now load the accepted evidence (accepted corroborators and accepted sender decision).
    accepted_ids, sender_decision_accepted = _load_request_evidence(
        deps,
        request_id,
        conn,
    )

    ctx = dataclasses.replace(
        ctx,
        accepted_corroborator_ids=accepted_ids,
        sender_decision_accepted=sender_decision_accepted,
    )

    # Reject request / challenge lifecycle states that contradict each other.
    valid_lifecycle_pairs = {
        ("created", "issued"),
        ("delivered", "issued"),
        ("confirmed", "used"),
        ("rejected", "used"),
        ("expired", "expired"),
        ("cancelled", "cancelled"),
    }

    if (ctx.request_status, ctx.challenge_state) not in valid_lifecycle_pairs:
        raise InconsistentRecord(
            "Request status and challenge state are inconsistent"
        )

    # A request in a final status has to have an accepted direct sender decision.
    if ctx.request_status in {"confirmed", "rejected"}:
        if not ctx.sender_decision_accepted:
            raise InconsistentRecord(
                "Final request status has no accepted sender decision"
            )
    elif ctx.sender_decision_accepted:
        raise InconsistentRecord(
            "An accepted sender decision exists without a final request status"
        )

    # New direct sender decisions and corroboration need an open, delivered request and an
    # issued challenge.
    if ctx.sender_decision_accepted:
        if action == Action.CANCEL_REQUEST:
            return refuse(Reason.CANCELLATION_NOT_ALLOWED, pv)

        return refuse(Reason.DECISION_ALREADY_ACCEPTED, pv)

    if ctx.request_status == "expired":
        return refuse(Reason.REQUEST_EXPIRED, pv)

    if ctx.request_status in {"confirmed", "rejected"}:
        return refuse(Reason.DECISION_ALREADY_ACCEPTED, pv)

    if ctx.request_status == "cancelled":
        return refuse(Reason.REQUEST_CANCELLED, pv)

    if ctx.request_status != "delivered":
        return refuse(Reason.REQUEST_NOT_DELIVERED, pv)

    if ctx.challenge_state == "used":
        return refuse(Reason.DECISION_ALREADY_ACCEPTED, pv)

    if ctx.challenge_state == "expired":
        return refuse(Reason.REQUEST_EXPIRED, pv)

    if ctx.challenge_state != "issued":
        return refuse(Reason.CHALLENGE_NOT_ISSUED, pv)

    if received_at is None:
        raise ValueError(
            "received_at is required for request-specific actions"
        )

    # A submission can't have been received before its request existed.
    if received_at < ctx.created_at:
        return refuse(Reason.REQUEST_CONTEXT_MISMATCH, pv)

    # received_at: did the submission arrive before the request expired?
    if received_at >= timing_status["expires_at"]:
        return refuse(Reason.REQUEST_EXPIRED, pv)

    # server_time: is the request still inside its validity period at evaluation time?
    if timing_status["server_time"] >= timing_status["expires_at"]:
        return refuse(Reason.REQUEST_EXPIRED, pv)

    # ---- cancellation: original requester only, on a trusted device, no Midnight proof ----
    # The request and challenge transitions stay with Person 2. This only decides whether
    # the cancellation can be accepted.
    if action == Action.CANCEL_REQUEST:
        if record.user_id != ctx.requester_id:
            return refuse(Reason.CANCELLATION_NOT_ALLOWED, pv)
        if ctx.request_status != "delivered":
            return refuse(Reason.CANCELLATION_NOT_ALLOWED, pv)
        if ctx.challenge_state != "issued":
            return refuse(Reason.CANCELLATION_NOT_ALLOWED, pv)
        if not _device_ok(deps, record, device_id, conn):
            return refuse(Reason.DEVICE_NOT_TRUSTED, pv)
        return _Outcome(True, Reason.ELIGIBLE_CANCELLATION, policy_version=pv, request_id=ctx.request_id,
                        request_hash=ctx.request_hash, device_id=device_id, expires_at=ctx.expires_at,
                        requester_id=ctx.requester_id, expected_sender_id=ctx.expected_sender_id)

    # ---- direct expected-sender response: no Midnight proof needed ----
    if action == Action.DIRECT_SENDER_RESPONSE:
        if record.user_id != ctx.expected_sender_id:
            return refuse(Reason.NOT_EXPECTED_SENDER, pv)
        if not _device_ok(deps, record, device_id, conn):
            return refuse(Reason.DEVICE_NOT_TRUSTED, pv)
        return _Outcome(True, Reason.ELIGIBLE_SENDER, policy_version=pv, request_id=ctx.request_id,
                        request_hash=ctx.request_hash, device_id=device_id, expires_at=ctx.expires_at,
                        requester_id=ctx.requester_id, expected_sender_id=ctx.expected_sender_id)

    # ---- corroboration ----
    # P08: the requester and the expected sender can never corroborate their own request,
    # whatever the policy settings say.
    if record.user_id == ctx.requester_id:
        return refuse(Reason.IS_REQUESTER, pv)
    if record.user_id == ctx.expected_sender_id:
        return refuse(Reason.IS_EXPECTED_SENDER, pv)
    if policy.required_role not in record.roles:
        return refuse(Reason.NOT_CORROBORATOR, pv)
    if policy.required_permission not in record.permissions:
        return refuse(Reason.MISSING_CORROBORATION_PERMISSION, pv)
    if not _device_ok(deps, record, device_id, conn):
        return refuse(Reason.DEVICE_NOT_TRUSTED, pv)
    # P05 / P13: each member counts only once, and policy settings can't turn this off.
    if member_id in ctx.accepted_corroborator_ids:
        return refuse(Reason.DUPLICATE_MEMBER, pv)

    # Person 2 supplies the effective unlock timestamp. It already includes an accepted
    # early-corroboration request, so it isn't recalculated here.
    if received_at < timing_status["corroboration_available_at"]:
        return refuse(Reason.CORROBORATION_LOCKED, pv)

    if not timing_status["corroboration_available"]:
        raise DependencyUnavailable(
            "The timing service reports corroboration unavailable despite the submission time"
        )

    # Generation preflight is internal and never produces
    # a sealed acceptance result or a verified proof.
    if generation_preflight:
        if action != Action.CORROBORATE:
            raise ValueError("Invalid generation preflight")

        finalisation = deps.finalisations.get_finalisation_record(
            request_id,
            connection=conn,
        )

        if finalisation is not None:
            return refuse(Reason.DECISION_ALREADY_ACCEPTED, pv)

        return _Outcome(
            True,
            "GENERATION_AUTHORISED",
            pv,
            **base,
        )

    # All the off-chain eligibility checks passed. Next, verify the Midnight proof.
    return _proof_stage(
        deps,
        conn,
        ctx,
        policy,
        record,
        device_id,
        proof,
        verified_proof,
        require_preverified_proof,
        now,
        base,
    )


def authorize_proof_generation(
    *,
    connection,
    request,
    member,
    device_id,
    response,
    checked_at,
):
    """Read-only authorization for generating a corroboration proof.

    This does not authorize acceptance or issue a policy result.
    The normal two-stage verification remains mandatory.
    """
    if connection is None or not connection.in_transaction:
        raise RuntimeError("Active transaction required")

    if response not in (
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ):
        return False

    deps = get_dependencies()

    try:
        checked_at = _utc_datetime(checked_at)
        now = _utc_datetime(deps.now())

        if checked_at > now:
            return False

        out = _evaluate(
            deps,
            connection,
            request["circleId"],
            member["memberId"],
            Action.CORROBORATE,
            request["requesterId"],
            request["requestId"],
            request["expectedSenderId"],
            device_id,
            None,
            None,
            False,
            None,
            checked_at,
            now,
            generation_preflight=True,
        )

        return (
            out.eligible is True
            and out.reason == "GENERATION_AUTHORISED"
            and out.request_hash == request["requestHash"]
            and out.policy_version == request["policyVersion"]
        )

    except (
        DependencyUnavailable,
        ValueError,
        KeyError,
        TypeError,
    ):
        return False


def check_eligibility(circle_id: str, member_id: str, action: str, requester_id: Optional[str] = None,
                      request_id: Optional[str] = None, expected_sender_id: Optional[str] = None, device_id: Optional[str] = None,
                      proof: Optional[MidnightProofSubmission] = None, verified_proof: Optional[ProofVerificationResult] = None,
                      require_preverified_proof: bool = False, connection: Optional[sqlite3.Connection] = None,
                      received_at: Optional[datetime] = None, expected_policy_version: Optional[int] = None,
                      submission_id: Optional[str] = None, decision: Optional[str] = None,
                      response: Optional[str] = None) -> EligibilityResult:
    # Evaluate eligibility. Never writes.
    #
    # - member_id is a membership ID. requester_id and expected_sender_id are user IDs.
    # - connection: pass the caller's connection when inside a transaction. It's used for
    #   every lookup and is never committed, rolled back or closed here.
    # - received_at: when the backend first received the submission. REQUIRED for
    #   request-specific actions. The API captures it once and passes the same value to
    #   Stage 1 and Stage 2.
    # - verified_proof: the stage 1 result, for stage 2 of the two-stage flow. Only a result
    #   this service itself got from the verifier is accepted. Anything else is refused as
    #   PROOF_STALE. Stage 2 has to run on the caller's connection inside the active
    #   acceptance transaction.
    # - expected_policy_version: SELECT_EXPECTED_SENDER only. Refuse if the current version
    #   differs.
    # - submission_id: the original sub_<UUID4> submission ID generated at the API boundary
    #   (Person 2) and kept across retries. REQUIRED for request-specific actions
    #   (DIRECT_SENDER_RESPONSE, CORROBORATE, CANCEL_REQUEST). Stage 1 and Stage 2 must get
    #   the same value. It's covered by the result's authenticity seal and is separate from
    #   evaluation_id.
    # - Unreadable dependencies give a DEPENDENCY_UNAVAILABLE refusal. Database errors
    #   propagate.
    #
    # Repeated cancellation (contract for the workflow / API layer): CANCEL_REQUEST on a
    # request that's already cancelled, by the original requester, returns an INELIGIBLE
    # result with reason_code REQUEST_CANCELLED. It never becomes eligible again, so no second
    # policy decision can be recorded. Check is_idempotent_cancellation(result). When it's
    # True, return the existing cancelled state (owned by Person 2) and do NOT call
    # audit_refusal(), create a decision, or change the cancellation timestamp. A
    # non-requester gets CANCELLATION_NOT_ALLOWED instead, which is an ordinary refusal and
    # is audited as usual.
    if action not in Action.ALL:
        raise ValueError(f"unknown action: {action!r}")

    # Make sure the outcome fields fit the action. This is needed even when no proof was supplied.
    validate_action_outcome(
        action,
        decision,
        response,
        required=True,
    )

    # If a corroboration proof was supplied, check its type and make sure its response
    # matches the submitted response.
    if action == Action.CORROBORATE and proof is not None:
        if not isinstance(proof, MidnightProofSubmission):
            raise ValueError(
                "proof must be a MidnightProofSubmission"
            )

        if proof.response != response:
            raise ValueError(
                "proof response must match the submitted response"
            )

    if action == Action.SELECT_EXPECTED_SENDER and not requester_id:
        raise ValueError("requester_id is required when selecting an expected sender")

    if submission_id is not None and not _is_submission_id(submission_id):
        raise ValueError("submission_id must be a valid submission ID")

    if action != Action.SELECT_EXPECTED_SENDER and submission_id is None:
        raise ValueError("submission_id is required for request-specific actions")

    if require_preverified_proof and action != Action.CORROBORATE:
        raise ValueError(
            "require_preverified_proof is only valid for corroboration"
        )

    if require_preverified_proof and verified_proof is None:
        raise ValueError(
            "Stage 2 requires the preverified Stage 1 proof result"
        )
    deps = get_dependencies()

    # Stage 2 has to run inside the caller's active acceptance transaction.
    if verified_proof is not None or require_preverified_proof:
        if action != Action.CORROBORATE:
            raise ValueError(
                "Preverified proof is only valid for Stage 2 corroboration"
            )

        if connection is None or not connection.in_transaction:
            raise RuntimeError(
                "Stage 2 requires the caller's active acceptance transaction"
            )

    if action != Action.SELECT_EXPECTED_SENDER and received_at is None:
        raise ValueError(
            "received_at is required for request-specific actions"
        )

    if received_at is not None:
        received_at = _utc_datetime(received_at)

    evaluated_at = _utc_datetime(deps.now())

    if received_at is not None and received_at > evaluated_at:
        raise ValueError("received_at cannot be after the evaluation time")

    with _read_connection(connection) as conn:
        try:
            out = _evaluate(deps, conn, circle_id, member_id, action, requester_id, request_id,
                expected_sender_id, device_id, proof, verified_proof, require_preverified_proof,
                expected_policy_version, received_at, evaluated_at)
        except DependencyUnavailable:
            out = _Outcome(False, Reason.DEPENDENCY_UNAVAILABLE)

    # Keep the submitted outcome on both eligible and refused evaluations, so the refusal and
    # preliminary audit records hold the original value too.
    out = dataclasses.replace(
        out,
        decision=decision,
        response=response,
    )

    # TRANSACTIONAL is only set here, and only for a successful final evaluation on the
    # caller's active acceptance transaction.
    stage = EvaluationStage.PRELIMINARY

    if (
        out.eligible
        and connection is not None
        and connection.in_transaction
        and (
            (action == Action.CORROBORATE and verified_proof is not None)
            or action == Action.DIRECT_SENDER_RESPONSE
            or action == Action.CANCEL_REQUEST
        )
    ):
        stage = EvaluationStage.TRANSACTIONAL

    # Build every result, refusals and preliminary evaluations included.
    result = EligibilityResult(
        eligible=out.eligible,
        reason_code=out.reason,
        policy_version=out.policy_version,
        action=action,
        request_id=out.request_id or request_id,
        circle_id=circle_id,
        member_id=member_id,
        requester_id=out.requester_id or requester_id,
        expected_sender_id=out.expected_sender_id or expected_sender_id,
        device_id=out.device_id or device_id,
        request_hash=out.request_hash,
        proof_status=out.proof_status,
        verification_mode=out.verification_mode,
        proof_ref=out.proof_ref,
        proof_digest=out.proof_digest,
        evaluated_at=evaluated_at,
        received_at=received_at,
        stage=stage,
        submission_id=submission_id,
        decision=out.decision,
        response=out.response,
        verification=out.verification,
        expires_at=out.expires_at,
    )

    result = dataclasses.replace(
        result,
        _seal=_compute_seal(result),
    )

    if result.stage == EvaluationStage.TRANSACTIONAL:
        if connection is None:
            raise RuntimeError(
                "A connection is required for transactional evaluations"
            )

        _bind_evaluation_to_connection(
            result.evaluation_id,
            connection,
        )

    return result


# ---------------- persistence (separate from evaluation) ----------------
def record_accepted_policy_decision(
    *,
    connection: sqlite3.Connection,
    result: EligibilityResult,
    received_at: datetime,
    accepted_at: datetime,
) -> PolicyDecisionRecord:
    # Insert one complete successful policy decision.
    #
    # The caller owns the active acceptance transaction. This never commits, rolls back or
    # closes the connection.

    if not connection.in_transaction:
        raise RuntimeError(
            "An active acceptance transaction is required"
        )

    if not _is_authentic(result):
        raise ValueError("result was not issued by check_eligibility, or was modified")

    if not result.eligible:
        raise ValueError(
            "only an eligible result can be recorded as an accepted decision"
        )

    if result.action == Action.SELECT_EXPECTED_SENDER:
        raise ValueError(
            "expected-sender selection checks are not accepted decisions"
        )

    # A Stage 1 (PRELIMINARY) result must never be saved directly. The final eligibility
    # evaluation has to be TRANSACTIONAL and run inside the active acceptance transaction.
    if result.stage != EvaluationStage.TRANSACTIONAL:
        raise ValueError(
            "An accepted decision requires a successful Stage 2 (TRANSACTIONAL) eligibility evaluation"
        )

    # The decision has to be recorded on the very connection (transaction) the Stage 2 /
    # final evaluation ran on, not on another one opened afterwards.
    _require_bound_connection(result.evaluation_id, connection)

    if result.action == Action.CORROBORATE:
        if (
            result.proof_status != VERIFIED
            or not result.proof_ref
            or not result.proof_ref.strip()
            or not result.proof_digest
        ):
            raise ValueError("corroboration requires verified proof metadata, including proof_ref")

    if result.action == Action.CORROBORATE and (
        result.verification_mode not in get_dependencies().allowed_verification_modes
    ):
        raise ValueError("corroboration was not verified in an allowed verification mode")

    if result.request_id is None:
        raise ValueError("result is missing request_id")

    if result.submission_id is None:
        raise ValueError("result is missing submission_id")

    if not result.request_hash:
        raise ValueError("result is missing request_hash")

    if result.circle_id is None:
        raise ValueError("result is missing circle_id")

    if result.member_id is None:
        raise ValueError("result is missing member_id")

    if result.action is None:
        raise ValueError("result is missing action")

    if result.device_id is None:
        raise ValueError("result is missing device_id")

    if result.policy_version is None:
        raise ValueError("result is missing policy_version")

    if result.evaluated_at is None:
        raise ValueError("result is missing evaluated_at")

    if result.received_at is None:
        raise ValueError("result is missing received_at")

    if result.expires_at is None:
        raise ValueError("result is missing expires_at")

    for name, value in (
        ("evaluated_at", result.evaluated_at),
        ("received_at", result.received_at),
        ("received_at argument", received_at),
        ("accepted_at", accepted_at),
        ("expires_at", result.expires_at),
    ):
        if not isinstance(value, datetime):
            raise ValueError(f"{name} must be a datetime")

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{name} must be timezone-aware")

    received_at = _utc_datetime(received_at)
    accepted_at = _utc_datetime(accepted_at)
    evaluated_at = _utc_datetime(result.evaluated_at)
    result_received_at = _utc_datetime(result.received_at)
    expires_at = _utc_datetime(result.expires_at)

    # The acceptance workflow has to use the same receipt time that went into the
    # eligibility evaluation.
    if received_at != result_received_at:
        raise ValueError(
            "received_at must match the eligibility evaluation"
        )

    if accepted_at < received_at:
        raise ValueError("accepted_at cannot be before received_at")

    # accepted_at has to be the real acceptance time, so it can't be ahead of the shared clock.
    if accepted_at > _utc_datetime(get_dependencies().now()):
        raise ValueError("accepted_at cannot be in the future")

    if received_at >= expires_at:
        raise ValueError("received_at must be before request expiry")

    if evaluated_at >= expires_at:
        raise ValueError("evaluated_at must be before request expiry")

    if accepted_at >= expires_at:
        raise ValueError("accepted_at must be before request expiry")

    if accepted_at < evaluated_at:
        raise ValueError("accepted_at cannot be before evaluated_at")

    # P16.9: eligibility has to be evaluated at the time the response is accepted, so an old
    # evaluation can't be recorded as if it were current.
    max_age = get_dependencies().max_decision_age_seconds
    if (accepted_at - evaluated_at).total_seconds() > max_age:
        raise ValueError(
            "eligibility result is too old to record; re-evaluate inside the acceptance transaction"
        )

    if result.action == Action.CORROBORATE:
        stored = repo.get_proof_by_submission_id(result.submission_id, connection)
        if stored is None:
            raise ValueError("the original proof must be saved with save_proof_record first")
        if (
            stored.proof_ref != result.proof_ref
            or stored.proof_digest != result.proof_digest
            or stored.context_binding.member_id != result.member_id
            or stored.context_binding.device_id != result.device_id
            or stored.context_binding.response != result.response
            or result.verification is None
            or stored.context_binding != result.verification.context_binding
            or stored.verification_mode != result.verification_mode
        ):
            raise ValueError("the stored proof does not match the eligibility result")

    record = PolicyDecisionRecord(
        policy_decision_id="decision_" + uuid.uuid4().hex,
        request_id=result.request_id,
        circle_id=result.circle_id,
        member_id=result.member_id,
        device_id=result.device_id,
        action=result.action,
        eligible=True,
        reason_code=result.reason_code,
        policy_version=result.policy_version,
        evaluated_at=result.evaluated_at,
        received_at=received_at,
        accepted_at=accepted_at,
        proof_status=result.proof_status,
        verification_mode=result.verification_mode,
        proof_ref=result.proof_ref,
        proof_digest=result.proof_digest,
        request_hash=result.request_hash,
        submission_id=result.submission_id,
        decision=result.decision,
        response=result.response,
    )

    repo.insert_policy_decision(connection, record)
    return record


def _same_stored_identity(a: StoredProofRecord, b: StoredProofRecord) -> bool:
    # verified_at is deliberately not compared: a retry may re-verify the same proof.
    return (
        a.submission_id == b.submission_id
        and a.proof_ref == b.proof_ref
        and a.received_at == b.received_at
        and a.proof == b.proof
        and a.proof_digest == b.proof_digest
        and a.verification_mode == b.verification_mode
        and a.context_binding == b.context_binding
        and a.context_digest == b.context_digest
        and a.verifier_key_sha256 == b.verifier_key_sha256
    )


def save_proof_record(
    *,
    submission_id: str,
    received_at: datetime,
    proof: MidnightProofSubmission,
    verification: ProofVerificationResult,
    connection: Optional[sqlite3.Connection] = None,
) -> StoredProofRecord:
    # Durably store the original proof and its Stage 1 result. Call after Stage 1
    # succeeded and BEFORE the acceptance transaction starts. Idempotent per submission_id.
    deps = get_dependencies()

    if not _is_submission_id(submission_id):
        raise ValueError("submission_id must be a valid submission ID")
    if not isinstance(proof, MidnightProofSubmission):
        raise ValueError("proof must be a MidnightProofSubmission")
    if not isinstance(verification, ProofVerificationResult):
        raise ValueError("verification must be a ProofVerificationResult")
    if verification.status != VERIFIED:
        raise ValueError("only a VERIFIED result can be stored")
    if not _was_issued_by_service(verification):
        raise ValueError("verification was not issued by this service")
    if verification.verification_mode not in deps.allowed_verification_modes:
        raise ValueError("verification mode is not allowed")
    _validate_submission_binding(proof, verification.context_binding)
    from policy.models.proof import bound_proof_digest

    if verification.proof_digest != bound_proof_digest(
        proof.proof, verification.context_binding
    ):
        raise ValueError("verification belongs to a different proof")

    metadata = {}

    if verification.context_binding.context_version == 1:
        from policy.midnight.policy_verifier import NativePolicyVerifier
        from policy.midnight.context import context_digest
        from policy.midnight.proof_engine import VERIFIER_KEY_SHA256

        if not isinstance(deps.verifier, NativePolicyVerifier):
            raise ValueError("Native verifier required")

        metadata = {
            "context_digest": context_digest(
                verification.context_binding.as_context()
            ),
            "verifier_key_sha256": VERIFIER_KEY_SHA256,
        }

    record = StoredProofRecord(
        submission_id=submission_id,
        proof_ref=verification.proof_ref,
        received_at=_timestamp_to_seconds(received_at),
        proof=proof.proof,
        proof_digest=verification.proof_digest,
        verification_status=VERIFIED,
        verification_mode=verification.verification_mode,
        verified_at=verification.verified_at,
        context_binding=verification.context_binding,
        **metadata,
    )

    def _save(conn: sqlite3.Connection) -> StoredProofRecord:
        existing = repo.get_proof_by_submission_id(submission_id, conn)
        if existing is None:
            try:
                return repo.save_stored_proof(conn, record)
            except sqlite3.IntegrityError:
                existing = repo.get_proof_by_submission_id(submission_id, conn)
                if existing is None:
                    raise  # e.g. proof_ref already used by another submission
        if not _same_stored_identity(existing, record):
            raise sqlite3.IntegrityError(
                "submission_id already has a different stored proof"
            )
        return existing

    if connection is not None:
        return _save(connection)

    with deps.transaction() as conn:
        return _save(conn)


record_verified_proof = save_proof_record  # the other name used in the thread


def record_policy_refusal(connection: sqlite3.Connection, result: EligibilityResult) -> PolicyRefusalRecord:
    # Insert an audit row for a refusal on the given connection.
    #
    # Do NOT call this for a repeated cancellation (see is_idempotent_cancellation). That
    # case must not create another audit entry.

    if not _is_authentic(result):
        raise ValueError("result was not issued by check_eligibility, or was modified")

    if result.eligible:
        raise ValueError("only a refusal can be recorded as a refusal")

    if result.action is None:
        raise ValueError("result is missing action")

    if result.circle_id is None:
        raise ValueError("result is missing circle_id")

    if result.member_id is None:
        raise ValueError("result is missing member_id")

    if result.evaluated_at is None:
        raise ValueError("result is missing evaluated_at")

    record = PolicyRefusalRecord(
        refusal_id="refusal_" + uuid.uuid4().hex,
        evaluation_id=result.evaluation_id,
        action=result.action,
        circle_id=result.circle_id,
        member_id=result.member_id,
        reason_code=result.reason_code,
        evaluated_at=result.evaluated_at,
        request_id=result.request_id,
        device_id=result.device_id,
        policy_version=result.policy_version,
        proof_status=result.proof_status,
        verification_mode=result.verification_mode,
        request_hash=result.request_hash,
        received_at=result.received_at,
        submission_id=result.submission_id,
        decision=result.decision,
        response=result.response,
        proof_ref=result.proof_ref,
        proof_digest=result.proof_digest,
    )

    return repo.insert_policy_refusal(connection, record)


def audit_refusal(result: EligibilityResult) -> PolicyRefusalRecord:
    # Record a refusal in its OWN short transaction.
    #
    # Only call this after the acceptance transaction has rolled back and let go of its write
    # lock. A technical failure after an eligible result isn't a refusal and isn't recorded
    # here. Don't call it for a repeated cancellation (see is_idempotent_cancellation).
    with get_dependencies().transaction() as conn:
        return record_policy_refusal(conn, result)


def audit_preliminary_evaluations(
    results: List[EligibilityResult],
) -> List[PolicyPreliminaryEvaluationRecord]:
    # Save the original preliminary evaluations in one separate transaction.
    #
    # Only call this after the read-only evaluation transaction has closed. It doesn't
    # re-evaluate eligibility.

    records = []

    for result in results:
        if not _is_authentic(result):
            raise ValueError("an eligibility result was not issued by check_eligibility or was modified")

        if result.stage != EvaluationStage.PRELIMINARY:
            raise ValueError("only PRELIMINARY evaluations can be recorded as preliminary evaluations")

        if result.evaluated_at is None:
            raise ValueError("a preliminary result is missing evaluated_at")

        if result.action is None or result.circle_id is None or result.member_id is None:
            raise ValueError("a preliminary result is missing its evaluation context")

        records.append(
            PolicyPreliminaryEvaluationRecord(
                evaluation_id=result.evaluation_id,
                circle_id=result.circle_id,
                member_id=result.member_id,
                action=result.action,
                eligible=result.eligible,
                reason_code=result.reason_code,
                policy_version=result.policy_version,
                evaluated_at=result.evaluated_at,
                request_id=result.request_id,
                device_id=result.device_id,
                request_hash=result.request_hash,
                proof_status=result.proof_status,
                verification_mode=result.verification_mode,
                proof_digest=result.proof_digest,
                received_at=result.received_at,
                requester_id=result.requester_id,
                expected_sender_id=result.expected_sender_id,
                submission_id=result.submission_id,
                decision=result.decision,
                response=result.response,
            )
        )

    if not records:
        return []

    with get_dependencies().transaction() as conn:
        return repo.insert_preliminary_evaluations(conn, records)


# ---------------- retrieval (optional shared connection) ----------------
def get_current_family_policy(circle_id: str, connection: Optional[sqlite3.Connection] = None) -> Optional[Policy]:
    with _read_connection(connection) as conn:
        return repo.get_current_policy(conn, circle_id)


def get_family_policy_version(circle_id: str, policy_version: int, connection: Optional[sqlite3.Connection] = None) -> Optional[Policy]:
    with _read_connection(connection) as conn:
        return repo.get_policy_version(conn, circle_id, policy_version)


def get_request_policy_snapshot(
    request_id: str,
    connection: Optional[sqlite3.Connection] = None,
) -> Optional[Policy]:
    # Return the immutable policy version stored on the request.
    #
    # The request record has to hold a valid request ID, circle ID and policy version before
    # the matching historical policy is fetched.

    deps = get_dependencies()

    with _read_connection(connection) as conn:
        request = deps.requests.get_request(
            request_id,
            connection=conn,
        )

        if request is None:
            return None

        if not isinstance(request, Mapping):
            raise DependencyUnavailable(
                "The request service returned an invalid record"
            )

        if request.get("requestId") != request_id:
            raise DependencyUnavailable(
                "The request service returned a different request"
            )

        circle_id = request.get("circleId")
        policy_version = request.get("policyVersion")

        if not isinstance(circle_id, str) or not circle_id.strip():
            raise DependencyUnavailable(
                "The request service returned an invalid circle ID"
            )

        if type(policy_version) is not int or policy_version <= 0:
            raise DependencyUnavailable(
                "The request service returned an invalid policy version"
            )

        return repo.get_policy_version(
            conn,
            circle_id,
            policy_version,
        )


def get_request_policy_refusals(request_id: str, connection: Optional[sqlite3.Connection] = None) -> List[PolicyRefusalRecord]:
    with _read_connection(connection) as conn:
        return repo.fetch_request_policy_refusals(conn, request_id)


def get_policy_audit(circle_id: str, connection: Optional[sqlite3.Connection] = None):
    with _read_connection(connection) as conn:
        return repo.fetch_policy_audit(conn, circle_id)


def get_policy_decision(policy_decision_id: str, connection: Optional[sqlite3.Connection] = None) -> Optional[PolicyDecisionRecord]:
    with _read_connection(connection) as conn:
        return repo.fetch_policy_decision(conn, policy_decision_id)


def get_request_policy_decisions(request_id: str, connection: Optional[sqlite3.Connection] = None) -> List[PolicyDecisionRecord]:
    with _read_connection(connection) as conn:
        return repo.fetch_request_policy_decisions(conn, request_id)


def evaluate_eligible_senders(
    circle_id: str,
    requester_id: str,
    connection: Optional[sqlite3.Connection] = None,
) -> tuple[List[str], List[EligibilityResult]]:
    # Evaluate every potential sender and keep the original results.
    #
    # This doesn't save any audit records. The caller has to audit the returned results once
    # the read-only transaction has closed.

    deps = get_dependencies()

    with _read_connection(connection) as conn:
        policy = repo.get_current_policy(conn, circle_id)

        if policy is None:
            raise LookupError("No current policy exists for this circle")

        expected_version = policy.policy_version

        members = deps.memberships.get_circle_members(
            circle_id,
            connection=conn,
        )

        eligible = []
        results = []

        for member in members:
            result = check_eligibility(
                circle_id,
                member.member_id,
                Action.SELECT_EXPECTED_SENDER,
                requester_id=requester_id,
                connection=conn,
                expected_policy_version=expected_version,
            )

            if result.reason_code == Reason.DEPENDENCY_UNAVAILABLE:
                raise DependencyUnavailable(
                    "Eligibility could not be checked for every member"
                )

            if result.reason_code == Reason.POLICY_VERSION_CHANGED:
                raise DependencyUnavailable(
                    "Circle policy changed during sender listing; retry required"
                )

            results.append(result)

            if result.eligible:
                eligible.append(member.user_id)

        return eligible, results


def list_eligible_senders(
    circle_id: str,
    requester_id: str,
    connection: Optional[sqlite3.Connection] = None,
) -> List[str]:
    # Return the eligible senders and audit their preliminary evaluations.
    #
    # This convenience function owns the read and audits after its read connection closes.
    # Use evaluate_eligible_senders() instead when the caller needs to manage the read-only
    # connection.

    if connection is not None:
        raise ValueError(
            "Use evaluate_eligible_senders() with a caller-owned connection, "
            "then audit its results after that connection closes"
        )

    eligible, results = evaluate_eligible_senders(
        circle_id,
        requester_id,
    )

    audit_preliminary_evaluations(results)

    return eligible