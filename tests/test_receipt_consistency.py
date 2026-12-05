"""
DeepProof - Receipt Consistency Tests

Owner: Person 2
Reference: Integration Specification v5.4

Tests local receipt consistency, dependency failure
isolation and preservation of original receipt evidence.
"""

import asyncio

import pytest

from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
    CardanoVerificationResult,
)

from request_management.app.services.receipt_consistency_service import (
    validate_signed_payload_contract,
    validate_local_request_binding,
    validate_acceptance_timestamps,
    validate_evidence_ordering,
    validate_shared_evidence_context,
    validate_outcome_reason,
    validate_local_outcome_consistency,
)

from request_management.app.services.receipt_verification_service import (
    ReceiptVerificationService,
    UnavailableVerificationDependencies,
)


# --------------------------------------------------
# 1. Independent synthetic fixtures
# --------------------------------------------------

@pytest.fixture
def receipt_data():

    request_id = (
        "req_550e8400-e29b-41d4-a716-446655440000"
    )

    return {
        "receipt": {
            "version": 1,
            "receiptId": (
                "rcpt_550e8400-e29b-41d4-a716-446655440002"
            ),
            "requestId": request_id,
            "requestHash": "a" * 64,
            "outcome": "DIRECTLY_AUTHORISED",
            "policyVersion": 1,
            "reasonCode": "SENDER_CONFIRMED",
            "evidence": [{
                "signedPayload": {
                    "version": 1,
                    "requestId": request_id,
                    "requestHash": "a" * 64,
                    "requesterId": "alex",
                    "expectedSenderId": "mum",
                    "deviceId": "device_mum",
                    "decision": "CONFIRMED",
                    "challengeId": (
                        "ch_550e8400-e29b-41d4-a716-446655440001"
                    ),
                    "challengeCommitment": "b" * 64,
                    "policyVersion": 1,
                    "expiresAt": "2026-11-24T12:10:00Z",
                    "signedAt": "2026-11-24T12:03:00Z",
                },
                "signature": "dGVzdA==",
                "receivedAt": "2026-11-24T12:03:00Z",
                "acceptedAt": "2026-11-24T12:03:01Z",
                "policyDecisionId": "policy_test_001",
            }],
            "createdAt": "2026-11-24T12:03:01Z",
        },
        "salt": "c" * 64,
        "cardano": {
            "network": "preprod",
            "metadataLabel": 2026,
            "commitment": "d" * 64,
            "txHash": "e" * 64,
            "status": "CONFIRMED",
        },
    }


@pytest.fixture
def corroborated_data(receipt_data):

    from copy import deepcopy

    receipt = receipt_data["receipt"]

    original = receipt["evidence"][0]

    entries = []

    for index, member_id in enumerate(
        ["member_perera_dilini", "member_perera_kamal"],
        start=1,
    ):

        evidence = deepcopy(original)

        evidence["signedPayload"].update({
            "decision": "CORROBORATED",
            "corroboratorId": member_id,
            "response": "SUPPORTS_REQUEST",
            "deviceId": f"device_{index}",
            "signedAt": "2026-11-24T12:06:00Z",
        })

        evidence.update({
            "receivedAt": "2026-11-24T12:06:00Z",
            "acceptedAt": "2026-11-24T12:06:01Z",
            "policyDecisionId": f"policy_corroboration_{index}",
        })

        entries.append(evidence)

    receipt.update({
        "outcome": "CORROBORATED_NOT_AUTHORISED",
        "reasonCode": "THRESHOLD_MET",
        "createdAt": "2026-11-24T12:10:00Z",
        "evidence": entries,
    })

    return receipt_data


def make_envelope(data):

    return ReceiptEnvelope.model_validate(data)


# --------------------------------------------------
# 2. Signed payload contract
# --------------------------------------------------

def test_valid_direct_payload(receipt_data):

    envelope = make_envelope(receipt_data)

    assert validate_signed_payload_contract(
        envelope.receipt.evidence[0]
    ) is True


def test_valid_corroboration_payload(corroborated_data):

    envelope = make_envelope(corroborated_data)

    for evidence in envelope.receipt.evidence:

        assert validate_signed_payload_contract(
            evidence
        ) is True


