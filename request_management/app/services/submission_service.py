"""
DeepProof - Shared Submission Service

Owner: Person 2

Provides backend-owned submission identity and
timestamp infrastructure for:

- Direct sender responses
- Corroboration submissions
- Request cancellation

Submission identity must remain unchanged
throughout internal retries.
"""

import re

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from request_management.app.services.lifecycle_clock import (
    lifecycle_now_datetime,
)


# --------------------------------------------------
# 1. Submission identifier contract
# --------------------------------------------------

SUBMISSION_ID_PREFIX = "sub_"

SUBMISSION_ID_PATTERN = re.compile(
    r"sub_[0-9a-f]{8}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{4}-"
    r"[0-9a-f]{12}"
)


# --------------------------------------------------
# 2. Submission identifier generation
# --------------------------------------------------

def generate_submission_id() -> str:
    """
    Generate a new backend-owned submission ID.

    Each new HTTP submission receives a new
    lowercase, hyphenated UUID version 4 identifier.

    Internal retries must reuse the original
    identifier rather than call this function again.
    """

    return f"{SUBMISSION_ID_PREFIX}{uuid4()}"


# --------------------------------------------------
# 3. Submission identifier validation
# --------------------------------------------------

def validate_submission_id(
    submission_id: str,
) -> str:
    """
    Validate the agreed submission ID contract.

    Required format:

        sub_<lowercase-hyphenated-uuid4>

    Return the original identifier unchanged.

    Invalid identifiers must not be normalised,
    repaired or silently replaced.
    """

    if not isinstance(submission_id, str):

        raise TypeError(
            "Submission ID must be a string."
        )

    if SUBMISSION_ID_PATTERN.fullmatch(
        submission_id
    ) is None:

        raise ValueError(
            "Invalid submission ID format."
        )

    uuid_value = UUID(
        submission_id[len(SUBMISSION_ID_PREFIX):]
    )

    if uuid_value.version != 4:

        raise ValueError(
            "Submission ID must contain a UUID version 4."
        )

    return submission_id



# --------------------------------------------------
# 4. Submission timestamp validation
# --------------------------------------------------

def validate_submission_timestamp(
    received_at: datetime,
) -> datetime:
    """
    Validate the original HTTP submission timestamp.

    Requirements:
    - Python datetime instance
    - Timezone-aware
    - UTC offset of zero
    - Second-level precision

    Invalid timestamps must not be silently repaired.
    """

    if not isinstance(received_at, datetime):

        raise TypeError(
            "Submission timestamp must be a datetime."
        )

    if (
        received_at.tzinfo is None
        or received_at.utcoffset() is None
    ):

        raise ValueError(
            "Submission timestamp must be timezone-aware."
        )

    if received_at.utcoffset() != timedelta(0):

        raise ValueError(
            "Submission timestamp must be UTC."
        )

    if received_at.microsecond != 0:

        raise ValueError(
            "Submission timestamp must have "
            "second-level precision."
        )

    return received_at



# --------------------------------------------------
# 5. Immutable submission context
# --------------------------------------------------

@dataclass(frozen=True, slots=True)
class SubmissionContext:
    """
    Original backend-owned HTTP submission context.

    Created once for each new HTTP submission.

    The same submission ID and original received_at
    must be preserved throughout internal retries.

    This context does not establish authentication,
    device trust, policy eligibility or acceptance.
    """

    submission_id: str

    received_at: datetime

    def __post_init__(self) -> None:

        validate_submission_id(
            self.submission_id
        )

        validate_submission_timestamp(
            self.received_at
        )



# --------------------------------------------------
# 6. Authoritative submission timestamp capture
# --------------------------------------------------

def capture_submission_timestamp() -> datetime:
    """
    Capture the original submission timestamp
    using the configured authoritative clock.

    The clock is read exactly once.

    The returned timestamp must satisfy the
    shared submission timestamp contract.
    """

    received_at = lifecycle_now_datetime()

    return validate_submission_timestamp(
        received_at
    )



# --------------------------------------------------
# 7. New submission context creation
# --------------------------------------------------

def create_submission_context() -> SubmissionContext:
    """
    Create the original backend-owned context
    for a new HTTP submission.

    Capture the authoritative timestamp once
    and generate a new submission identifier once.

    Internal retries must reuse the returned
    context rather than call this function again.

    No authentication, policy evaluation,
    evidence signing or persistence is performed.
    """

    received_at = capture_submission_timestamp()

    submission_id = generate_submission_id()

    return SubmissionContext(
        submission_id=submission_id,
        received_at=received_at,
    )
