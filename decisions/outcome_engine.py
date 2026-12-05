import re
from datetime import datetime, timedelta, timezone

from shared.schemas import OutcomeType


def parse_utc(value: str) -> datetime:
    """Parse an exact UTC ISO 8601 timestamp."""

    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")

    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T"
        r"[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
        value,
    ):
        raise ValueError("Invalid UTC timestamp format")

    return datetime.strptime(
        value,
        "%Y-%m-%dT%H:%M:%SZ",
    ).replace(tzinfo=timezone.utc)


def require_aware(value: datetime) -> datetime:
    """Require a timezone-aware datetime."""

    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError("Times must be timezone-aware")

    return value.astimezone(timezone.utc)


def build_result(
    *,
    outcome: OutcomeType,
    reason: str,
    reason_code: str,
    policy_version: int,
    is_final: bool,
) -> dict:
    """Build a structured outcome evaluation result."""

    return {
        "outcome": outcome.value,
        "reason": reason,
        "reasonCode": reason_code,
        "policyVersion": policy_version,
        "isFinal": is_final,
    }


def evaluate_outcome(
    *,
    sender_decision: dict | None,
    corroborations: list[dict],
    expires_at: datetime,
    current_time: datetime,
    issued_at: datetime,
    requester_member_id: str,
    expected_sender_member_id: str,
    policy_version: int,
    required_corroborations: int,
    corroboration_unlock_minutes: int,
    early_corroboration_allowed: bool,
    early_corroboration_requested_at: datetime | None = None,
) -> dict:
    """
    Evaluate historically accepted evidence using the
    original immutable policy snapshot.

    Evidence must come from authoritative repositories
    and must already have passed acceptance validation.

    This function does not re-evaluate current membership,
    permissions, roles or device trust.

    This function evaluates outcomes but does not persist
    authoritative finalisation records.
    """

    # 1. Validate original policy configuration.

    if (
        type(policy_version) is not int
        or not 1 <= policy_version <= 9007199254740991
    ):
        raise ValueError("Invalid policy version")

    if (
        type(required_corroborations) is not int
        or required_corroborations < 1
    ):
        raise ValueError("Invalid corroboration threshold")

    if (
        type(corroboration_unlock_minutes) is not int
        or corroboration_unlock_minutes < 0
    ):
        raise ValueError("Invalid corroboration unlock")

    if type(early_corroboration_allowed) is not bool:
        raise ValueError("Invalid early corroboration policy")

    # 2. Validate authoritative membership identifiers.

    if (
        not isinstance(requester_member_id, str)
        or not requester_member_id.strip()
        or not isinstance(expected_sender_member_id, str)
        or not expected_sender_member_id.strip()
        or requester_member_id == expected_sender_member_id
    ):
        raise ValueError("Invalid membership identifiers")

    # 3. Validate authoritative timestamps.

    issued_at = require_aware(issued_at)
    expires_at = require_aware(expires_at)
    current_time = require_aware(current_time)

    if expires_at <= issued_at:
        raise ValueError("Invalid challenge deadline")

    if current_time < issued_at:
        raise ValueError("Current time precedes issuance")

    unlock_at = issued_at + timedelta(
        minutes=corroboration_unlock_minutes
    )

    if unlock_at >= expires_at:
        raise ValueError("Invalid corroboration window")

    # 4. Apply requester-initiated early corroboration.

    if early_corroboration_requested_at is not None:

        early_at = require_aware(
            early_corroboration_requested_at
        )

        if not early_corroboration_allowed:
            raise ValueError(
                "Early corroboration is not permitted"
            )

        if not (
            issued_at <= early_at < expires_at
            and early_at <= current_time
        ):
            raise ValueError(
                "Invalid early corroboration timestamp"
            )

        unlock_at = min(unlock_at, early_at)

    # 5. Accepted direct sender evidence takes precedence.

    if sender_decision is not None:

        signed_payload = sender_decision["signedPayload"]

        if (
            type(signed_payload.get("policyVersion")) is not int
            or signed_payload["policyVersion"] != policy_version
        ):
            raise ValueError("Sender policy version mismatch")

        signed_at = parse_utc(signed_payload["signedAt"])
        received_at = parse_utc(sender_decision["receivedAt"])
        accepted_at = parse_utc(sender_decision["acceptedAt"])

        if not (
            issued_at <= signed_at
            <= received_at <= accepted_at < expires_at
        ):
            raise ValueError("Invalid sender acceptance timing")

        if accepted_at > current_time:
            raise ValueError("Sender acceptance is in the future")

        decision = signed_payload["decision"]

        if decision == "CONFIRMED":
            return build_result(
                outcome=OutcomeType.DIRECTLY_AUTHORISED,
                reason="Expected sender confirmed",
                reason_code="SENDER_CONFIRMED",
                policy_version=policy_version,
                is_final=True,
            )

        if decision == "REJECTED":
            return build_result(
                outcome=OutcomeType.REJECTED,
                reason="Expected sender rejected",
                reason_code="SENDER_REJECTED",
                policy_version=policy_version,
                is_final=True,
            )

        raise ValueError("Invalid sender decision")

    # 6. No final corroboration outcome before expiry.

    if current_time < expires_at:
        return build_result(
            outcome=OutcomeType.UNVERIFIED,
            reason="Awaiting responses",
            reason_code="AWAITING_RESPONSES",
            policy_version=policy_version,
            is_final=False,
        )

    # 7. Evaluate historically accepted corroborations.

    supporting_ids = set()
    concern_ids = set()
    seen_ids = set()

    for item in corroborations:

        if item.get("verified") is not True:
            raise ValueError("Unverified accepted evidence")

        if item.get("eligible") is not True:
            raise ValueError("Ineligible accepted evidence")

        signed_payload = item["signedPayload"]

        if signed_payload.get("decision") != "CORROBORATED":
            raise ValueError("Invalid corroboration decision")

        if (
            type(signed_payload.get("policyVersion")) is not int
            or signed_payload["policyVersion"] != policy_version
        ):
            raise ValueError("Corroboration policy mismatch")

        corroborator_id = signed_payload.get("corroboratorId")

        if (
            not isinstance(corroborator_id, str)
            or not corroborator_id.strip()
        ):
            raise ValueError("Invalid corroborator membership ID")

        if corroborator_id in (
            requester_member_id,
            expected_sender_member_id,
        ):
            raise ValueError("Excluded member corroboration")

        if corroborator_id in seen_ids:
            raise ValueError("Duplicate accepted corroborator")

        signed_at = parse_utc(signed_payload["signedAt"])
        received_at = parse_utc(item["receivedAt"])
        accepted_at = parse_utc(item["acceptedAt"])

        if not (
            unlock_at <= signed_at
            <= received_at <= accepted_at < expires_at
        ):
            raise ValueError("Invalid corroboration timing")

        response = signed_payload.get("response")

        if response == "SUPPORTS_REQUEST":
            supporting_ids.add(corroborator_id)

        elif response == "RAISES_CONCERN":
            concern_ids.add(corroborator_id)

        else:
            raise ValueError("Invalid corroboration response")

        seen_ids.add(corroborator_id)

    # 8. Apply P15 concern-blocking outcome rules.

    if supporting_ids and concern_ids:
        return build_result(
            outcome=OutcomeType.UNVERIFIED,
            reason="Supporting and conflicting responses received",
            reason_code="CORROBORATION_CONFLICT",
            policy_version=policy_version,
            is_final=True,
        )

    if concern_ids:
        return build_result(
            outcome=OutcomeType.UNVERIFIED,
            reason="Trusted contacts raised concerns",
            reason_code="CORROBORATION_CONCERN",
            policy_version=policy_version,
            is_final=True,
        )

    if len(supporting_ids) >= required_corroborations:
        return build_result(
            outcome=OutcomeType.CORROBORATED_NOT_AUTHORISED,
            reason="Corroboration threshold met without direct authorisation",
            reason_code="THRESHOLD_MET",
            policy_version=policy_version,
            is_final=True,
        )

    if supporting_ids:
        return build_result(
            outcome=OutcomeType.UNVERIFIED,
            reason="Insufficient supporting responses",
            reason_code="THRESHOLD_NOT_MET",
            policy_version=policy_version,
            is_final=True,
        )

    return build_result(
        outcome=OutcomeType.UNVERIFIED,
        reason="No accepted corroboration responses",
        reason_code="NO_CORROBORATION",
        policy_version=policy_version,
        is_final=True,
    )