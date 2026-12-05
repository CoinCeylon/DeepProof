"""
DeepProof - Lowercase UUID Contract Regression Tests

Owner: Person 2
Reference: Integration Specification v5.4
Additional agreement: Lowercase prefixed UUID identifiers

Tests strict identifier validation across models,
signed evidence and authoritative compatibility services.

All test data is synthetic.
"""

from copy import deepcopy

import pytest
from pydantic import TypeAdapter, ValidationError

from request_management.app.models.request import (
    RequestId,
    CanonicalRequest,
)

from request_management.app.models.challenge import (
    ChallengeId,
)

from request_management.app.models.receipt_verification import (
    RequestId as ReceiptRequestId,
    ReceiptId,
    ReceiptEnvelope,
)

from request_management.app.services.receipt_consistency_service import (
    is_identifier,
    validate_signed_payload_contract,
)

from request_management.app.services.evidence_compatibility_service import (
    EvidenceCompatibilityError,
    convert_corroboration_record,
    convert_corroboration_records,
)

from request_management.app.services.finalisation_compatibility_service import (
    validate_finalisation_record,
    convert_direct_record,
)


# --------------------------------------------------
# 1. Shared constants
# --------------------------------------------------

UUID_VALUE = "550e8400-e29b-41d4-a716-446655440000"

REQUEST_ID = f"req_{UUID_VALUE}"
CHALLENGE_ID = f"ch_{UUID_VALUE}"
RECEIPT_ID = f"rcpt_{UUID_VALUE}"

IDENTIFIER_TYPES = [
    (RequestId, "req_"),
    (ChallengeId, "ch_"),
    (ReceiptRequestId, "req_"),
    (ReceiptId, "rcpt_"),
]

PREFIXES = [
    "req_",
    "ch_",
    "rcpt_",
]

INVALID_VARIANTS = [
    "uppercase_uuid",
    "mixed_case_uuid",
    "uppercase_prefix",
    "leading_space",
    "trailing_space",
    "trailing_newline",
    "missing_prefix",
    "incorrect_prefix",
    "invalid_hex",
    "missing_character",
    "extra_character",
]


# --------------------------------------------------
# 2. Identifier mutation helper
# --------------------------------------------------

def invalid_identifier(prefix, variant):

    valid = prefix + UUID_VALUE

    variants = {
        "uppercase_uuid":
            prefix + UUID_VALUE.upper(),

        "mixed_case_uuid":
            prefix + UUID_VALUE.replace("e", "E", 1),

        "uppercase_prefix":
            prefix.upper() + UUID_VALUE,

        "leading_space":
            " " + valid,

        "trailing_space":
            valid + " ",

        "trailing_newline":
            valid + "\n",

        "missing_prefix":
            UUID_VALUE,

        "incorrect_prefix":
            "invalid_" + UUID_VALUE,

        "invalid_hex":
            prefix + "z" + UUID_VALUE[1:],

        "missing_character":
            valid[:-1],

        "extra_character":
            valid + "0",
    }

    return variants[variant]


# --------------------------------------------------
# 3. Synthetic fixtures
# --------------------------------------------------

@pytest.fixture
def canonical_data():

    return {
        "schemaVersion": "1.1",
        "requestId": REQUEST_ID,
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": "Please confirm this request.",
        "policyVersion": 1,
        "createdAt": "2026-11-26T12:00:00Z",
    }


@pytest.fixture
def direct_record():

    return {
        "signedPayload": {
            "version": 1,
            "requestId": REQUEST_ID,
            "requestHash": "a" * 64,
            "requesterId": "alex",
            "expectedSenderId": "mum",
            "deviceId": "device_mum",
            "decision": "CONFIRMED",
            "challengeId": CHALLENGE_ID,
            "challengeCommitment": "b" * 64,
            "policyVersion": 1,
            "expiresAt": "2026-11-26T12:10:00Z",
            "signedAt": "2026-11-26T12:06:00Z",
        },
        "signature": "controlled-test-signature",
        "receivedAt": "2026-11-26T12:06:01Z",
        "acceptedAt": "2026-11-26T12:06:02Z",
        "policyDecisionId": "policy_direct",
    }


@pytest.fixture
def corroboration_record(direct_record):

    record = deepcopy(direct_record)

    record["signedPayload"].update({
        "decision": "CORROBORATED",
        "corroboratorId": "member_dilini",
        "response": "SUPPORTS_REQUEST",
        "deviceId": "device_dilini",
    })

    record.update({
        "verified": True,
        "eligible": True,
        "policyDecisionId": "policy_corroborator",
    })

    return record


@pytest.fixture
def finalisation_record():

    return {
        "requestId": REQUEST_ID,
        "requestHash": "a" * 64,
        "outcome": "UNVERIFIED",
        "reasonCode": "NO_CORROBORATION",
        "policyVersion": 1,
        "isFinal": True,
        "finalisedAt": "2026-11-26T12:10:00Z",
    }