@pytest.mark.parametrize("field", [
    "version",
    "requestId",
    "requestHash",
    "requesterId",
    "expectedSenderId",
    "deviceId",
    "decision",
    "challengeId",
    "challengeCommitment",
    "policyVersion",
    "expiresAt",
    "signedAt",
])
def test_missing_direct_payload_field(
    receipt_data,
    field,
):

    del receipt_data["receipt"]["evidence"][0][
        "signedPayload"
    ][field]

    envelope = make_envelope(receipt_data)

    assert validate_signed_payload_contract(
        envelope.receipt.evidence[0]
    ) is False


@pytest.mark.parametrize("field,value", [
    ("version", True),
    ("version", 1.0),
    ("version", 2),
    ("requestId", "invalid"),
    ("requestHash", "A" * 64),
    ("requestHash", "a" * 63),
    ("requesterId", ""),
    ("expectedSenderId", "alex"),
    ("deviceId", " "),
    ("decision", "APPROVED"),
    ("decision", []),
    ("challengeId", "invalid"),
    ("challengeCommitment", "invalid"),
    ("policyVersion", True),
    ("policyVersion", 0),
    ("policyVersion", -1),
    ("policyVersion", 9007199254740992),
    ("signedAt", "2026-02-30T12:00:00Z"),
    ("signedAt", "2026-11-24T12:03:00+00:00"),
    ("expiresAt", None),
])
def test_invalid_payload_field(
    receipt_data,
    field,
    value,
):

    receipt_data["receipt"]["evidence"][0][
        "signedPayload"
    ][field] = value

    envelope = make_envelope(receipt_data)

    assert validate_signed_payload_contract(
        envelope.receipt.evidence[0]
    ) is False


@pytest.mark.parametrize("field", [
    "submittedAt",
    "unexpectedField",
    "response",
    "corroboratorId",
])
def test_unexpected_direct_payload_field(
    receipt_data,
    field,
):

    receipt_data["receipt"]["evidence"][0][
        "signedPayload"
    ][field] = "unexpected"

    envelope = make_envelope(receipt_data)

    assert validate_signed_payload_contract(
        envelope.receipt.evidence[0]
    ) is False


@pytest.mark.parametrize("field", [
    "corroboratorId",
    "response",
])
def test_missing_corroboration_field(
    corroborated_data,
    field,
):

    del corroborated_data["receipt"]["evidence"][0][
        "signedPayload"
    ][field]

    envelope = make_envelope(corroborated_data)

    assert validate_signed_payload_contract(
        envelope.receipt.evidence[0]
    ) is False


# --------------------------------------------------
# 3. Local request binding
# --------------------------------------------------

def test_valid_request_binding(receipt_data):

    envelope = make_envelope(receipt_data)

    assert validate_local_request_binding(
        envelope,
        envelope.receipt.evidence[0],
    ) is True


@pytest.mark.parametrize("field,value", [
    (
        "requestId",
        "req_550e8400-e29b-41d4-a716-446655440099",
    ),
    ("requestHash", "f" * 64),
    ("policyVersion", 2),
])
def test_invalid_request_binding(
    receipt_data,
    field,
    value,
):

    receipt_data["receipt"]["evidence"][0][
        "signedPayload"
    ][field] = value

    envelope = make_envelope(receipt_data)

    assert validate_local_request_binding(
        envelope,
        envelope.receipt.evidence[0],
    ) is False


@pytest.mark.parametrize("field,value", [
    ("requesterId", "another_requester"),
    ("expectedSenderId", "another_sender"),
    (
        "challengeId",
        "ch_550e8400-e29b-41d4-a716-446655440099",
    ),
    ("challengeCommitment", "f" * 64),
    ("expiresAt", "2026-11-24T12:11:00Z"),
])
def test_inconsistent_shared_context(
    corroborated_data,
    field,
    value,
):

    corroborated_data["receipt"]["evidence"][1][
        "signedPayload"
    ][field] = value

    envelope = make_envelope(corroborated_data)

    assert validate_shared_evidence_context(
        envelope
    ) is False


# --------------------------------------------------
# 4. Historical acceptance timestamps
# --------------------------------------------------

def test_valid_acceptance_timestamps(receipt_data):

    envelope = make_envelope(receipt_data)

    assert validate_acceptance_timestamps(
        envelope,
        envelope.receipt.evidence[0],
    ) is True


