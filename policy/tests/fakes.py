
"""In-memory stand-ins for Persons 1-4's components.

Test code only. These fakes implement the latest interfaces
expected by policy_service.eligibility.
"""

import dataclasses
import time
import uuid

from datetime import datetime, timedelta, timezone

from policy.models.policy_models import (
    DependencyUnavailable,
    MemberRecord,
    MembershipStatus,
    Permission,
    RequestContext,
    Role,
)

from policy.models.proof import (
    REJECTED,
    UNAVAILABLE,
    VERIFIED,
    issue_result,
)


UTC = timezone.utc

CIRCLE = "circle_perera"

T0 = datetime(
    2026, 11, 24, 12, 0, 0,
    tzinfo=UTC,
)

HASH = "ab" * 32
COMMIT = "cd" * 32

USERS = (
    "alex",
    "mum",
    "dilini",
    "kamal",
)


def mid(user: str) -> str:
    """Return the canonical membership ID for a user."""

    return f"member_perera_{user}"


def seeded_members():
    """Create the default circle membership records."""

    corroborator_roles = frozenset({
        Role.MEMBER,
        Role.CORROBORATOR,
    })

    corroborator_permissions = frozenset({
        Permission.CORROBORATE_REQUEST,
    })

    records = []

    for user in USERS:
        is_corroborator = user in ("dilini", "kamal")

        roles = (
            corroborator_roles
            if is_corroborator
            else frozenset({Role.MEMBER})
        )

        permissions = (
            corroborator_permissions
            if is_corroborator
            else frozenset()
        )

        records.append(
            MemberRecord(
                member_id=mid(user),
                circle_id=CIRCLE,
                user_id=user,
                status=MembershipStatus.ACTIVE,
                roles=roles,
                permissions=permissions,
            )
        )

    return records


class FakeMemberships:
    """Fake membership source using canonical membership IDs."""

    def __init__(self, records):
        self.records = {
            record.member_id: record
            for record in records
        }

        self.fail = False
        self.list_fail = False

        self.last_connection = None
        self.last_member_connection = None
        self.last_list_connection = None

    def get_member_by_id(
        self,
        member_id,
        connection=None,
    ):
        self.last_connection = connection
        self.last_member_connection = connection

        if self.fail:
            raise DependencyUnavailable(
                "membership service unavailable"
            )

        return self.records.get(member_id)

    def get_circle_members(
        self,
        circle_id,
        connection=None,
    ):
        self.last_connection = connection
        self.last_list_connection = connection

        if self.fail or self.list_fail:
            raise DependencyUnavailable(
                "circle membership listing unavailable"
            )

        return [
            record
            for record in self.records.values()
            if record.circle_id == circle_id
        ]

    def replace(self, member_id, **changes):
        """Replace a membership record for test scenarios."""

        self.records[member_id] = dataclasses.replace(
            self.records[member_id],
            **changes,
        )

    def add(self, record):
        self.records[record.member_id] = record

    def remove(self, member_id):
        self.records.pop(member_id, None)


class FakeDevices:
    """Fake device source using the latest DeviceSource interface."""

    def __init__(self):
        self.owner = {
            f"device_{user}": user
            for user in USERS
        }

        self.trusted = {
            f"device_{user}": True
            for user in USERS
        }

        self.fail = False
        self.list_fail = False
        self.trust_fail = False
        self.ownership_fail = False

        self.last_connection = None
        self.last_list_connection = None
        self.last_trust_connection = None
        self.last_ownership_connection = None

    def get_user_devices(
        self,
        user_id,
        connection=None,
    ):
        """Return the user's registered device records."""

        self.last_connection = connection
        self.last_list_connection = connection

        if self.fail or self.list_fail:
            raise DependencyUnavailable(
                "device listing unavailable"
            )

        records = []

        for device_id, owner_id in self.owner.items():
            if owner_id != user_id:
                continue

            records.append({
                "deviceId": device_id,
                "ownerId": owner_id,
                "deviceName": f"Test device for {owner_id}",
                "deviceType": "TEST_DEVICE",
                "status": (
                    "TRUSTED"
                    if self.trusted.get(device_id, False)
                    else "UNTRUSTED"
                ),
                "registeredAt": T0.isoformat(),
                "lastUsed": T0.isoformat(),
                "compromisedAt": None,
            })

        return sorted(
            records,
            key=lambda record: record["deviceId"],
        )

    def device_belongs_to_user(
        self,
        device_id,
        user_id,
        connection=None,
    ):
        self.last_connection = connection
        self.last_ownership_connection = connection

        if self.fail or self.ownership_fail:
            raise DependencyUnavailable(
                "device ownership lookup unavailable"
            )

        return self.owner.get(device_id) == user_id

    def is_device_trusted_now(
        self,
        device_id,
        connection=None,
    ):
        self.last_connection = connection
        self.last_trust_connection = connection

        if self.fail or self.trust_fail:
            raise DependencyUnavailable(
                "device trust lookup unavailable"
            )

        return self.trusted.get(device_id, False)


    def is_circle_device_trusted_now(
        self,
        *,
        device_id,
        circle_id,
        connection=None,
    ):
        if not isinstance(circle_id, str) or not circle_id.strip():
            raise ValueError("Circle ID required")

        self.last_trust_circle_id = circle_id

        circle_trust = getattr(
            self,
            "circle_trusted",
            None,
        )

        result = self.is_device_trusted_now(
            device_id,
            connection=connection,
        )

        if circle_trust is not None:
            return result and circle_trust.get(
                (circle_id, device_id),
                False,
            )

        return result


    def add_device(
        self,
        device_id,
        user_id,
        trusted=True,
    ):
        self.owner[device_id] = user_id
        self.trusted[device_id] = trusted

    def revoke_device(self, device_id):
        if device_id in self.trusted:
            self.trusted[device_id] = False

    def change_owner(self, device_id, user_id):
        self.owner[device_id] = user_id