@pytest.fixture
def receipt_data(direct_record):

    return {
        "receipt": {
            "version": 1,
            "receiptId": RECEIPT_ID,
            "requestId": REQUEST_ID,
            "requestHash": "a" * 64,
            "outcome": "DIRECTLY_AUTHORISED",
            "reasonCode": "SENDER_CONFIRMED",
            "policyVersion": 1,
            "createdAt": "2026-11-26T12:06:02Z",
            "evidence": [deepcopy(direct_record)],
        },
        "salt": "c" * 64,
        "cardano": {
            "network": "preprod",
            "metadataLabel": 2026,
            "commitment": None,
            "txHash": None,
            "status": "PENDING",
        },
    }


# --------------------------------------------------
# 4. Shared Pydantic identifier types
# --------------------------------------------------

@pytest.mark.parametrize(
    "identifier_type,prefix",
    IDENTIFIER_TYPES,
)
def test_canonical_identifier_type(
    identifier_type,
    prefix,
):

    value = prefix + UUID_VALUE

    result = TypeAdapter(
        identifier_type
    ).validate_python(value)

    assert result == value


@pytest.mark.parametrize(
    "identifier_type,prefix",
    IDENTIFIER_TYPES,
)
@pytest.mark.parametrize(
    "variant",
    INVALID_VARIANTS,
)
def test_noncanonical_identifier_type(
    identifier_type,
    prefix,
    variant,
):

    value = invalid_identifier(prefix, variant)

    with pytest.raises(ValidationError):

        TypeAdapter(
            identifier_type
        ).validate_python(value)


# --------------------------------------------------
# 5. Shared identifier helper
# --------------------------------------------------

@pytest.mark.parametrize("prefix", PREFIXES)
def test_valid_identifier_helper(prefix):

    assert is_identifier(
        prefix + UUID_VALUE,
        prefix,
    ) is True


@pytest.mark.parametrize("prefix", PREFIXES)
@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_invalid_identifier_helper(prefix, variant):

    assert is_identifier(
        invalid_identifier(prefix, variant),
        prefix,
    ) is False


@pytest.mark.parametrize("prefix", PREFIXES)
@pytest.mark.parametrize(
    "value",
    [None, True, 123, [], {}],
)
def test_identifier_helper_rejects_non_string(
    prefix,
    value,
):

    assert is_identifier(value, prefix) is False


# --------------------------------------------------
# 6. Canonical request model
# --------------------------------------------------

def test_canonical_request_preserves_identifier(
    canonical_data,
):

    result = CanonicalRequest.model_validate(
        canonical_data
    )

    assert result.requestId == REQUEST_ID


@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_canonical_request_rejects_noncanonical_id(
    canonical_data,
    variant,
):

    canonical_data["requestId"] = invalid_identifier(
        "req_",
        variant,
    )

    with pytest.raises(ValidationError) as exc_info:

        CanonicalRequest.model_validate(
            canonical_data
        )

    assert any(
        error["loc"] == ("requestId",)
        for error in exc_info.value.errors()
    )


# --------------------------------------------------
# 7. Receipt envelope identifiers
# --------------------------------------------------

def test_receipt_preserves_canonical_identifiers(
    receipt_data,
):

    result = ReceiptEnvelope.model_validate(
        receipt_data
    )

    assert result.receipt.requestId == REQUEST_ID
    assert result.receipt.receiptId == RECEIPT_ID


@pytest.mark.parametrize(
    "field,prefix",
    [
        ("requestId", "req_"),
        ("receiptId", "rcpt_"),
    ],
)
@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_receipt_rejects_noncanonical_identifier(
    receipt_data,
    field,
    prefix,
    variant,
):

    receipt_data["receipt"][field] = (
        invalid_identifier(prefix, variant)
    )

    with pytest.raises(ValidationError) as exc_info:

        ReceiptEnvelope.model_validate(
            receipt_data
        )

    assert any(
        error["loc"] == ("receipt", field)
        for error in exc_info.value.errors()
    )


# --------------------------------------------------
# 8. Signed payload contract
# --------------------------------------------------

@pytest.mark.parametrize(
    "evidence_type",
    ["direct", "corroboration"],
)
def test_valid_signed_payload_identifiers(
    receipt_data,
    corroboration_record,
    evidence_type,
):

    if evidence_type == "corroboration":

        receipt_data["receipt"]["evidence"] = [{
            key: value
            for key, value in
            corroboration_record.items()
            if key not in ("verified", "eligible")
        }]

    envelope = ReceiptEnvelope.model_validate(
        receipt_data
    )

    assert validate_signed_payload_contract(
        envelope.receipt.evidence[0]
    ) is True