def test_equal_second_precision_timestamps(receipt_data):

    evidence = receipt_data["receipt"]["evidence"][0]

    evidence["acceptedAt"] = evidence["receivedAt"]

    envelope = make_envelope(receipt_data)

    assert validate_acceptance_timestamps(
        envelope,
        envelope.receipt.evidence[0],
    ) is True


@pytest.mark.parametrize("field,value", [
    ("receivedAt", "2026-11-24T12:02:59Z"),
    ("receivedAt", "2026-11-24T12:10:00Z"),
    ("receivedAt", "2026-11-24T12:10:01Z"),
    ("acceptedAt", "2026-11-24T12:02:59Z"),
    ("acceptedAt", "2026-11-24T12:10:00Z"),
    ("acceptedAt", "2026-11-24T12:10:01Z"),
    ("acceptedAt", "2026-11-24T12:03:02Z"),
])
def test_invalid_acceptance_timestamps(
    receipt_data,
    field,
    value,
):

    receipt_data["receipt"]["evidence"][0][
        field
    ] = value

    envelope = make_envelope(receipt_data)

    assert validate_acceptance_timestamps(
        envelope,
        envelope.receipt.evidence[0],
    ) is False


def test_acceptance_at_expiry(receipt_data):

    receipt = receipt_data["receipt"]

    receipt["createdAt"] = "2026-11-24T12:10:00Z"

    receipt["evidence"][0]["acceptedAt"] = (
        "2026-11-24T12:10:00Z"
    )

    envelope = make_envelope(receipt_data)

    assert validate_acceptance_timestamps(
        envelope,
        envelope.receipt.evidence[0],
    ) is False


# --------------------------------------------------
# 5. Evidence ordering and duplicates
# --------------------------------------------------

def test_valid_corroboration_order(corroborated_data):

    assert validate_evidence_ordering(
        make_envelope(corroborated_data)
    ) is True


def test_reversed_corroboration_order(corroborated_data):

    corroborated_data["receipt"]["evidence"].reverse()

    assert validate_evidence_ordering(
        make_envelope(corroborated_data)
    ) is False


def test_duplicate_corroborator(corroborated_data):

    evidence = corroborated_data["receipt"]["evidence"]

    evidence[1]["signedPayload"]["corroboratorId"] = (
        evidence[0]["signedPayload"]["corroboratorId"]
    )

    assert validate_evidence_ordering(
        make_envelope(corroborated_data)
    ) is False


def test_duplicate_policy_decision(corroborated_data):

    evidence = corroborated_data["receipt"]["evidence"]

    evidence[1]["policyDecisionId"] = (
        evidence[0]["policyDecisionId"]
    )

    assert validate_evidence_ordering(
        make_envelope(corroborated_data)
    ) is False


def test_duplicate_direct_decision(receipt_data):

    from copy import deepcopy

    evidence = receipt_data["receipt"]["evidence"]

    duplicate = deepcopy(evidence[0])

    duplicate["policyDecisionId"] = "policy_test_002"

    evidence.append(duplicate)

    assert validate_evidence_ordering(
        make_envelope(receipt_data)
    ) is False


# --------------------------------------------------
# 6. Outcome consistency
# --------------------------------------------------

def test_valid_direct_outcome(receipt_data):

    assert validate_local_outcome_consistency(
        make_envelope(receipt_data)
    ) is True


def test_valid_corroborated_outcome(corroborated_data):

    assert validate_local_outcome_consistency(
        make_envelope(corroborated_data)
    ) is True


def test_valid_rejected_outcome(receipt_data):

    receipt = receipt_data["receipt"]

    receipt["outcome"] = "REJECTED"

    receipt["reasonCode"] = "SENDER_REJECTED"

    receipt["evidence"][0]["signedPayload"][
        "decision"
    ] = "REJECTED"

    assert validate_local_outcome_consistency(
        make_envelope(receipt_data)
    ) is True


@pytest.mark.parametrize("reason", [
    "AWAITING_RESPONSES",
    "SENDER_REJECTED",
    "THRESHOLD_MET",
    "NO_CORROBORATION",
    "UNKNOWN_REASON",
])
def test_invalid_direct_reason(receipt_data, reason):

    receipt_data["receipt"]["reasonCode"] = reason

    assert validate_outcome_reason(
        make_envelope(receipt_data)
    ) is False


