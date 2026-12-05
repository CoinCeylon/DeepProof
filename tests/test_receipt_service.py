
import base64

from copy import deepcopy

import pytest

from app.receipt_service import (
    ReceiptConstructionError,
    build_receipt,
    generate_receipt_id,
    to_portable_evidence,
)

from shared.receipt_commitment import (
    compute_receipt_commitment,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

RECEIPT_ID = (
    "rcpt_550e8400-e29b-41d4-a716-446655440001"
)

CHALLENGE_ID = (
    "ch_550e8400-e29b-41d4-a716-446655440002"
)

REQUEST_HASH = "a" * 64
CHALLENGE_COMMITMENT = "b" * 64

SIGNED_AT = "2026-11-26T12:05:00Z"
RECEIVED_AT = "2026-11-26T12:05:01Z"
ACCEPTED_AT = "2026-11-26T12:05:02Z"
EXPIRES_AT = "2026-11-26T12:10:00Z"

# Structural test fixture only.
# This is not a cryptographically valid signature.
SIGNATURE = base64.b64encode(
    bytes(64)
).decode("ascii")

SALT = bytes(range(32)).hex()


def make_corroboration(
    member_id="member_perera_dilini",
    response="SUPPORTS_REQUEST",
):
    return {
        "signedPayload": {
            "version": 1,
            "requestId": REQUEST_ID,
            "requestHash": REQUEST_HASH,
            "requesterId": "alex",
            "expectedSenderId": "mum",
            "corroboratorId": member_id,
            "deviceId": "device_dilini_01",
            "decision": "CORROBORATED",
            "response": response,
            "challengeId": CHALLENGE_ID,
            "challengeCommitment": CHALLENGE_COMMITMENT,
            "policyVersion": 1,
            "expiresAt": EXPIRES_AT,
            "signedAt": SIGNED_AT,
        },
        "signature": SIGNATURE,
        "verified": True,
        "eligible": True,
        "receivedAt": RECEIVED_AT,
        "acceptedAt": ACCEPTED_AT,
        "policyDecisionId": f"policy_{member_id}",
    }


def make_direct_decision(decision="CONFIRMED"):
    record = make_corroboration()

    payload = record["signedPayload"]

    del payload["corroboratorId"]
    del payload["response"]

    payload["decision"] = decision
    payload["deviceId"] = "device_mum_01"

    record["policyDecisionId"] = "policy_direct"

    return record


def make_receipt(**overrides):
    arguments = {
        "receipt_id": RECEIPT_ID,
        "request_id": REQUEST_ID,
        "request_hash": REQUEST_HASH,
        "outcome": "UNVERIFIED",
        "policy_version": 1,
        "reason_code": "NO_CORROBORATION",
        "finalised_at": EXPIRES_AT,
        "accepted_evidence": [],
    }

    arguments.update(overrides)

    return build_receipt(**arguments)


def test_generate_receipt_id():
    first = generate_receipt_id()
    second = generate_receipt_id()

    assert first.startswith("rcpt_")
    assert len(first) == 41
    assert first != second


def test_empty_unverified_receipt():
    receipt = make_receipt()

    assert receipt == {
        "version": 1,
        "receiptId": RECEIPT_ID,
        "requestId": REQUEST_ID,
        "requestHash": REQUEST_HASH,
        "outcome": "UNVERIFIED",
        "policyVersion": 1,
        "reasonCode": "NO_CORROBORATION",
        "evidence": [],
        "createdAt": EXPIRES_AT,
    }


def test_portable_evidence_exact_fields():
    evidence = to_portable_evidence(
        make_corroboration()
    )

    assert set(evidence) == {
        "signedPayload",
        "signature",
        "receivedAt",
        "acceptedAt",
        "policyDecisionId",
    }


def test_preserves_original_signed_evidence():
    original = make_corroboration()

    evidence = to_portable_evidence(original)

    assert (
        evidence["signedPayload"]
        == original["signedPayload"]
    )

    assert (
        evidence["signature"]
        == original["signature"]
    )


def test_portable_evidence_is_independent_copy():
    original = make_corroboration()

    evidence = to_portable_evidence(original)

    evidence["signedPayload"]["deviceId"] = "modified"

    assert (
        original["signedPayload"]["deviceId"]
        == "device_dilini_01"
    )


@pytest.mark.parametrize(
    "flag",
    ["verified", "eligible"],
)
def test_reject_negative_acceptance_flags(flag):
    record = make_corroboration()

    record[flag] = False

    with pytest.raises(ReceiptConstructionError):
        to_portable_evidence(record)


def test_reject_missing_evidence_field():
    record = make_corroboration()

    del record["policyDecisionId"]

    with pytest.raises(ReceiptConstructionError):
        to_portable_evidence(record)


@pytest.mark.parametrize(
    "decision, outcome, reason",
    [
        (
            "CONFIRMED",
            "DIRECTLY_AUTHORISED",
            "SENDER_CONFIRMED",
        ),
        (
            "REJECTED",
            "REJECTED",
            "SENDER_REJECTED",
        ),
    ],
)
def test_direct_decision_receipts(
    decision,
    outcome,
    reason,
):
    receipt = make_receipt(
        outcome=outcome,
        reason_code=reason,
        finalised_at=ACCEPTED_AT,
        accepted_evidence=[
            make_direct_decision(decision)
        ],
    )

    assert receipt["outcome"] == outcome
    assert receipt["createdAt"] == ACCEPTED_AT
    assert len(receipt["evidence"]) == 1


@pytest.mark.parametrize(
    "outcome, reason",
    [
        (
            "CORROBORATED_NOT_AUTHORISED",
            "THRESHOLD_MET",
        ),
        (
            "UNVERIFIED",
            "THRESHOLD_NOT_MET",
        ),
    ],
)
def test_supporting_evidence_receipts(
    outcome,
    reason,
):
    receipt = make_receipt(
        outcome=outcome,
        reason_code=reason,
        accepted_evidence=[
            make_corroboration()
        ],
    )

    assert receipt["outcome"] == outcome
    assert len(receipt["evidence"]) == 1


def test_concern_receipt():
    receipt = make_receipt(
        reason_code="CORROBORATION_CONCERN",
        accepted_evidence=[
            make_corroboration(
                response="RAISES_CONCERN"
            )
        ],
    )

    assert receipt["reasonCode"] == (
        "CORROBORATION_CONCERN"
    )


def test_conflict_preserves_all_evidence():
    receipt = make_receipt(
        reason_code="CORROBORATION_CONFLICT",
        accepted_evidence=[
            make_corroboration(),
            make_corroboration(
                member_id="member_perera_kamal",
                response="RAISES_CONCERN",
            ),
        ],
    )

    assert len(receipt["evidence"]) == 2


def test_direct_evidence_precedes_corroborations():
    receipt = make_receipt(
        outcome="DIRECTLY_AUTHORISED",
        reason_code="SENDER_CONFIRMED",
        finalised_at=ACCEPTED_AT,
        accepted_evidence=[
            make_corroboration(),
            make_direct_decision(),
        ],
    )

    assert (
        receipt["evidence"][0]["signedPayload"]["decision"]
        == "CONFIRMED"
    )

    assert (
        receipt["evidence"][1]["signedPayload"]["decision"]
        == "CORROBORATED"
    )


def test_deterministic_corroboration_order():
    receipt = make_receipt(
        reason_code="THRESHOLD_NOT_MET",
        accepted_evidence=[
            make_corroboration(
                member_id="member_perera_kamal"
            ),
            make_corroboration(
                member_id="member_perera_dilini"
            ),
        ],
    )

    ids = [
        record["signedPayload"]["corroboratorId"]
        for record in receipt["evidence"]
    ]

    assert ids == [
        "member_perera_dilini",
        "member_perera_kamal",
    ]


def test_stable_commitment_after_evidence_reordering():
    first = make_corroboration()

    second = make_corroboration(
        member_id="member_perera_kamal"
    )

    receipt_a = make_receipt(
        reason_code="THRESHOLD_NOT_MET",
        accepted_evidence=[first, second],
    )

    receipt_b = make_receipt(
        reason_code="THRESHOLD_NOT_MET",
        accepted_evidence=[second, first],
    )

    assert receipt_a == receipt_b

    assert compute_receipt_commitment(
        receipt_a,
        SALT,
    ) == compute_receipt_commitment(
        receipt_b,
        SALT,
    )


def test_receipt_construction_does_not_mutate_inputs():
    records = [make_corroboration()]
    original = deepcopy(records)

    make_receipt(
        reason_code="THRESHOLD_NOT_MET",
        accepted_evidence=records,
    )

    assert records == original


@pytest.mark.parametrize(
    "overrides",
    [
        {"receipt_id": "invalid"},
        {"request_id": "invalid"},
        {"request_hash": "invalid"},
        {"outcome": "PENDING"},
        {"policy_version": True},
        {"policy_version": 0},
        {"reason_code": "SENDER_CONFIRMED"},
        {"finalised_at": "invalid"},
        {"accepted_evidence": None},
    ],
)
def test_reject_invalid_receipt_inputs(overrides):
    with pytest.raises(ReceiptConstructionError):
        make_receipt(**overrides)


@pytest.mark.parametrize(
    "field, value",
    [
        (
            "requestId",
            "req_550e8400-e29b-41d4-a716-446655440099",
        ),
        ("requestHash", "c" * 64),
        ("policyVersion", 2),
    ],
)
def test_reject_evidence_binding_mismatch(
    field,
    value,
):
    record = make_corroboration()

    record["signedPayload"][field] = value

    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            reason_code="THRESHOLD_NOT_MET",
            accepted_evidence=[record],
        )


