import sqlite3
from datetime import datetime

from decisions.policy_service import PolicyService
from decisions.policy_validation import PolicyEligibilityError
from decisions.decision_pipeline import parse_utc_timestamp

def verify_policy_decision_record(
    *,
    policy_service: PolicyService,
    policy_decision_id: str,
    request_id: str,
    circle_id: str,
    member_id: str,
    device_id: str,
    policy_version: int,
    submission_id: str,
    decision: str,
    request_hash: str,
    connection: sqlite3.Connection,
) -> bool:
    """
    Verify the persisted policy decision associated
    with a direct sender response.
    """

    # Require an active shared transaction.
    if not connection.in_transaction:

        raise RuntimeError(
            "An active shared transaction is required"
        )

    # Validate all required identifiers.
    identifiers = (
        policy_decision_id,
        request_id,
        circle_id,
        member_id,
        device_id,
    )

    if any(
        not isinstance(value, str)
        or not value.strip()
        for value in identifiers
    ):

        raise PolicyEligibilityError(
            "INVALID_REQUEST"
        )

    # Validate the expected policy version.
    if (
        type(policy_version) is not int
        or not 1 <= policy_version <= 9007199254740991
    ):

        raise PolicyEligibilityError(
            "INVALID_POLICY_VERSION"
        )

    # Retrieve the original authoritative record.
    record = policy_service.get_policy_decision(
        policy_decision_id,
        connection=connection,
    )

    if record is None:

        raise PolicyEligibilityError(
            "POLICY_DECISION_NOT_FOUND"
        )

    # Verify the policy decision identity.
    if record.policy_decision_id != policy_decision_id:

        raise PolicyEligibilityError(
            "POLICY_DECISION_ID_MISMATCH"
        )

    # Prevent reuse across different requests.
    if record.request_id != request_id:

        raise PolicyEligibilityError(
            "POLICY_REQUEST_MISMATCH"
        )

    # Prevent reuse across different family circles.
    if record.circle_id != circle_id:

        raise PolicyEligibilityError(
            "POLICY_CIRCLE_MISMATCH"
        )

    # Verify the evaluated membership.
    if record.member_id != member_id:

        raise PolicyEligibilityError(
            "POLICY_MEMBER_MISMATCH"
        )

    # Verify the evaluated signing device.
    if record.device_id != device_id:

        raise PolicyEligibilityError(
            "POLICY_DEVICE_MISMATCH"
        )

    # Require the correct eligibility action.
    if record.action != "DIRECT_SENDER_RESPONSE":

        raise PolicyEligibilityError(
            "POLICY_ACTION_MISMATCH"
        )

    # Only successful policy evaluations are accepted.
    if record.eligible is not True:

        raise PolicyEligibilityError(
            "POLICY_DECISION_NOT_ELIGIBLE"
        )

    # Verify the original request policy version.
    if (
        type(record.policy_version) is not int
        or record.policy_version != policy_version
    ):

        raise PolicyEligibilityError(
            "POLICY_VERSION_MISMATCH"
        )

    # Require a valid policy reason.
    if (
        not isinstance(record.reason_code, str)
        or not record.reason_code.strip()
    ):

        raise PolicyEligibilityError(
            "INVALID_POLICY_RESPONSE"
        )

    if (record.submission_id != submission_id or record.decision != decision
            or record.request_hash != request_hash or record.response is not None
            or record.proof_ref is not None or record.proof_digest is not None):
        raise PolicyEligibilityError("INVALID_POLICY_RESPONSE")

    # Direct sender responses do not require Midnight.
    if record.proof_status is not None:

        raise PolicyEligibilityError(
            "INVALID_POLICY_RESPONSE"
        )

    if record.verification_mode is not None:

        raise PolicyEligibilityError(
            "INVALID_POLICY_RESPONSE"
        )

    return True

def verify_policy_acceptance_timestamps(
    *,
    policy_service: PolicyService,
    policy_decision_id: str,
    http_received_at: datetime,
    issued_at: str,
    signed_at: str,
    received_at: str,
    accepted_at: str,
    expires_at: str,
    connection: sqlite3.Connection,
) -> bool:

    if not connection.in_transaction:
        raise RuntimeError(
            "An active shared transaction is required"
        )

    record = policy_service.get_policy_decision(
        policy_decision_id,
        connection=connection,
    )

    if record is None:
        raise PolicyEligibilityError(
            "POLICY_DECISION_NOT_FOUND"
        )

    if record.policy_decision_id != policy_decision_id:
        raise PolicyEligibilityError(
            "POLICY_DECISION_ID_MISMATCH"
        )

    if record.eligible is not True:
        raise PolicyEligibilityError(
            "POLICY_DECISION_NOT_ELIGIBLE"
        )

    if record.received_at != http_received_at:
        raise PolicyEligibilityError(
            "POLICY_RECEIVED_TIME_MISMATCH"
        )

    if record.accepted_at != parse_utc_timestamp(accepted_at):
        raise PolicyEligibilityError(
            "POLICY_ACCEPTED_TIME_MISMATCH"
        )

    issued = parse_utc_timestamp(issued_at)
    signed = parse_utc_timestamp(signed_at)
    received = parse_utc_timestamp(received_at)
    accepted = parse_utc_timestamp(accepted_at)
    expires = parse_utc_timestamp(expires_at)

    evaluated = record.evaluated_at
    if not isinstance(evaluated, datetime) or evaluated.utcoffset() is None:
        raise PolicyEligibilityError("INVALID_POLICY_EVALUATION_TIME")

    if not (
        issued <= http_received_at <= signed <= received
        <= accepted < expires
    ):
        raise PolicyEligibilityError(
            "INVALID_ACCEPTANCE_TIMING"
        )

    if not http_received_at <= evaluated <= accepted:
        raise PolicyEligibilityError(
            "INVALID_POLICY_EVALUATION_TIME"
        )

    return True
