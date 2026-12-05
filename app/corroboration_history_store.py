
"""Validated historical references for accepted corroboration evidence."""

import json

from app import clock
from app.corroboration_historical_credential import (
    require_historical_credential,
)
from app.corroboration_historical_timestamps import (
    validate_historical_timestamp_order,
)
from app.corroboration_store import (
    get_corroboration_by_policy_decision_id,
)
from app.historical_trust_service import (
    validate_historical_trust_reference,
)
from app.historical_credential_service import (
    validate_historical_credential_reference,
)
from app.membership_service import get_member_by_id
from request_management.app.repositories.request_repository import get_request
from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)
from policy.services.eligibility_service import get_policy_decision
from policy.repositories.policy_repository import get_proof_by_ref


def _require_transaction(connection):
    if not connection.in_transaction:
        raise RuntimeError("An active caller-owned transaction is required")


def _canonical_json(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def validate_corroboration_history(
    *,
    policy_decision_id,
    signing_reference,
    acceptance_reference,
    credential_reference,
    connection,
):
    """Validate historical references against authoritative stored records."""

    _require_transaction(connection)

    if not isinstance(policy_decision_id, str) or not policy_decision_id.strip():
        raise ValueError("Invalid policy decision identifier")

    for reference in (
        signing_reference,
        acceptance_reference,
        credential_reference,
    ):
        if not isinstance(reference, dict):
            raise ValueError("Invalid historical reference")

    evidence = get_corroboration_by_policy_decision_id(
        policy_decision_id,
        connection=connection,
    )

    if evidence is None:
        raise ValueError("Accepted corroboration evidence unavailable")

    payload = evidence["signedPayload"]

    if (
        evidence["policyDecisionId"] != policy_decision_id
        or evidence["verified"] is not True
        or evidence["eligible"] is not True
        or payload["decision"] != "CORROBORATED"
        or payload["response"] not in {
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        }
    ):
        raise ValueError("Invalid accepted corroboration evidence")

    request = get_request(
        payload["requestId"],
        connection=connection,
    )

    challenge = get_challenge_for_request(
        payload["requestId"],
        connection=connection,
    )

    if request is None or challenge is None:
        raise ValueError("Authoritative request context unavailable")

    for field in (
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "policyVersion",
    ):
        if payload[field] != request[field]:
            raise ValueError("Request binding mismatch: " + field)

    for field in (
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "challengeId",
        "challengeCommitment",
        "expiresAt",
    ):
        if payload[field] != challenge[field]:
            raise ValueError("Challenge binding mismatch: " + field)

    member_id = payload["corroboratorId"]
    device_id = payload["deviceId"]
    circle_id = request["circleId"]

    member = get_member_by_id(
        member_id,
        connection=connection,
    )

    if (
        member is None
        or member["memberId"] != member_id
        or member["circleId"] != circle_id
        or member["userId"] in {
            request["requesterId"],
            request["expectedSenderId"],
        }
    ):
        raise ValueError("Corroborator identity mismatch")

    user_id = member["userId"]

    record = get_policy_decision(
        policy_decision_id,
        connection=connection,
    )

    if record is None:
        raise ValueError("Accepted policy decision unavailable")

    expected_policy = {
        "policy_decision_id": policy_decision_id,
        "request_id": request["requestId"],
        "request_hash": request["requestHash"],
        "circle_id": circle_id,
        "member_id": member_id,
        "device_id": device_id,
        "action": "CORROBORATE",
        "eligible": True,
        "reason_code": "ELIGIBLE_CORROBORATOR",
        "policy_version": request["policyVersion"],
        "response": payload["response"],
        "decision": None,
        "proof_status": "VERIFIED",
        "verification_mode": "REAL_MIDNIGHT",
    }

    for field, expected in expected_policy.items():
        actual = getattr(record, field)

        if type(actual) is not type(expected) or actual != expected:
            raise ValueError("Policy binding mismatch: " + field)

    if not record.proof_ref or not record.submission_id:
        raise ValueError("Original proof identity unavailable")

    proof = get_proof_by_ref(
        record.proof_ref,
        connection=connection,
    )

    if proof is None:
        raise ValueError("Original stored proof unavailable")

    if (
        proof.proof_ref != record.proof_ref
        or proof.submission_id != record.submission_id
        or proof.proof_digest != record.proof_digest
        or proof.received_at != record.received_at
        or proof.verification_status != "VERIFIED"
        or proof.verification_mode != "REAL_MIDNIGHT"
    ):
        raise ValueError("Stored proof binding mismatch")

    binding = proof.context_binding

    expected_binding = {
        "context_version": 1,
        "circle_id": circle_id,
        "action": "CORROBORATE",
        "request_id": request["requestId"],
        "request_hash": request["requestHash"],
        "requester_id": request["requesterId"],
        "expected_sender_id": request["expectedSenderId"],
        "member_id": member_id,
        "device_id": device_id,
        "challenge_id": challenge["challengeId"],
        "challenge_commitment": challenge["challengeCommitment"],
        "policy_version": request["policyVersion"],
        "response": payload["response"],
        "expires_at": challenge["expiresAt"],
    }

    for field, expected in expected_binding.items():
        actual = getattr(binding, field)

        if type(actual) is not type(expected) or actual != expected:
            raise ValueError("Proof context mismatch: " + field)

    expected_credential = {
        "memberId": member_id,
        "credentialId": binding.credential_id,
        "credentialCommitment": binding.credential_commitment,
        "commitmentVersion": binding.commitment_version,
        "credentialVersion": binding.credential_version,
    }

    for field, expected in expected_credential.items():
        actual = credential_reference.get(field)

        if expected is None:
            raise ValueError("Missing proof credential field: " + field)

        if type(actual) is not type(expected) or actual != expected:
            raise ValueError("Credential binding mismatch: " + field)

    observations = validate_historical_timestamp_order(
        http_received_at=record.received_at,
        proof_verified_at=proof.verified_at,
        policy_evaluated_at=record.evaluated_at,
        signed_at=payload["signedAt"],
        evidence_received_at=evidence["receivedAt"],
        accepted_at=evidence["acceptedAt"],
        expires_at=payload["expiresAt"],
        signing_reference=signing_reference,
        credential_reference=credential_reference,
        acceptance_reference=acceptance_reference,
    )

    issued_at = clock.parse_internal_timestamp(
        challenge["issuedAt"]
    )

    if issued_at > record.received_at:
        raise ValueError(
            "Submission precedes challenge issuance"
        )

    precise_acceptance = observations["acceptanceObservedAt"]

    if (
        clock.format_timestamp(record.accepted_at)
        != evidence["acceptedAt"]
        or clock.format_timestamp(precise_acceptance)
        != evidence["acceptedAt"]
        or record.accepted_at not in (
            precise_acceptance,
            precise_acceptance.replace(microsecond=0),
        )
    ):
        raise ValueError(
            "Policy acceptance timestamp mismatch"
        )

    original_credential = require_historical_credential(
        binding=binding,
        verified_at=proof.verified_at,
        accepted_at=precise_acceptance,
        connection=connection,
    )

    if original_credential is None:
        raise ValueError(
            "Original native credential unavailable"
        )

    for reference in (signing_reference, acceptance_reference):

        if validate_historical_trust_reference(
            reference=reference,
            user_id=user_id,
            member_id=member_id,
            circle_id=circle_id,
            device_id=device_id,
            connection=connection,
        ) is not True:
            raise ValueError("Historical device trust validation failed")

    if validate_historical_credential_reference(
        reference=credential_reference,
        member_id=member_id,
        credential_id=binding.credential_id,
        connection=connection,
    ) is not True:
        raise ValueError("Historical credential validation failed")

    return True


def save_corroboration_history(
    *,
    policy_decision_id,
    signing_reference,
    acceptance_reference,
    credential_reference,
    connection,
):
    """Persist validated references without owning the transaction."""

    _require_transaction(connection)

    if connection.execute("PRAGMA query_only").fetchone()[0]:
        raise RuntimeError("A writable transaction is required")

    if validate_corroboration_history(
        policy_decision_id=policy_decision_id,
        signing_reference=signing_reference,
        acceptance_reference=acceptance_reference,
        credential_reference=credential_reference,
        connection=connection,
    ) is not True:
        raise ValueError("Historical corroboration validation failed")

    connection.execute("""
        INSERT INTO corroboration_historical_references (
            policy_decision_id,
            signing_reference,
            acceptance_reference,
            credential_reference
        )
        VALUES (?, ?, ?, ?)
    """, (
        policy_decision_id,
        _canonical_json(signing_reference),
        _canonical_json(acceptance_reference),
        _canonical_json(credential_reference),
    ))


def get_corroboration_history(
    *,
    policy_decision_id,
    connection,
):
    """Retrieve original historical references without modifying storage."""

    _require_transaction(connection)

    if not isinstance(policy_decision_id, str) or not policy_decision_id.strip():
        raise ValueError("Invalid policy decision identifier")

    row = connection.execute("""
        SELECT
            signing_reference,
            acceptance_reference,
            credential_reference
        FROM corroboration_historical_references
        WHERE policy_decision_id = ?
    """, (policy_decision_id,)).fetchone()

    if row is None:
        return None

    result = {
        "signingReference": json.loads(row[0]),
        "acceptanceReference": json.loads(row[1]),
        "credentialReference": json.loads(row[2]),
    }

    if not all(isinstance(value, dict) for value in result.values()):
        raise ValueError("Malformed stored historical references")

    return result