@pytest.mark.parametrize(
    "evidence_type",
    ["direct", "corroboration"],
)
@pytest.mark.parametrize(
    "field,prefix",
    [
        ("requestId", "req_"),
        ("challengeId", "ch_"),
    ],
)
@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_signed_payload_rejects_noncanonical_identifier(
    receipt_data,
    corroboration_record,
    evidence_type,
    field,
    prefix,
    variant,
):

    if evidence_type == "corroboration":

        receipt_data["receipt"]["evidence"] = [{
            key: value
            for key, value in
            corroboration_record.items()
            if key not in ("verified", "eligible")
        }]

    invalid_value = invalid_identifier(
        prefix,
        variant,
    )

    payload = receipt_data["receipt"]["evidence"][0][
        "signedPayload"
    ]

    payload[field] = invalid_value

    original = deepcopy(payload)

    envelope = ReceiptEnvelope.model_validate(
        receipt_data
    )

    evidence = envelope.receipt.evidence[0]

    assert validate_signed_payload_contract(
        evidence
    ) is False

    # Rejection must not rewrite signed evidence.
    assert evidence.signedPayload == original
    assert evidence.signedPayload[field] == invalid_value
    assert payload == original


# --------------------------------------------------
# 9. Corroboration compatibility
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,prefix",
    [
        ("requestId", "req_"),
        ("challengeId", "ch_"),
    ],
)
@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_corroboration_conversion_rejects_noncanonical_id(
    corroboration_record,
    field,
    prefix,
    variant,
):

    corroboration_record["signedPayload"][field] = (
        invalid_identifier(prefix, variant)
    )

    original = deepcopy(corroboration_record)

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            corroboration_record,
            request_id=REQUEST_ID,
        )

    assert corroboration_record == original


@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_corroboration_rejects_invalid_lookup_identifier(
    corroboration_record,
    variant,
):

    request_id = invalid_identifier(
        "req_",
        variant,
    )

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            corroboration_record,
            request_id=request_id,
        )


@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_empty_corroboration_rejects_invalid_identifier(
    variant,
):

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_records(
            [],
            request_id=invalid_identifier(
                "req_",
                variant,
            ),
        )


# --------------------------------------------------
# 10. Direct evidence compatibility
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,prefix",
    [
        ("requestId", "req_"),
        ("challengeId", "ch_"),
    ],
)
@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_direct_conversion_rejects_noncanonical_id(
    direct_record,
    field,
    prefix,
    variant,
):

    direct_record["signedPayload"][field] = (
        invalid_identifier(prefix, variant)
    )

    original = deepcopy(direct_record)

    with pytest.raises(EvidenceCompatibilityError):

        convert_direct_record(
            direct_record,
            request_id=REQUEST_ID,
        )

    assert direct_record == original


@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_direct_conversion_rejects_invalid_lookup_id(
    direct_record,
    variant,
):

    with pytest.raises(EvidenceCompatibilityError):

        convert_direct_record(
            direct_record,
            request_id=invalid_identifier(
                "req_",
                variant,
            ),
        )


# --------------------------------------------------
# 11. Finalisation compatibility
# --------------------------------------------------

@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_finalisation_rejects_noncanonical_record_id(
    finalisation_record,
    variant,
):

    finalisation_record["requestId"] = (
        invalid_identifier("req_", variant)
    )

    original = deepcopy(finalisation_record)

    with pytest.raises(EvidenceCompatibilityError):

        validate_finalisation_record(
            finalisation_record,
            request_id=REQUEST_ID,
        )

    assert finalisation_record == original


@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_finalisation_rejects_noncanonical_lookup_id(
    finalisation_record,
    variant,
):

    with pytest.raises(EvidenceCompatibilityError):

        validate_finalisation_record(
            finalisation_record,
            request_id=invalid_identifier(
                "req_",
                variant,
            ),
        )


# --------------------------------------------------
# 12. Matching noncanonical identifiers
# --------------------------------------------------

@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_matching_invalid_finalisation_ids_rejected(
    finalisation_record,
    variant,
):

    invalid_id = invalid_identifier("req_", variant)

    finalisation_record["requestId"] = invalid_id

    with pytest.raises(EvidenceCompatibilityError):

        validate_finalisation_record(
            finalisation_record,
            request_id=invalid_id,
        )


@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_matching_invalid_direct_ids_rejected(
    direct_record,
    variant,
):

    invalid_id = invalid_identifier("req_", variant)

    direct_record["signedPayload"]["requestId"] = (
        invalid_id
    )

    with pytest.raises(EvidenceCompatibilityError):

        convert_direct_record(
            direct_record,
            request_id=invalid_id,
        )


@pytest.mark.parametrize("variant", INVALID_VARIANTS)
def test_matching_invalid_corroboration_ids_rejected(
    corroboration_record,
    variant,
):

    invalid_id = invalid_identifier("req_", variant)

    corroboration_record["signedPayload"]["requestId"] = (
        invalid_id
    )

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            corroboration_record,
            request_id=invalid_id,
        )