import sqlite3

from datetime import datetime, timedelta, timezone

from decisions.corroboration_service import (
    CorroborationService,
)

from decisions.corroboration_validation import (
    verify_corroboration_binding,
    CorroborationEvidenceError,
)

from shared.corroboration_schemas import (
    validate_utc_timestamp,
)


def parse_timestamp(value: str) -> datetime:

    validate_utc_timestamp(value)

    return datetime.strptime(
        value,
        "%Y-%m-%dT%H:%M:%SZ",
    ).replace(tzinfo=timezone.utc)


def collect_verified_corroborations(
    *,
    corroboration_service: CorroborationService,
    request: dict,
    challenge: dict,
    requester_member_id: str,
    expected_sender_member_id: str,
    corroboration_unlock_minutes: int,
    early_corroboration_allowed: bool,
    current_time: datetime,
    early_corroboration_requested_at: str | None = None,
    connection: sqlite3.Connection,
) -> list[dict]:
    """
    Retrieve and validate previously accepted
    corroboration evidence for outcome evaluation.
    """

    # Require an active shared transaction.
    if not connection.in_transaction:

        raise RuntimeError(
            "An active shared transaction is required"
        )

    # Validate policy timing configuration.
    if (
        type(corroboration_unlock_minutes) is not int
        or corroboration_unlock_minutes < 0
        or type(early_corroboration_allowed) is not bool
    ):

        raise CorroborationEvidenceError(
            "INVALID_POLICY_CONFIGURATION"
        )

    # Require the authoritative shared clock.
    if (
        not isinstance(current_time, datetime)
        or current_time.utcoffset() is None
    ):

        raise CorroborationEvidenceError(
            "INVALID_CURRENT_TIME"
        )

    current_time = current_time.astimezone(
        timezone.utc
    )

    # Retrieve authoritative challenge timestamps.
    try:

        issued_at = parse_timestamp(
            challenge["issuedAt"]
        )

        expires_at = parse_timestamp(
            challenge["expiresAt"]
        )

        unlock_at = issued_at + timedelta(
            minutes=corroboration_unlock_minutes
        )

    except (
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
    ) as exc:

        raise CorroborationEvidenceError(
            "INVALID_CORROBORATION_WINDOW"
        ) from exc

    # Validate the normal corroboration window.
    if (
        expires_at <= issued_at
        or unlock_at >= expires_at
        or current_time < issued_at
    ):

        raise CorroborationEvidenceError(
            "INVALID_CORROBORATION_WINDOW"
        )

    # Apply an authorised early corroboration request.
    if early_corroboration_requested_at is not None:

        if not early_corroboration_allowed:

            raise CorroborationEvidenceError(
                "EARLY_CORROBORATION_NOT_ALLOWED"
            )

        try:

            early_at = parse_timestamp(
                early_corroboration_requested_at
            )

        except (TypeError, ValueError) as exc:

            raise CorroborationEvidenceError(
                "INVALID_EARLY_CORROBORATION_TIME"
            ) from exc

        if not (
            issued_at <= early_at < expires_at
            and early_at <= current_time
        ):
            raise CorroborationEvidenceError(
                "INVALID_EARLY_CORROBORATION_TIME"
            )
        unlock_at = min(unlock_at, early_at)

    # Validate the authoritative request identifier.
    request_id = request.get("requestId")

    if (
        not isinstance(request_id, str)
        or not request_id.strip()
        or challenge.get("requestId") != request_id
    ):

        raise CorroborationEvidenceError(
            "REQUEST_CHALLENGE_MISMATCH"
        )

    # Retrieve accepted evidence from Person 4.
    evidence_list = (
        corroboration_service.get_verified_corroborations(
            request_id,
            connection=connection,
        )
    )

    # Invalid service responses must fail closed.
    if not isinstance(evidence_list, list):

        raise CorroborationEvidenceError(
            "INVALID_CORROBORATION_RESPONSE"
        )

    seen_members = set()
    seen_policy_decisions = set()

    for evidence in evidence_list:

        # Validate evidence structure and binding.
        verify_corroboration_binding(
            evidence=evidence,
            request=request,
            challenge=challenge,
            requester_member_id=requester_member_id,
            expected_sender_member_id=(
                expected_sender_member_id
            ),
        )

        payload = evidence["signedPayload"]

        corroborator_id = payload["corroboratorId"]

        policy_decision_id = evidence[
            "policyDecisionId"
        ]

        # Each authoritative member counts only once.
        if corroborator_id in seen_members:

            raise CorroborationEvidenceError(
                "DUPLICATE_CORROBORATOR"
            )

        # Prevent reuse of policy decision references.
        if policy_decision_id in seen_policy_decisions:

            raise CorroborationEvidenceError(
                "DUPLICATE_POLICY_DECISION"
            )

        # Parse original evidence timestamps.
        signed_at = parse_timestamp(
            payload["signedAt"]
        )

        received_at = parse_timestamp(
            evidence["receivedAt"]
        )

        accepted_at = parse_timestamp(
            evidence["acceptedAt"]
        )

        # Evidence must have been accepted within
        # the authorised corroboration window.
        if not (
            unlock_at
            <= signed_at
            <= received_at
            <= accepted_at
            < expires_at
        ):

            raise CorroborationEvidenceError(
                "INVALID_CORROBORATION_TIMING"
            )

        # Accepted evidence cannot come from the future.
        if accepted_at > current_time:

            raise CorroborationEvidenceError(
                "FUTURE_CORROBORATION_EVIDENCE"
            )

        seen_members.add(corroborator_id)

        seen_policy_decisions.add(
            policy_decision_id
        )

    # Preserve all original accepted evidence.
    return evidence_list