"""Backend-only accepted decision trust storage."""

import json

from app import clock
from app.historical_trust_service import (
    REFERENCE_FIELDS,
    validate_historical_trust_reference,
)


def save_decision_trust(
    *,
    request_id,
    user_id,
    member_id,
    circle_id,
    device_id,
    signing_reference,
    acceptance_reference,
    connection,
):
    if connection is None or not connection.in_transaction:
        raise ValueError("Active caller-owned transaction required")

    for reference in (
        signing_reference,
        acceptance_reference,
    ):
        if not isinstance(reference, dict):
            raise ValueError("Invalid historical trust reference")

        if set(reference) != REFERENCE_FIELDS:
            raise ValueError("Invalid historical trust fields")

        if validate_historical_trust_reference(
            reference=reference,
            user_id=user_id,
            member_id=member_id,
            circle_id=circle_id,
            device_id=device_id,
            connection=connection,
        ) is not True:
            raise ValueError("DEVICE_NOT_TRUSTED")

    signing_time = clock.parse_internal_timestamp(
        signing_reference["observedAt"]
    )

    acceptance_time = clock.parse_internal_timestamp(
        acceptance_reference["observedAt"]
    )

    if signing_time > acceptance_time:
        raise ValueError("INVALID_TIMESTAMP_ORDER")

    row = connection.execute(
        """
        SELECT device_id, signed_at, accepted_at,
               signed_payload, signature, policy_decision_id,
               received_at, challenge_id, decision
        FROM decisions
        WHERE request_id = ?
        """,
        (request_id,),
    ).fetchone()

    if row is None:
        raise ValueError("Accepted decision not found")

    payload = json.loads(row[3])

    if not isinstance(payload, dict):
        raise ValueError("Invalid stored decision payload")

    expected_fields = {
        "requestId": request_id,
        "deviceId": device_id,
        "expectedSenderId": user_id,
        "signedAt": row[1],
        "challengeId": row[7],
        "decision": row[8],
    }

    if (
        row[0] != device_id
        or any(
            payload.get(field) != value
            for field, value in expected_fields.items()
        )
        or not row[4]
        or not row[5]
    ):
        raise ValueError("Historical evidence binding mismatch")

    if (
        clock.format_timestamp(signing_time) != row[1]
        or clock.format_timestamp(acceptance_time) != row[2]
    ):
        raise ValueError("Historical timestamp binding mismatch")

    received_time = clock.parse_internal_timestamp(row[6])
    expiry_time = clock.parse_internal_timestamp(
        payload["expiresAt"]
    )

    if not (
        clock.parse_internal_timestamp(row[1])
        <= received_time
        <= clock.parse_internal_timestamp(row[2])
        < expiry_time
    ):
        raise ValueError("INVALID_TIMESTAMP_ORDER")

    connection.execute(
        """
        INSERT INTO decision_historical_trust (
            request_id,
            signing_reference,
            acceptance_reference
        )
        VALUES (?, ?, ?)
        """,
        (
            request_id,
            json.dumps(
                signing_reference,
                sort_keys=True,
                allow_nan=False,
                separators=(",", ":"),
            ),
            json.dumps(
                acceptance_reference,
                sort_keys=True,
                allow_nan=False,
                separators=(",", ":"),
            ),
        ),
    )


def get_decision_trust(*, request_id, connection):
    row = connection.execute(
        """
        SELECT signing_reference, acceptance_reference
        FROM decision_historical_trust
        WHERE request_id = ?
        """,
        (request_id,),
    ).fetchone()

    if row is None:
        return None

    return {
        "signingReference": json.loads(row[0]),
        "acceptanceReference": json.loads(row[1]),
    }
