import sqlite3
from datetime import datetime

from decisions.policy_service import PolicyService


class PolicyEligibilityError(Exception):

    def __init__(self, reason_code: str):

        self.reason_code = reason_code
        super().__init__(reason_code)


def verify_sender_eligibility(
    *,
    policy_service: PolicyService,
    circle_id: str,
    member_id: str,
    requester_id: str,
    expected_sender_id: str,
    authenticated_user_id: str,
    request_id: str,
    device_id: str,
    policy_version: int,
    connection: sqlite3.Connection,
    decision: str,
    submission_id: str,
    received_at: datetime,
):
    """
    Verify direct sender eligibility using
    the authoritative family policy service.

    Return the original authoritative eligibility result.
    """

    # Require an active shared transaction.
    if not connection.in_transaction:

        raise RuntimeError(
            "An active shared transaction is required"
        )

    # Require valid identity and request identifiers.
    identifiers = (
        circle_id,
        member_id,
        requester_id,
        expected_sender_id,
        authenticated_user_id,
        request_id,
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

    # Only the expected sender can directly respond.
    if authenticated_user_id != expected_sender_id:

        raise PolicyEligibilityError(
            "NOT_EXPECTED_SENDER"
        )

    # The requester cannot authorise their own request.
    if requester_id == expected_sender_id:

        raise PolicyEligibilityError(
            "IS_REQUESTER"
        )

    # Validate the request's immutable policy version.
    if (
        type(policy_version) is not int
        or not 1 <= policy_version <= 9007199254740991
    ):

        raise PolicyEligibilityError(
            "INVALID_POLICY_VERSION"
        )

    # Delegate eligibility evaluation to Person 5.
    result = policy_service.check_eligibility(
        circle_id=circle_id,
        member_id=member_id,
        action="DIRECT_SENDER_RESPONSE",
        requester_id=requester_id,
        request_id=request_id,
        expected_sender_id=expected_sender_id,
        device_id=device_id,
        proof=None,
        decision=decision,
        submission_id=submission_id,
        received_at=received_at,
        connection=connection,
    )

    # Fail closed if the eligibility response is invalid.
    if type(result.eligible) is not bool:

        raise PolicyEligibilityError(
            "INVALID_POLICY_RESPONSE"
        )

    # Reject unsuccessful eligibility evaluations.
    if result.eligible is not True:

        reason_code = result.reason_code

        if (
            not isinstance(reason_code, str)
            or not reason_code.strip()
        ):

            reason_code = "INVALID_POLICY_RESPONSE"

        raise PolicyEligibilityError(reason_code)

    # Require the original request's policy version.
    if (
        type(result.policy_version) is not int
        or result.policy_version != policy_version
    ):

        raise PolicyEligibilityError(
            "POLICY_VERSION_MISMATCH"
        )

    # Direct sender decisions do not require Midnight proof.
    if result.proof_status is not None:

        raise PolicyEligibilityError(
            "INVALID_POLICY_RESPONSE"
        )

    return result