def test_reject_duplicate_corroborator():
    record = make_corroboration()

    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            reason_code="THRESHOLD_NOT_MET",
            accepted_evidence=[
                record,
                deepcopy(record),
            ],
        )


def test_reject_multiple_direct_decisions():
    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            outcome="DIRECTLY_AUTHORISED",
            reason_code="SENDER_CONFIRMED",
            accepted_evidence=[
                make_direct_decision(),
                make_direct_decision(),
            ],
        )


def test_reject_invalid_signature_format():
    record = make_corroboration()

    record["signature"] = "invalid"

    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            reason_code="THRESHOLD_NOT_MET",
            accepted_evidence=[record],
        )


def test_reject_evidence_accepted_after_finalisation():
    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            finalised_at=SIGNED_AT,
            reason_code="THRESHOLD_NOT_MET",
            accepted_evidence=[
                make_corroboration()
            ],
        )


def test_reject_corroboration_finalised_before_expiry():
    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            finalised_at=ACCEPTED_AT,
            reason_code="THRESHOLD_NOT_MET",
            accepted_evidence=[
                make_corroboration()
            ],
        )


def test_reject_outcome_contradicting_direct_decision():
    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            outcome="DIRECTLY_AUTHORISED",
            reason_code="SENDER_CONFIRMED",
            accepted_evidence=[
                make_direct_decision("REJECTED")
            ],
        )