class FakeRequests:
    """Fake request and challenge source.

    RequestContext is the authoritative in-memory representation
    used by these tests.
    """

    def __init__(self, clock=None):
        self.contexts = {}
        self.clock = clock or Clock(T0)
        self.timing_fail = False
        self.last_timing_connection = None
        self.fail = False
        self.request_fail = False
        self.challenge_fail = False
        self.evidence_fail = False
        self.last_connection = None
        self.last_request_connection = None
        self.last_challenge_connection = None
        self.last_evidence_connection = None

    def _context(
        self,
        request_id,
        connection=None,
    ):
        self.last_connection = connection

        if self.fail:
            raise DependencyUnavailable(
                "request service unavailable"
            )

        return self.contexts.get(request_id)

    def get_request(
        self,
        request_id,
        connection=None,
    ):
        self.last_connection = connection
        self.last_request_connection = connection

        if self.request_fail:
            raise DependencyUnavailable(
                "request lookup unavailable"
            )

        context = self._context(request_id, connection)

        if context is None:
            return None

        return {
            "requestId": context.request_id,
            "circleId": context.circle_id,
            "requesterId": context.requester_id,
            "expectedSenderId": context.expected_sender_id,
            "requestHash": context.request_hash,
            "policyVersion": context.policy_version,
            "createdAt": (
                context.created_at
                .isoformat()
                .replace("+00:00", "Z")
            ),
            "status": context.request_status,
            "earlyCorroborationRequestedAt": (
                context.early_corroboration_requested_at
                .isoformat()
                .replace("+00:00", "Z")
                if context.early_corroboration_requested_at
                else None
            ),
        }

    def get_challenge_for_request(
        self,
        request_id,
        connection=None,
    ):
        self.last_connection = connection
        self.last_challenge_connection = connection

        if self.challenge_fail:
            raise DependencyUnavailable(
                "challenge lookup unavailable"
            )

        context = self._context(request_id, connection)

        if context is None:
            return None

        return {
            "challengeId": context.challenge_id,
            "requestId": context.request_id,
            "requestHash": context.request_hash,
            "requesterId": context.requester_id,
            "expectedSenderId": context.expected_sender_id,
            "challengeCommitment": context.challenge_commitment,
            "issuedAt": (
                context.created_at
                .isoformat()
                .replace("+00:00", "Z")
            ),
            "expiresAt": (
                context.expires_at
                .isoformat()
                .replace("+00:00", "Z")
            ),
            "state": context.challenge_state,
        }

    def get_waiting_timing_status(
        self,
        *,
        request_id,
        connection,
    ):
        """Return deterministic timing information for eligibility tests."""

        self.last_connection = connection
        self.last_timing_connection = connection

        if self.timing_fail:
            raise DependencyUnavailable(
                "request timing lookup unavailable"
            )

        context = self._context(request_id, connection)

        if context is None:
            return None

        current_time = self.clock()

        # A normal request becomes eligible after five minutes.
        available_at = context.created_at + timedelta(minutes=5)

        # An explicitly recorded early-corroboration request
        # changes the effective unlock time.
        if context.early_corroboration_requested_at is not None:
            available_at = context.early_corroboration_requested_at

        available = (
            current_time >= available_at
            and current_time < context.expires_at
            and context.request_status == "delivered"
            and context.challenge_state == "issued"
            and not context.sender_decision_accepted
        )

        return {
            "requestId": context.request_id,
            "requestStatus": context.request_status,
            "challengeState": context.challenge_state,
            "serverTime": (
                current_time.isoformat().replace("+00:00", "Z")
            ),
            "expiresAt": (
                context.expires_at.isoformat().replace("+00:00", "Z")
            ),
            "corroborationAvailableAt": (
                available_at.isoformat().replace("+00:00", "Z")
            ),
            "corroborationAvailable": available,
            "earlyCorroborationRequestedAt": (
                context.early_corroboration_requested_at.isoformat()
                .replace("+00:00", "Z")
                if context.early_corroboration_requested_at
                else None
            ),
            "policyVersion": context.policy_version,
        }

    def get_accepted_corroborator_ids(
        self,
        request_id,
        connection=None,
    ):
        self.last_connection = connection
        self.last_evidence_connection = connection

        if self.evidence_fail:
            raise DependencyUnavailable(
                "corroboration evidence unavailable"
            )

        context = self._context(request_id, connection)

        if context is None:
            return frozenset()

        return context.accepted_corroborator_ids

    def has_accepted_sender_decision(
        self,
        request_id,
        connection=None,
    ):
        self.last_connection = connection
        self.last_evidence_connection = connection

        if self.evidence_fail:
            raise DependencyUnavailable(
                "sender decision evidence unavailable"
            )

        context = self._context(request_id, connection)

        if context is None:
            return False

        return context.sender_decision_accepted


