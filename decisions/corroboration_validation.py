import hmac

from pydantic import ValidationError

from shared.corroboration_schemas import (
    AcceptedCorroborationEvidence,
)


class CorroborationEvidenceError(Exception):

    def __init__(self, reason_code: str):

        self.reason_code = reason_code
        super().__init__(reason_code)


def verify_corroboration_binding(
    *,
    evidence: dict,
    request: dict,
    challenge: dict,
    requester_member_id: str,
    expected_sender_member_id: str,
) -> bool:
    """
    Verify accepted corroboration evidence against
    authoritative request and challenge records.
    """

    # Validate evidence structure.
    try:

        AcceptedCorroborationEvidence.model_validate(
            evidence
        )

    except ValidationError as exc:

        raise CorroborationEvidenceError(
            "INVALID_CORROBORATION_EVIDENCE"
        ) from exc

    payload = evidence["signedPayload"]

    # Validate authoritative membership identifiers.
    for member_id in (
        requester_member_id,
        expected_sender_member_id,
    ):

        if (
            not isinstance(member_id, str)
            or not member_id.strip()
        ):

            raise CorroborationEvidenceError(
                "INVALID_MEMBERSHIP_CONTEXT"
            )

    if requester_member_id == expected_sender_member_id:

        raise CorroborationEvidenceError(
            "INVALID_MEMBERSHIP_CONTEXT"
        )

    # Ensure challenge belongs to the request.
    for field in (
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
    ):

        request_value = request.get(field)
        challenge_value = challenge.get(field)

        if (
            not isinstance(request_value, str)
            or not request_value.strip()
            or request_value != challenge_value
        ):

            raise CorroborationEvidenceError(
                "REQUEST_CHALLENGE_MISMATCH"
            )

    # Verify signed request identifiers.
    for field in (
        "requestId",
        "requesterId",
        "expectedSenderId",
    ):

        if payload[field] != request.get(field):

            raise CorroborationEvidenceError(
                "CORROBORATION_REQUEST_MISMATCH"
            )

    # Verify the immutable request hash.
    if not hmac.compare_digest(
        payload["requestHash"].encode("utf-8"),
        request["requestHash"].encode("utf-8"),
    ):

        raise CorroborationEvidenceError(
            "REQUEST_HASH_MISMATCH"
        )

    # Verify challenge identity.
    if payload["challengeId"] != challenge.get(
        "challengeId"
    ):

        raise CorroborationEvidenceError(
            "CORROBORATION_CHALLENGE_MISMATCH"
        )

    # Verify challenge commitment.
    stored_commitment = challenge.get(
        "challengeCommitment"
    )

    if (
        not isinstance(stored_commitment, str)
        or not stored_commitment
    ):

        raise CorroborationEvidenceError(
            "INVALID_CHALLENGE_COMMITMENT"
        )

    if not hmac.compare_digest(
        payload["challengeCommitment"].encode("utf-8"),
        stored_commitment.encode("utf-8"),
    ):

        raise CorroborationEvidenceError(
            "CHALLENGE_COMMITMENT_MISMATCH"
        )

    # Verify the original challenge expiry.
    if payload["expiresAt"] != challenge.get(
        "expiresAt"
    ):

        raise CorroborationEvidenceError(
            "CHALLENGE_EXPIRY_MISMATCH"
        )

    # Verify the immutable request policy version.
    policy_version = request.get("policyVersion")

    if (
        type(policy_version) is not int
        or not 1 <= policy_version <= 9007199254740991
        or payload["policyVersion"] != policy_version
    ):

        raise CorroborationEvidenceError(
            "POLICY_VERSION_MISMATCH"
        )

    # Requester cannot corroborate their own request.
    if payload["corroboratorId"] == requester_member_id:

        raise CorroborationEvidenceError(
            "IS_REQUESTER"
        )

    # Expected sender cannot act as a corroborator.
    if payload["corroboratorId"] == expected_sender_member_id:

        raise CorroborationEvidenceError(
            "IS_EXPECTED_SENDER"
        )

    return True