def test_rejected_outcome_with_confirmed_evidence(
    receipt_data,
):

    receipt_data["receipt"].update({
        "outcome": "REJECTED",
        "reasonCode": "SENDER_REJECTED",
    })

    assert validate_outcome_reason(
        make_envelope(receipt_data)
    ) is False


def test_valid_empty_evidence(receipt_data):

    receipt_data["receipt"].update({
        "outcome": "UNVERIFIED",
        "reasonCode": "NO_CORROBORATION",
        "evidence": [],
    })

    assert validate_local_outcome_consistency(
        make_envelope(receipt_data)
    ) is True


def test_invalid_empty_evidence_reason(receipt_data):

    receipt_data["receipt"].update({
        "outcome": "UNVERIFIED",
        "reasonCode": "THRESHOLD_NOT_MET",
        "evidence": [],
    })

    assert validate_local_outcome_consistency(
        make_envelope(receipt_data)
    ) is False


# --------------------------------------------------
# 7. Controlled authoritative dependencies
# --------------------------------------------------

class SuccessfulDependencies:

    async def verify_receipt_request_binding(
        self, envelope
    ):
        return True

    async def verify_signature(
        self, envelope, evidence
    ):
        return True

    async def verify_evidence_request_binding(
        self, envelope, evidence
    ):
        return True

    async def verify_historical_device_trust(
        self, envelope, evidence
    ):
        return True

    async def verify_historical_acceptance(
        self, envelope, evidence
    ):
        return True

    async def verify_outcome_consistency(
        self, envelope
    ):
        return True

    async def verify_current_device_trust(
        self, envelope, evidence
    ):
        return True


class SuccessfulCardanoClient:

    async def verify_commitment(self, envelope):

        return CardanoVerificationResult(
            cardanoCommitmentValid=True,
            status="VALID",
            network="preprod",
            metadataLabel=2026,
            txHash=envelope.cardano.txHash,
            computedCommitment="d" * 64,
            onChainCommitment="d" * 64,
            errorCode=None,
        )


def run_verification(envelope, dependencies):

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=SuccessfulCardanoClient(),
    )

    return asyncio.run(
        service.verify_receipt(envelope)
    )


CHECK_FIELDS = [
    "signatureValid",
    "requestBindingValid",
    "validWhenSigned",
    "historicalAcceptanceValid",
    "outcomeConsistencyValid",
    "trustedNow",
    "cardanoCommitmentValid",
]


# --------------------------------------------------
# 8. Combined verification
# --------------------------------------------------

def test_all_checks_successful(receipt_data):

    result = run_verification(
        make_envelope(receipt_data),
        SuccessfulDependencies(),
    )

    for field in CHECK_FIELDS:

        assert getattr(result, field) is True


def test_local_checks_cannot_establish_authenticity(
    receipt_data,
):

    result = run_verification(
        make_envelope(receipt_data),
        UnavailableVerificationDependencies(),
    )

    for field in CHECK_FIELDS[:-1]:

        assert getattr(result, field) is None

    assert result.cardanoCommitmentValid is True


def test_invalid_binding_overrides_dependency_success(
    receipt_data,
):

    receipt_data["receipt"]["evidence"][0][
        "signedPayload"
    ]["requestHash"] = "f" * 64

    result = run_verification(
        make_envelope(receipt_data),
        SuccessfulDependencies(),
    )

    assert result.requestBindingValid is False

    assert result.cardanoCommitmentValid is True


def test_invalid_binding_overrides_unavailable_dependency(
    receipt_data,
):

    receipt_data["receipt"]["evidence"][0][
        "signedPayload"
    ]["requestHash"] = "f" * 64

    result = run_verification(
        make_envelope(receipt_data),
        UnavailableVerificationDependencies(),
    )

    assert result.requestBindingValid is False


def test_invalid_acceptance_overrides_dependency_success(
    receipt_data,
):

    receipt_data["receipt"]["evidence"][0][
        "acceptedAt"
    ] = "2026-11-24T12:10:00Z"

    result = run_verification(
        make_envelope(receipt_data),
        SuccessfulDependencies(),
    )

    assert result.historicalAcceptanceValid is False

    assert result.signatureValid is True