def test_reject_outcome_without_required_evidence():
    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            outcome="DIRECTLY_AUTHORISED",
            reason_code="SENDER_CONFIRMED",
        )


def test_reject_inconsistent_challenge_context():
    first = make_corroboration()

    second = make_corroboration(
        member_id="member_perera_kamal"
    )

    second["signedPayload"]["challengeCommitment"] = (
        "c" * 64
    )

    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            reason_code="THRESHOLD_NOT_MET",
            accepted_evidence=[first, second],
        )


def test_reject_conflict_reported_as_threshold_met():
    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            outcome="CORROBORATED_NOT_AUTHORISED",
            reason_code="THRESHOLD_MET",
            accepted_evidence=[
                make_corroboration(),
                make_corroboration(
                    member_id="member_perera_kamal",
                    response="RAISES_CONCERN",
                ),
            ],
        )


# Step 73.7D - Strict portable receipt validation

from app.receipt_service import (
    validate_receipt_structure,
)


def test_validate_complete_portable_receipt():
    receipt = make_receipt()

    validate_receipt_structure(receipt)


def test_validate_receipt_does_not_mutate_input():
    receipt = make_receipt(
        reason_code="THRESHOLD_NOT_MET",
        accepted_evidence=[
            make_corroboration(),
        ],
    )

    original = deepcopy(receipt)

    validate_receipt_structure(receipt)

    assert receipt == original


