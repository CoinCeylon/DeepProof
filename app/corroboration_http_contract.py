"""Strict HTTP acceptance result validation.

This module validates response structure and binding.
It does not replace cryptographic or eligibility verification.
"""

import base64
import binascii
import re

from datetime import datetime, timezone


RESULT_FIELDS = frozenset({
    "success",
    "submissionId",
    "requestId",
    "decision",
    "response",
    "evidence",
})

EVIDENCE_FIELDS = frozenset({
    "signedPayload",
    "signature",
    "verified",
    "eligible",
    "receivedAt",
    "acceptedAt",
    "policyDecisionId",
})

PAYLOAD_FIELDS = frozenset({
    "version",
    "requestId",
    "requestHash",
    "requesterId",
    "expectedSenderId",
    "corroboratorId",
    "deviceId",
    "decision",
    "response",
    "challengeId",
    "challengeCommitment",
    "policyVersion",
    "signedAt",
    "expiresAt",
})


def _timestamp(value):
    if type(value) is not str:
        raise ValueError("Invalid timestamp type")

    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T"
        r"[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
        value,
    ):
        raise ValueError("Invalid UTC timestamp")

    return datetime.strptime(
        value,
        "%Y-%m-%dT%H:%M:%SZ",
    ).replace(tzinfo=timezone.utc)


def _nonempty(value):
    return (
        type(value) is str
        and bool(value)
        and value == value.strip()
    )


def validate_acceptance_result(
    result,
    *,
    submission_id,
    received_at,
    authenticated_device_id,
    request_id,
    response,
    proof,
    authenticated_member_id=None,
    authenticated_user_id=None,
):
    """Return True only for a complete bound acceptance result."""

    try:
        if type(result) is not dict:
            return False

        if set(result) != RESULT_FIELDS:
            return False

        if response not in {
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        }:
            return False

        if (
            result["success"] is not True
            or result["submissionId"] != submission_id
            or result["requestId"] != request_id
            or result["decision"] != "CORROBORATED"
            or result["response"] != response
        ):
            return False

        evidence = result["evidence"]

        if type(evidence) is not dict:
            return False

        if set(evidence) != EVIDENCE_FIELDS:
            return False

        if (
            evidence["verified"] is not True
            or evidence["eligible"] is not True
            or not _nonempty(evidence["policyDecisionId"])
        ):
            return False

        payload = evidence["signedPayload"]

        if type(payload) is not dict:
            return False

        if set(payload) != PAYLOAD_FIELDS:
            return False

        if (
            type(payload["version"]) is not int
            or payload["version"] != 1
            or type(payload["policyVersion"]) is not int
            or payload["policyVersion"] <= 0
        ):
            return False

        if not all(
            _nonempty(payload[key])
            for key in PAYLOAD_FIELDS
            if key not in {"version", "policyVersion"}
        ):
            return False

        expected = {
            "requestId": request_id,
            "requestHash": proof.request_hash,
            "deviceId": authenticated_device_id,
            "decision": "CORROBORATED",
            "response": response,
            "challengeId": proof.challenge_id,
            "challengeCommitment": proof.challenge_commitment,
            "policyVersion": proof.policy_version,
        }

        if any(
            payload[key] != value
            for key, value in expected.items()
        ):
            return False

        if (
            proof.request_id != request_id
            or proof.response != response
            or proof.action != "CORROBORATE"
        ):
            return False

        if authenticated_member_id is not None:
            if (
                not _nonempty(authenticated_member_id)
                or payload["corroboratorId"]
                    != authenticated_member_id
            ):
                return False

        if authenticated_user_id is not None:
            if (
                not _nonempty(authenticated_user_id)
                or authenticated_user_id in {
                    payload["requesterId"],
                    payload["expectedSenderId"],
                }
            ):
                return False

        signature = evidence["signature"]

        if type(signature) is not str:
            return False

        decoded = base64.b64decode(
            signature,
            validate=True,
        )

        if len(decoded) != 64:
            return False

        if base64.b64encode(decoded).decode("ascii") != signature:
            return False

        signed = _timestamp(payload["signedAt"])
        evidence_received = _timestamp(evidence["receivedAt"])
        accepted = _timestamp(evidence["acceptedAt"])
        expires = _timestamp(payload["expiresAt"])

        if (
            not isinstance(received_at, datetime)
            or received_at.tzinfo is None
            or received_at.utcoffset() != timezone.utc.utcoffset(None)
            or received_at.microsecond != 0
        ):
            return False

        return (
            received_at
            <= signed
            <= evidence_received
            <= accepted
            < expires
        )

    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
        binascii.Error,
    ):
        return False