class FakeVerifier:
    """Test-only Midnight verifier.

    Supported modes:

    VERIFIED
    REJECTED
    WRONG_CONTEXT
    UNAVAILABLE
    RAISE

    TEST_FAKE is not genuine Midnight verification.
    """

    def __init__(
        self,
        clock,
        mode="VERIFIED",
        delay=0.0,
        verification_mode="TEST_FAKE",
    ):
        self.clock = clock
        self.mode = mode
        self.delay = delay
        self.verification_mode = verification_mode

        self.calls = 0
        self.last_submission = None
        self.last_binding = None

    def verify(
        self,
        submission,
        binding,
    ):
        self.calls += 1

        self.last_submission = submission
        self.last_binding = binding

        if self.delay:
            time.sleep(self.delay)

        if self.mode == "RAISE":
            raise RuntimeError(
                "simulated verifier failure"
            )

        outcomes = {
            "VERIFIED": (
                VERIFIED,
                "PROOF_VALID",
            ),
            "REJECTED": (
                REJECTED,
                "PROOF_INVALID",
            ),
            "WRONG_CONTEXT": (
                REJECTED,
                "PROOF_WRONG_CONTEXT",
            ),
            "UNAVAILABLE": (
                UNAVAILABLE,
                "VERIFIER_UNAVAILABLE",
            ),
        }

        if self.mode not in outcomes:
            raise ValueError(
                f"Unsupported fake verifier mode: {self.mode}"
            )

        status, reason = outcomes[self.mode]

        proof_ref = (
            f"ref_{uuid.uuid4().hex[:12]}"
            if status == VERIFIED
            else None
        )

        verified_at = self.clock()

        return issue_result(
            status,
            None if status == VERIFIED else reason,
            submission,
            binding,
            verification_mode=self.verification_mode,
            verified_at=verified_at.replace(microsecond=0),
            proof_ref=proof_ref,
        )

class Clock:
    """Controllable clock for deterministic time tests."""

    def __init__(self, initial_time):
        self.t = initial_time

    def __call__(self):
        return self.t

    def advance(
        self,
        minutes=0,
        seconds=0,
    ):
        self.t += timedelta(
            minutes=minutes,
            seconds=seconds,
        )

        return self.t

    def set(self, value):
        self.t = value
        return self.t


def make_request(
    request_id="req_1",
    **overrides,
):
    """Create a default RequestContext for eligibility tests."""

    values = {
        "request_id": request_id,
        "circle_id": CIRCLE,
        "requester_id": "alex",
        "expected_sender_id": "mum",
        "request_hash": HASH,
        "policy_version": 1,
        "challenge_id": "ch_1",
        "challenge_commitment": COMMIT,
        "created_at": T0,
        "expires_at": T0 + timedelta(minutes=10),
        "request_status": "delivered",
        "challenge_state": "issued",
    }

    values.update(overrides)

    return RequestContext(**values)

def store_proof(env, stage1_result, connection=None):
    """Persist the Stage 1 proof, as Person 4 does between Stage 1 and Stage 2."""
    from policy.services.eligibility_service import save_proof_record

    return save_proof_record(
        submission_id=stage1_result.submission_id,
        received_at=stage1_result.received_at,
        proof=env.proof,
        verification=stage1_result.verification,
        connection=connection,
    )