def test_reject_same_requester_and_sender():
    record = make_corroboration()

    record["signedPayload"]["expectedSenderId"] = (
        record["signedPayload"]["requesterId"]
    )

    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            reason_code="THRESHOLD_NOT_MET",
            accepted_evidence=[record],
        )


def test_reject_duplicate_policy_decision_ids():
    first = make_corroboration()

    second = make_corroboration(
        member_id="member_perera_kamal",
    )

    second["policyDecisionId"] = (
        first["policyDecisionId"]
    )

    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            reason_code="THRESHOLD_NOT_MET",
            accepted_evidence=[first, second],
        )


def test_reject_policy_id_reused_across_decision_types():
    direct = make_direct_decision()
    corroboration = make_corroboration()

    corroboration["policyDecisionId"] = (
        direct["policyDecisionId"]
    )

    with pytest.raises(ReceiptConstructionError):
        make_receipt(
            outcome="DIRECTLY_AUTHORISED",
            reason_code="SENDER_CONFIRMED",
            accepted_evidence=[
                direct,
                corroboration,
            ],
        )


def test_reject_nonportable_evidence_field():
    receipt = make_receipt(
        reason_code="THRESHOLD_NOT_MET",
        accepted_evidence=[
            make_corroboration(),
        ],
    )

    receipt["evidence"][0]["verified"] = True

    with pytest.raises(ReceiptConstructionError):
        validate_receipt_structure(receipt)


def test_reject_incorrect_portable_evidence_order():
    receipt = make_receipt(
        reason_code="THRESHOLD_NOT_MET",
        accepted_evidence=[
            make_corroboration(),
            make_corroboration(
                member_id="member_perera_kamal",
            ),
        ],
    )

    receipt["evidence"].reverse()

    with pytest.raises(ReceiptConstructionError):
        validate_receipt_structure(receipt)


def test_reject_direct_evidence_in_wrong_position():
    receipt = make_receipt(
        outcome="DIRECTLY_AUTHORISED",
        reason_code="SENDER_CONFIRMED",
        accepted_evidence=[
            make_direct_decision(),
            make_corroboration(),
        ],
    )

    receipt["evidence"].reverse()

    with pytest.raises(ReceiptConstructionError):
        validate_receipt_structure(receipt)


@pytest.mark.parametrize(
    "version",
    [True, 0, 2, "1", 1.0],
)
def test_reject_invalid_portable_receipt_version(version):
    receipt = make_receipt()

    receipt["version"] = version

    with pytest.raises(ReceiptConstructionError):
        validate_receipt_structure(receipt)


def test_reject_unexpected_receipt_field():
    receipt = make_receipt()

    receipt["internalStatus"] = "CONFIRMED"

    with pytest.raises(ReceiptConstructionError):
        validate_receipt_structure(receipt)


def test_reject_missing_portable_evidence_field():
    receipt = make_receipt(
        reason_code="THRESHOLD_NOT_MET",
        accepted_evidence=[
            make_corroboration(),
        ],
    )

    del receipt["evidence"][0]["policyDecisionId"]

    with pytest.raises(ReceiptConstructionError):
        validate_receipt_structure(receipt)