def test_invalid_outcome_overrides_dependency_success(
    receipt_data,
):

    receipt_data["receipt"]["reasonCode"] = (
        "AWAITING_RESPONSES"
    )

    result = run_verification(
        make_envelope(receipt_data),
        SuccessfulDependencies(),
    )

    assert result.outcomeConsistencyValid is False

    assert result.cardanoCommitmentValid is True


# --------------------------------------------------
# 9. Dependency exception isolation
# --------------------------------------------------

@pytest.mark.parametrize("method,affected_field", [
    (
        "verify_receipt_request_binding",
        "requestBindingValid",
    ),
    (
        "verify_signature",
        "signatureValid",
    ),
    (
        "verify_evidence_request_binding",
        "requestBindingValid",
    ),
    (
        "verify_historical_device_trust",
        "validWhenSigned",
    ),
    (
        "verify_historical_acceptance",
        "historicalAcceptanceValid",
    ),
    (
        "verify_outcome_consistency",
        "outcomeConsistencyValid",
    ),
    (
        "verify_current_device_trust",
        "trustedNow",
    ),
])
def test_dependency_exception_isolation(
    receipt_data,
    method,
    affected_field,
    caplog,
):

    dependencies = SuccessfulDependencies()

    async def failing_dependency(*args):

        raise RuntimeError("sensitive_test_detail")

    setattr(
        dependencies,
        method,
        failing_dependency,
    )

    result = run_verification(
        make_envelope(receipt_data),
        dependencies,
    )

    for field in CHECK_FIELDS:

        expected = (
            None
            if field == affected_field
            else True
        )

        assert getattr(result, field) is expected

    assert "sensitive_test_detail" not in caplog.text


def test_cancellation_is_not_suppressed(receipt_data):

    dependencies = SuccessfulDependencies()

    async def cancelled_dependency(*args):

        raise asyncio.CancelledError()

    dependencies.verify_signature = (
        cancelled_dependency
    )

    with pytest.raises(asyncio.CancelledError):

        run_verification(
            make_envelope(receipt_data),
            dependencies,
        )


# --------------------------------------------------
# 10. Original receipt preservation
# --------------------------------------------------

def test_original_receipt_not_modified(
    corroborated_data,
):

    envelope = make_envelope(corroborated_data)

    original = envelope.model_dump(mode="json")

    run_verification(
        envelope,
        SuccessfulDependencies(),
    )

    assert envelope.model_dump(mode="json") == original


def test_invalid_order_not_silently_corrected(
    corroborated_data,
):

    corroborated_data["receipt"]["evidence"].reverse()

    envelope = make_envelope(corroborated_data)

    original = envelope.model_dump(mode="json")

    result = run_verification(
        envelope,
        SuccessfulDependencies(),
    )

    assert result.outcomeConsistencyValid is False

    assert envelope.model_dump(mode="json") == original


def test_dependency_cannot_mutate_original_receipt(
    receipt_data,
):

    envelope = make_envelope(receipt_data)

    original = envelope.model_dump(mode="json")

    dependencies = SuccessfulDependencies()

    async def mutating_dependency(
        supplied_envelope,
        evidence,
    ):

        supplied_envelope.receipt.evidence.clear()

        evidence.signedPayload["requestHash"] = "f" * 64

        return True

    dependencies.verify_signature = mutating_dependency

    result = run_verification(
        envelope,
        dependencies,
    )

    assert result.signatureValid is True

    assert result.requestBindingValid is True

    assert envelope.model_dump(mode="json") == original


# --------------------------------------------------
# 11. Historical versus current trust
# --------------------------------------------------

def test_current_compromise_preserves_historical_results(
    receipt_data,
):

    dependencies = SuccessfulDependencies()

    async def compromised_now(*args):

        return False

    dependencies.verify_current_device_trust = (
        compromised_now
    )

    result = run_verification(
        make_envelope(receipt_data),
        dependencies,
    )

    assert result.trustedNow is False

    assert result.validWhenSigned is True

    assert result.historicalAcceptanceValid is True

    assert result.outcomeConsistencyValid is True

    assert result.signatureValid is True
