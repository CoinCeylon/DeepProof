"""
DeepProof - Receipt Verification Tests

Owner: Person 2
Reference: Receipt Verification Implementation Plan v3

Tests receipt input and response model validation.
All receipt data in this file is synthetic test data.
"""

from copy import deepcopy

import pytest
from pydantic import ValidationError

from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
    CardanoVerificationResult,
    ReceiptVerificationResult,
)


# --------------------------------------------------
# 1. Sample receipt fixture
# --------------------------------------------------

@pytest.fixture
def sample_receipt():
    return {
        "receipt": {
            "version": 1,
            "receiptId": (
                "rcpt_550e8400-e29b-41d4-a716-446655440002"
            ),
            "requestId": (
                "req_550e8400-e29b-41d4-a716-446655440000"
            ),
            "requestHash": "a" * 64,
            "outcome": "DIRECTLY_AUTHORISED",
            "policyVersion": 1,
            "reasonCode": "SENDER_CONFIRMED",
            "evidence": [
                {
                    "signedPayload": {
                        "version": 1,
                        "requestId": (
                            "req_550e8400-e29b-41d4-a716-446655440000"
                        ),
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
                    "policyDecisionId": "policy_decision_test_001",
                }
            ],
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


# --------------------------------------------------
# 2. Sample Cardano response fixture
# --------------------------------------------------

@pytest.fixture
def sample_cardano_response():
    return {
        "cardanoCommitmentValid": True,
        "status": "VALID",
        "network": "preprod",
        "metadataLabel": 2026,
        "txHash": "e" * 64,
        "computedCommitment": "d" * 64,
        "onChainCommitment": "d" * 64,
        "errorCode": None,
    }


# --------------------------------------------------
# 3. Receipt input model tests
# --------------------------------------------------

def test_valid_receipt_envelope(sample_receipt):
    result = ReceiptEnvelope.model_validate(sample_receipt)

    assert result.receipt.version == 1
    assert result.receipt.outcome == "DIRECTLY_AUTHORISED"
    assert result.cardano.network == "preprod"


def test_signed_payload_preserved(sample_receipt):
    original = deepcopy(
        sample_receipt["receipt"]["evidence"][0]["signedPayload"]
    )

    result = ReceiptEnvelope.model_validate(sample_receipt)

    assert result.receipt.evidence[0].signedPayload == original


def test_missing_receipt_object(sample_receipt):
    del sample_receipt["receipt"]

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_receipt_version(sample_receipt):
    sample_receipt["receipt"]["version"] = 2

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_request_id(sample_receipt):
    sample_receipt["receipt"]["requestId"] = "invalid-id"

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_receipt_id(sample_receipt):
    sample_receipt["receipt"]["receiptId"] = "invalid-id"

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_request_hash(sample_receipt):
    sample_receipt["receipt"]["requestHash"] = "invalid-hash"

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_outcome(sample_receipt):
    sample_receipt["receipt"]["outcome"] = "UNKNOWN"

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_salt_length(sample_receipt):
    sample_receipt["salt"] = "a" * 32

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_salt_encoding(sample_receipt):
    sample_receipt["salt"] = "z" * 64

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_missing_signature(sample_receipt):
    del sample_receipt["receipt"]["evidence"][0]["signature"]

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_unverified_empty_evidence(sample_receipt):
    sample_receipt["receipt"]["outcome"] = "UNVERIFIED"
    sample_receipt["receipt"]["evidence"] = []

    result = ReceiptEnvelope.model_validate(sample_receipt)

    assert result.receipt.outcome == "UNVERIFIED"
    assert result.receipt.evidence == []


def test_unexpected_receipt_field(sample_receipt):
    sample_receipt["receipt"]["unexpectedField"] = "test"

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_cardano_network(sample_receipt):
    sample_receipt["cardano"]["network"] = "mainnet"

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


def test_invalid_metadata_label(sample_receipt):
    sample_receipt["cardano"]["metadataLabel"] = 9999

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(sample_receipt)


# --------------------------------------------------
# 4. Cardano response model tests
# --------------------------------------------------

def test_valid_cardano_response(sample_cardano_response):
    result = CardanoVerificationResult.model_validate(
        sample_cardano_response
    )

    assert result.cardanoCommitmentValid is True
    assert result.status == "VALID"


def test_invalid_cardano_status(sample_cardano_response):
    sample_cardano_response["status"] = "UNKNOWN"

    with pytest.raises(ValidationError):
        CardanoVerificationResult.model_validate(
            sample_cardano_response
        )


def test_pending_cardano_response(sample_cardano_response):
    sample_cardano_response["cardanoCommitmentValid"] = None
    sample_cardano_response["status"] = "PENDING"
    sample_cardano_response["onChainCommitment"] = None

    result = CardanoVerificationResult.model_validate(
        sample_cardano_response
    )

    assert result.cardanoCommitmentValid is None
    assert result.status == "PENDING"


def test_cardano_boolean_type_is_strict(sample_cardano_response):
    sample_cardano_response["cardanoCommitmentValid"] = "true"

    with pytest.raises(ValidationError):
        CardanoVerificationResult.model_validate(
            sample_cardano_response
        )


# --------------------------------------------------
# 5. Combined response model tests
# --------------------------------------------------

def test_combined_verification_response(sample_cardano_response):
    result = ReceiptVerificationResult.model_validate({
        "signatureValid": True,
        "requestBindingValid": True,
        "validWhenSigned": True,
        "historicalAcceptanceValid": True,
        "outcomeConsistencyValid": True,
        "trustedNow": False,
        "cardanoCommitmentValid": True,
        "cardanoVerification": sample_cardano_response,
    })

    assert result.signatureValid is True
    assert result.requestBindingValid is True
    assert result.validWhenSigned is True
    assert result.trustedNow is False
    assert result.cardanoCommitmentValid is True
    assert result.cardanoVerification.status == "VALID"


def test_nullable_verification_results(sample_cardano_response):
    sample_cardano_response["cardanoCommitmentValid"] = None
    sample_cardano_response["status"] = "UNAVAILABLE"
    sample_cardano_response["onChainCommitment"] = None

    result = ReceiptVerificationResult.model_validate({
        "signatureValid": None,
        "requestBindingValid": None,
        "validWhenSigned": None,
        "historicalAcceptanceValid": None,
        "outcomeConsistencyValid": None,
        "trustedNow": None,
        "cardanoCommitmentValid": None,
        "cardanoVerification": sample_cardano_response,
    })

    assert result.signatureValid is None
    assert result.requestBindingValid is None
    assert result.validWhenSigned is None
    assert result.trustedNow is None
    assert result.cardanoCommitmentValid is None


# --------------------------------------------------
# 6. Multiple-evidence aggregation tests
# --------------------------------------------------

from request_management.app.services.receipt_verification_service import (
    aggregate_verification_results,
)


@pytest.mark.parametrize(
    "results, expected",
    [
        ([True], True),
        ([False], False),
        ([None], None),
        ([True, True], True),
        ([True, False], False),
        ([False, False], False),
        ([True, None], None),
        ([False, None], False),
        ([None, None], None),
        ([True, True, True], True),
        ([True, True, False], False),
        ([True, True, None], None),
        ([True, False, None], False),
        ([], None),
    ],
)
def test_aggregate_verification_results(results, expected):
    actual = aggregate_verification_results(results)

    assert actual is expected


# --------------------------------------------------
# 7. Empty evidence handling tests
# --------------------------------------------------

from request_management.app.services.receipt_verification_service import (
    has_empty_evidence,
    get_empty_evidence_results,
)


def test_has_empty_evidence(sample_receipt):
    sample_receipt["receipt"]["outcome"] = "UNVERIFIED"
    sample_receipt["receipt"]["evidence"] = []

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    assert has_empty_evidence(envelope) is True


def test_has_nonempty_evidence(sample_receipt):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    assert has_empty_evidence(envelope) is False


def test_empty_evidence_verification_results(
    sample_receipt,
):
    sample_receipt["receipt"]["outcome"] = "UNVERIFIED"
    sample_receipt["receipt"]["evidence"] = []

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    result = get_empty_evidence_results(envelope)

    assert result == {
        "signatureValid": None,
        "validWhenSigned": None,
        "trustedNow": None,
    }


def test_empty_evidence_preserves_independent_checks(
    sample_receipt,
):
    sample_receipt["receipt"]["outcome"] = "UNVERIFIED"
    sample_receipt["receipt"]["evidence"] = []

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    result = get_empty_evidence_results(envelope)

    assert "requestBindingValid" not in result
    assert "cardanoCommitmentValid" not in result


def test_empty_evidence_handler_rejects_nonempty_receipt(
    sample_receipt,
):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    with pytest.raises(ValueError):
        get_empty_evidence_results(envelope)


@pytest.mark.parametrize(
    "outcome",
    [
        "DIRECTLY_AUTHORISED",
        "REJECTED",
        "CORROBORATED_NOT_AUTHORISED",
    ],
)
def test_empty_evidence_handler_rejects_invalid_outcomes(
    sample_receipt,
    outcome,
):
    sample_receipt["receipt"]["outcome"] = outcome
    sample_receipt["receipt"]["evidence"] = []

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    with pytest.raises(ValueError):
        get_empty_evidence_results(envelope)

# --------------------------------------------------
# 8. Cardano response consistency tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "status, validity",
    [
        ("VALID", True),
        ("INVALID", False),
        ("PENDING", None),
        ("MISSING", None),
        ("UNAVAILABLE", None),
    ],
)
def test_valid_cardano_status_consistency(
    sample_cardano_response,
    status,
    validity,
):
    sample_cardano_response["status"] = status

    sample_cardano_response[
        "cardanoCommitmentValid"
    ] = validity

    result = CardanoVerificationResult.model_validate(
        sample_cardano_response
    )

    assert result.status == status
    assert result.cardanoCommitmentValid is validity


@pytest.mark.parametrize(
    "status, validity",
    [
        ("VALID", False),
        ("VALID", None),
        ("INVALID", True),
        ("INVALID", None),
        ("PENDING", True),
        ("PENDING", False),
        ("MISSING", True),
        ("MISSING", False),
        ("UNAVAILABLE", True),
        ("UNAVAILABLE", False),
    ],
)
def test_invalid_cardano_status_consistency(
    sample_cardano_response,
    status,
    validity,
):
    sample_cardano_response["status"] = status

    sample_cardano_response[
        "cardanoCommitmentValid"
    ] = validity

    with pytest.raises(ValidationError):
        CardanoVerificationResult.model_validate(
            sample_cardano_response
        )


@pytest.mark.parametrize(
    "field",
    [
        "txHash",
        "computedCommitment",
        "onChainCommitment",
    ],
)
def test_valid_cardano_requires_commitment_fields(
    sample_cardano_response,
    field,
):
    sample_cardano_response[field] = None

    with pytest.raises(ValidationError):
        CardanoVerificationResult.model_validate(
            sample_cardano_response
        )


def test_valid_cardano_rejects_commitment_mismatch(
    sample_cardano_response,
):
    sample_cardano_response[
        "onChainCommitment"
    ] = "f" * 64

    with pytest.raises(ValidationError):
        CardanoVerificationResult.model_validate(
            sample_cardano_response
        )


@pytest.mark.parametrize(
    "top_level_value",
    [False, None],
)
def test_combined_cardano_consistency(
    sample_cardano_response,
    top_level_value,
):
    with pytest.raises(ValidationError):
        ReceiptVerificationResult.model_validate({
            "signatureValid": True,
            "requestBindingValid": True,
            "validWhenSigned": True,
            "historicalAcceptanceValid": True,
            "outcomeConsistencyValid": True,
            "trustedNow": True,
            "cardanoCommitmentValid": top_level_value,
            "cardanoVerification": sample_cardano_response,
        })

# --------------------------------------------------
# 9. Main verification service tests
# --------------------------------------------------

import asyncio

from request_management.app.services.receipt_verification_service import (
    ReceiptVerificationService,
    UnavailableVerificationDependencies,
)

from request_management.app.services.cardano_verification_client import (
    CardanoServiceUnavailable,
    CardanoServiceHTTPError,
    CardanoServiceInvalidResponse,
)


# --------------------------------------------------
# 9.1 Mock verification dependencies
# --------------------------------------------------

class MockVerificationDependencies:

    def __init__(
        self,
        receipt_binding=True,
        signature=True,
        evidence_binding=True,
        historical_trust=True,
        current_trust=True,
        historical_acceptance=True,
        outcome_consistency=True,
    ):
        self.receipt_binding = receipt_binding
        self.signature = signature
        self.evidence_binding = evidence_binding
        self.historical_trust = historical_trust
        self.current_trust = current_trust
        self.historical_acceptance = historical_acceptance
        self.outcome_consistency = outcome_consistency

        self.calls = {
            "receipt_binding": 0,
            "signature": 0,
            "evidence_binding": 0,
            "historical_trust": 0,
            "current_trust": 0,
            "historical_acceptance": 0,
            "outcome_consistency": 0,
        }

    async def verify_receipt_request_binding(
        self,
        envelope,
    ):
        self.calls["receipt_binding"] += 1
        return self.receipt_binding

    async def verify_signature(
        self,
        envelope,
        evidence,
    ):
        self.calls["signature"] += 1
        return self.signature

    async def verify_evidence_request_binding(
        self,
        envelope,
        evidence,
    ):
        self.calls["evidence_binding"] += 1
        return self.evidence_binding

    async def verify_historical_device_trust(
        self,
        envelope,
        evidence,
    ):
        self.calls["historical_trust"] += 1
        return self.historical_trust

    async def verify_current_device_trust(
        self,
        envelope,
        evidence,
    ):
        self.calls["current_trust"] += 1
        return self.current_trust


    async def verify_historical_acceptance(self, envelope, evidence):
        self.calls["historical_acceptance"] += 1
        return self.historical_acceptance

    async def verify_outcome_consistency(self, envelope):
        self.calls["outcome_consistency"] += 1
        return self.outcome_consistency


# --------------------------------------------------
# 9.2 Mock Cardano client
# --------------------------------------------------

class MockCardanoClient:

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = 0

    async def verify_commitment(self, envelope):

        self.calls += 1

        if self.error is not None:
            raise self.error

        return self.response

# --------------------------------------------------
# 9.3 Successful verification
# --------------------------------------------------

def test_service_all_checks_pass(
    sample_receipt,
    sample_cardano_response,
):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    dependencies = MockVerificationDependencies()

    cardano_client = MockCardanoClient(
        response=CardanoVerificationResult.model_validate(
            sample_cardano_response
        )
    )

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=cardano_client,
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    assert result.signatureValid is True
    assert result.requestBindingValid is True
    assert result.validWhenSigned is True
    assert result.trustedNow is True
    assert result.cardanoCommitmentValid is True

    assert cardano_client.calls == 1


# --------------------------------------------------
# 9.4 Independent verification checks
# --------------------------------------------------

@pytest.mark.parametrize(
    "dependency_field, response_field",
    [
        ("signature", "signatureValid"),
        ("receipt_binding", "requestBindingValid"),
        ("evidence_binding", "requestBindingValid"),
        ("historical_trust", "validWhenSigned"),
        ("current_trust", "trustedNow"),
    ],
)
def test_service_independent_failed_checks(
    sample_receipt,
    sample_cardano_response,
    dependency_field,
    response_field,
):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    dependencies = MockVerificationDependencies(
        **{dependency_field: False}
    )

    cardano_client = MockCardanoClient(
        response=CardanoVerificationResult.model_validate(
            sample_cardano_response
        )
    )

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=cardano_client,
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    fields = [
        "signatureValid",
        "requestBindingValid",
        "validWhenSigned",
        "trustedNow",
        "cardanoCommitmentValid",
    ]

    for field in fields:
        expected = field != response_field

        assert getattr(result, field) is expected

    assert cardano_client.calls == 1


# --------------------------------------------------
# 9.5 Historical and current device trust
# --------------------------------------------------

def test_service_device_suspended_after_signing(
    sample_receipt,
    sample_cardano_response,
):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    dependencies = MockVerificationDependencies(
        historical_trust=True,
        current_trust=False,
    )

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=MockCardanoClient(
            response=CardanoVerificationResult.model_validate(
                sample_cardano_response
            )
        ),
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    assert result.historicalAcceptanceValid is True
    assert result.outcomeConsistencyValid is True
    assert result.validWhenSigned is True
    assert result.trustedNow is False
    assert result.signatureValid is True


# --------------------------------------------------
# 9.6 Unavailable verification dependencies
# --------------------------------------------------

def test_service_unavailable_dependencies(
    sample_receipt,
    sample_cardano_response,
):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    service = ReceiptVerificationService(
        dependencies=UnavailableVerificationDependencies(),
        cardano_client=MockCardanoClient(
            response=CardanoVerificationResult.model_validate(
                sample_cardano_response
            )
        ),
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    assert result.historicalAcceptanceValid is None
    assert result.outcomeConsistencyValid is None
    assert result.signatureValid is None
    assert result.requestBindingValid is None
    assert result.validWhenSigned is None
    assert result.trustedNow is None

    assert result.cardanoCommitmentValid is True


# --------------------------------------------------
# 9.7 Empty evidence orchestration
# --------------------------------------------------

def test_service_empty_evidence(
    sample_receipt,
    sample_cardano_response,
):
    sample_receipt["receipt"]["outcome"] = "UNVERIFIED"
    sample_receipt["receipt"]["evidence"] = []

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    dependencies = MockVerificationDependencies()

    cardano_client = MockCardanoClient(
        response=CardanoVerificationResult.model_validate(
            sample_cardano_response
        )
    )

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=cardano_client,
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    assert result.signatureValid is None
    assert result.validWhenSigned is None
    assert result.trustedNow is None

    assert result.requestBindingValid is True
    assert result.cardanoCommitmentValid is True

    assert dependencies.calls["receipt_binding"] == 1
    assert dependencies.calls["signature"] == 0
    assert dependencies.calls["evidence_binding"] == 0
    assert dependencies.calls["historical_trust"] == 0
    assert dependencies.calls["current_trust"] == 0

    assert cardano_client.calls == 1


# --------------------------------------------------
# 9.8 Multiple-evidence orchestration
# --------------------------------------------------

def test_service_multiple_evidence_entries(
    sample_receipt,
    sample_cardano_response,
):
    second_evidence = deepcopy(
        sample_receipt["receipt"]["evidence"][0]
    )

    second_evidence["signedPayload"]["deviceId"] = (
        "device_second"
    )

    sample_receipt["receipt"]["evidence"].append(
        second_evidence
    )

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    dependencies = MockVerificationDependencies()

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=MockCardanoClient(
            response=CardanoVerificationResult.model_validate(
                sample_cardano_response
            )
        ),
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    assert dependencies.calls["receipt_binding"] == 1
    assert dependencies.calls["signature"] == 2
    assert dependencies.calls["evidence_binding"] == 2
    assert dependencies.calls["historical_trust"] == 2
    assert dependencies.calls["current_trust"] == 2

    assert result.signatureValid is True


# --------------------------------------------------
# 9.9 Cardano communication failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "error_type, expected_error_code",
    [
        (
            CardanoServiceUnavailable,
            "CARDANO_SERVICE_UNAVAILABLE",
        ),
        (
            CardanoServiceHTTPError,
            "CARDANO_SERVICE_HTTP_ERROR",
        ),
        (
            CardanoServiceInvalidResponse,
            "CARDANO_INVALID_RESPONSE",
        ),
    ],
)
def test_service_cardano_failure_handling(
    sample_receipt,
    error_type,
    expected_error_code,
):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    service = ReceiptVerificationService(
        dependencies=MockVerificationDependencies(),
        cardano_client=MockCardanoClient(
            error=error_type("Simulated failure")
        ),
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    assert result.signatureValid is True
    assert result.requestBindingValid is True
    assert result.validWhenSigned is True
    assert result.trustedNow is True

    assert result.cardanoCommitmentValid is None

    assert result.cardanoVerification.status == (
        "UNAVAILABLE"
    )

    assert result.cardanoVerification.errorCode == (
        expected_error_code
    )


# --------------------------------------------------
# 9.10 Cardano verification statuses
# --------------------------------------------------

@pytest.mark.parametrize(
    "status, validity",
    [
        ("VALID", True),
        ("INVALID", False),
        ("PENDING", None),
        ("MISSING", None),
        ("UNAVAILABLE", None),
    ],
)
def test_service_preserves_cardano_status(
    sample_receipt,
    sample_cardano_response,
    status,
    validity,
):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    sample_cardano_response["status"] = status

    sample_cardano_response[
        "cardanoCommitmentValid"
    ] = validity

    if status == "MISSING":
        sample_cardano_response["txHash"] = None

    if status in ("PENDING", "MISSING", "UNAVAILABLE"):
        sample_cardano_response["onChainCommitment"] = None

    service = ReceiptVerificationService(
        dependencies=MockVerificationDependencies(),
        cardano_client=MockCardanoClient(
            response=CardanoVerificationResult.model_validate(
                sample_cardano_response
            )
        ),
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    assert result.cardanoCommitmentValid is validity

    assert result.cardanoVerification.status == status

    assert (
        result.cardanoVerification.cardanoCommitmentValid
        is validity
    )


# --------------------------------------------------
# 9.11 Receipt remains unchanged
# --------------------------------------------------

def test_service_does_not_modify_receipt(
    sample_receipt,
    sample_cardano_response,
):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    original = deepcopy(
        envelope.model_dump(mode="json")
    )

    service = ReceiptVerificationService(
        dependencies=MockVerificationDependencies(),
        cardano_client=MockCardanoClient(
            response=CardanoVerificationResult.model_validate(
                sample_cardano_response
            )
        ),
    )

    asyncio.run(
        service.verify_receipt(envelope)
    )

    assert envelope.model_dump(mode="json") == original

# --------------------------------------------------
# 10. Additional receipt validation tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-11-24T12:03:01Z",
        "2028-02-29T12:00:00Z",
        "2026-01-01T00:00:00Z",
        "2026-12-31T23:59:59Z",
    ],
)
def test_valid_calendar_timestamp(
    sample_receipt,
    timestamp,
):

    sample_receipt["receipt"]["createdAt"] = timestamp

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    assert envelope.receipt.createdAt == timestamp


@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-02-29T12:00:00Z",
        "2026-13-24T12:00:00Z",
        "2026-11-31T12:00:00Z",
        "2026-11-24T25:00:00Z",
        "2026-11-24T12:60:00Z",
        "2026-11-24T12:00:60Z",
        "5449-06-89T73:56:38Z",
        "0000-01-01T12:00:00Z",
        "2026-11-24T12:00:00+00:00",
        "2026-11-24T12:00:00.123Z",
    ],
)
def test_invalid_calendar_timestamp(
    sample_receipt,
    timestamp,
):

    sample_receipt["receipt"]["createdAt"] = timestamp

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


@pytest.mark.parametrize(
    "version",
    [
        True,
        False,
        "1",
        1.0,
        None,
        0,
        2,
    ],
)
def test_strict_receipt_version(
    sample_receipt,
    version,
):

    sample_receipt["receipt"]["version"] = version

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


def test_valid_integer_receipt_version(
    sample_receipt,
):

    sample_receipt["receipt"]["version"] = 1

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    assert envelope.receipt.version == 1

    assert type(envelope.receipt.version) is int

# --------------------------------------------------
# 11. Mixed multiple-evidence verification tests
# --------------------------------------------------

class MixedVerificationDependencies(
    MockVerificationDependencies
):

    def __init__(
        self,
        evidence_results,
        receipt_binding=True,
    ):

        super().__init__(
            receipt_binding=receipt_binding
        )

        self.evidence_results = evidence_results

    async def verify_signature(
        self,
        envelope,
        evidence,
    ):

        self.calls["signature"] += 1

        device_id = evidence.signedPayload["deviceId"]

        return self.evidence_results[
            device_id
        ]["signature"]

    async def verify_evidence_request_binding(
        self,
        envelope,
        evidence,
    ):

        self.calls["evidence_binding"] += 1

        device_id = evidence.signedPayload["deviceId"]

        return self.evidence_results[
            device_id
        ]["binding"]

    async def verify_historical_device_trust(
        self,
        envelope,
        evidence,
    ):

        self.calls["historical_trust"] += 1

        device_id = evidence.signedPayload["deviceId"]

        return self.evidence_results[
            device_id
        ]["historical"]

    async def verify_current_device_trust(
        self,
        envelope,
        evidence,
    ):

        self.calls["current_trust"] += 1

        device_id = evidence.signedPayload["deviceId"]

        return self.evidence_results[
            device_id
        ]["current"]


@pytest.fixture
def multiple_evidence_receipt(sample_receipt):

    receipt = sample_receipt["receipt"]

    receipt["outcome"] = (
        "CORROBORATED_NOT_AUTHORISED"
    )

    receipt["reasonCode"] = "THRESHOLD_MET"

    receipt["createdAt"] = (
        "2026-11-24T12:10:00Z"
    )

    first_evidence = deepcopy(
        receipt["evidence"][0]
    )

    second_evidence = deepcopy(first_evidence)

    first_evidence["signedPayload"].update({
        "deviceId": "device_corroborator_1",
        "corroboratorId": "member_perera_dilini",
        "decision": "CORROBORATED",
        "response": "SUPPORTS_REQUEST",
        "signedAt": "2026-11-24T12:06:00Z",
    })

    first_evidence.update({
        "receivedAt": "2026-11-24T12:06:00Z",
        "acceptedAt": "2026-11-24T12:06:01Z",
        "policyDecisionId": "policy_decision_test_002",
    })

    second_evidence["signedPayload"].update({
        "deviceId": "device_corroborator_2",
        "corroboratorId": "member_perera_kamal",
        "decision": "CORROBORATED",
        "response": "SUPPORTS_REQUEST",
        "signedAt": "2026-11-24T12:07:00Z",
    })

    second_evidence.update({
        "receivedAt": "2026-11-24T12:07:00Z",
        "acceptedAt": "2026-11-24T12:07:01Z",
        "policyDecisionId": "policy_decision_test_003",
    })

    receipt["evidence"] = [
        first_evidence,
        second_evidence,
    ]

    return sample_receipt


@pytest.mark.parametrize(
    "first_value, second_value, expected",
    [
        (True, True, True),
        (True, False, False),
        (False, True, False),
        (False, False, False),
        (True, None, None),
        (None, True, None),
        (False, None, False),
        (None, False, False),
        (None, None, None),
    ],
)
@pytest.mark.parametrize(
    "check_name, response_field",
    [
        ("signature", "signatureValid"),
        ("binding", "requestBindingValid"),
        ("historical", "validWhenSigned"),
        ("current", "trustedNow"),
    ],
)
def test_service_mixed_evidence_results(
    multiple_evidence_receipt,
    sample_cardano_response,
    first_value,
    second_value,
    expected,
    check_name,
    response_field,
):

    envelope = ReceiptEnvelope.model_validate(
        multiple_evidence_receipt
    )

    evidence_results = {
        "device_corroborator_1": {
            "signature": True,
            "binding": True,
            "historical": True,
            "current": True,
        },
        "device_corroborator_2": {
            "signature": True,
            "binding": True,
            "historical": True,
            "current": True,
        },
    }

    evidence_results[
        "device_corroborator_1"
    ][check_name] = first_value

    evidence_results[
        "device_corroborator_2"
    ][check_name] = second_value

    dependencies = MixedVerificationDependencies(
        evidence_results=evidence_results
    )

    cardano_client = MockCardanoClient(
        response=CardanoVerificationResult.model_validate(
            sample_cardano_response
        )
    )

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=cardano_client,
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    verification_fields = [
        "signatureValid",
        "requestBindingValid",
        "validWhenSigned",
        "trustedNow",
    ]

    for field in verification_fields:

        expected_value = (
            expected
            if field == response_field
            else True
        )

        assert getattr(result, field) is expected_value

    assert result.cardanoCommitmentValid is True

    assert dependencies.calls["receipt_binding"] == 1
    assert dependencies.calls["signature"] == 2
    assert dependencies.calls["evidence_binding"] == 2
    assert dependencies.calls["historical_trust"] == 2
    assert dependencies.calls["current_trust"] == 2

    assert cardano_client.calls == 1

@pytest.mark.parametrize(
    "receipt_binding, evidence_binding, expected",
    [
        (True, True, True),
        (True, False, False),
        (True, None, None),
        (False, True, False),
        (False, False, False),
        (False, None, False),
        (None, True, None),
        (None, False, False),
        (None, None, None),
    ],
)
def test_service_combined_request_binding(
    multiple_evidence_receipt,
    sample_cardano_response,
    receipt_binding,
    evidence_binding,
    expected,
):

    envelope = ReceiptEnvelope.model_validate(
        multiple_evidence_receipt
    )

    dependencies = MockVerificationDependencies(
        receipt_binding=receipt_binding,
        evidence_binding=evidence_binding,
    )

    service = ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=MockCardanoClient(
            response=CardanoVerificationResult.model_validate(
                sample_cardano_response
            )
        ),
    )

    result = asyncio.run(
        service.verify_receipt(envelope)
    )

    assert result.requestBindingValid is expected

    assert result.signatureValid is True
    assert result.validWhenSigned is True
    assert result.trustedNow is True
    assert result.cardanoCommitmentValid is True

# --------------------------------------------------
# 11A. Updated receipt contract tests
# --------------------------------------------------

def test_updated_receipt_contract(sample_receipt):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    assert envelope.receipt.policyVersion == 1
    assert envelope.receipt.reasonCode == "SENDER_CONFIRMED"

    evidence = envelope.receipt.evidence[0]

    assert evidence.receivedAt == (
        "2026-11-24T12:03:00Z"
    )

    assert evidence.acceptedAt == (
        "2026-11-24T12:03:01Z"
    )

    assert evidence.policyDecisionId == (
        "policy_decision_test_001"
    )


def test_exact_receipt_fields(sample_receipt):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    assert set(envelope.receipt.model_dump()) == {
        "version",
        "receiptId",
        "requestId",
        "requestHash",
        "outcome",
        "policyVersion",
        "reasonCode",
        "evidence",
        "createdAt",
    }


def test_exact_portable_evidence_fields(sample_receipt):
    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    assert set(
        envelope.receipt.evidence[0].model_dump()
    ) == {
        "signedPayload",
        "signature",
        "receivedAt",
        "acceptedAt",
        "policyDecisionId",
    }


@pytest.mark.parametrize(
    "field",
    [
        "policyVersion",
        "reasonCode",
    ],
)
def test_missing_new_receipt_field(
    sample_receipt,
    field,
):
    del sample_receipt["receipt"][field]

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


@pytest.mark.parametrize(
    "field",
    [
        "receivedAt",
        "acceptedAt",
        "policyDecisionId",
    ],
)
def test_missing_new_evidence_field(
    sample_receipt,
    field,
):
    del sample_receipt["receipt"]["evidence"][0][field]

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


@pytest.mark.parametrize(
    "value",
    [
        0,
        -1,
        True,
        "1",
        1.5,
        None,
        9007199254740992,
    ],
)
def test_invalid_receipt_policy_version(
    sample_receipt,
    value,
):
    sample_receipt["receipt"]["policyVersion"] = value

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


@pytest.mark.parametrize(
    "value",
    [
        "",
        None,
        123,
        True,
    ],
)
def test_invalid_receipt_reason_code(
    sample_receipt,
    value,
):
    sample_receipt["receipt"]["reasonCode"] = value

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


@pytest.mark.parametrize(
    "value",
    [
        "",
        None,
        123,
        True,
    ],
)
def test_invalid_policy_decision_id(
    sample_receipt,
    value,
):
    sample_receipt["receipt"]["evidence"][0][
        "policyDecisionId"
    ] = value

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


@pytest.mark.parametrize(
    "field",
    [
        "receivedAt",
        "acceptedAt",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        "invalid-timestamp",
        "2026-11-24",
        "2026-11-24T12:03:00",
        None,
        123,
    ],
)
def test_invalid_evidence_timestamp(
    sample_receipt,
    field,
    value,
):
    sample_receipt["receipt"]["evidence"][0][field] = value

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


@pytest.mark.parametrize(
    "field, value",
    [
        ("verified", True),
        ("eligible", True),
        ("submittedAt", "2026-11-24T12:02:59Z"),
        ("corroboratorId", "member_perera_dilini"),
        ("deviceId", "device_mum"),
    ],
)
def test_reject_internal_portable_evidence_fields(
    sample_receipt,
    field,
    value,
):
    sample_receipt["receipt"]["evidence"][0][field] = value

    with pytest.raises(ValidationError):
        ReceiptEnvelope.model_validate(
            sample_receipt
        )


def test_updated_receipt_preserves_complete_envelope(
    sample_receipt,
):
    original = deepcopy(sample_receipt)

    envelope = ReceiptEnvelope.model_validate(
        sample_receipt
    )

    assert envelope.model_dump(mode="json") == original

    assert sample_receipt == original

# 11A Batch 2 - Extended verification orchestration
@pytest.mark.parametrize("dependency_field,response_field", [
    ("historical_acceptance", "historicalAcceptanceValid"),
    ("outcome_consistency", "outcomeConsistencyValid"),
])
@pytest.mark.parametrize("value,expected", [
    (True, True), (False, False), (None, None),
    ("true", None), ("false", None), (1, None), (0, None),
    ([], None), ({}, None),
])
def test_extended_verification_values(sample_receipt, sample_cardano_response,
                                      dependency_field, response_field, value, expected):
    envelope = ReceiptEnvelope.model_validate(sample_receipt)
    dependencies = MockVerificationDependencies(**{dependency_field: value})
    service = ReceiptVerificationService(dependencies=dependencies,
        cardano_client=MockCardanoClient(response=CardanoVerificationResult.model_validate(sample_cardano_response)))
    result = asyncio.run(service.verify_receipt(envelope))
    assert getattr(result, response_field) is expected
    for field in ("signatureValid", "requestBindingValid", "validWhenSigned", "trustedNow", "cardanoCommitmentValid", "historicalAcceptanceValid", "outcomeConsistencyValid"):
        if field != response_field:
            assert getattr(result, field) is True
    assert dependencies.calls["historical_acceptance"] == 1
    assert dependencies.calls["outcome_consistency"] == 1

@pytest.mark.parametrize("value", [True, False, None])
def test_extended_empty_evidence(sample_receipt, sample_cardano_response, value):
    sample_receipt["receipt"].update(outcome="UNVERIFIED", reasonCode="NO_CORROBORATION", evidence=[])
    dependencies = MockVerificationDependencies(outcome_consistency=value)
    service = ReceiptVerificationService(dependencies=dependencies,
        cardano_client=MockCardanoClient(response=CardanoVerificationResult.model_validate(sample_cardano_response)))
    result = asyncio.run(service.verify_receipt(ReceiptEnvelope.model_validate(sample_receipt)))
    for field in ("signatureValid", "validWhenSigned", "historicalAcceptanceValid", "trustedNow"):
        assert getattr(result, field) is None
    assert result.outcomeConsistencyValid is value
    assert result.requestBindingValid is True
    assert result.cardanoCommitmentValid is True
    assert dependencies.calls["historical_acceptance"] == 0
    assert dependencies.calls["outcome_consistency"] == 1

@pytest.mark.parametrize("values,expected", [
    ([True,True],True), ([True,False],False), ([False,True],False),
    ([True,None],None), ([None,True],None), ([False,None],False),
    ([None,False],False), ([None,None],None), ([False,False],False),
])
def test_multiple_historical_acceptance_results(multiple_evidence_receipt, sample_cardano_response, values, expected):
    class AcceptanceDependencies(MockVerificationDependencies):
        async def verify_historical_acceptance(self, envelope, evidence):
            index = self.calls["historical_acceptance"]
            self.calls["historical_acceptance"] += 1
            return values[index]
    dependencies = AcceptanceDependencies()
    service = ReceiptVerificationService(dependencies=dependencies,
        cardano_client=MockCardanoClient(response=CardanoVerificationResult.model_validate(sample_cardano_response)))
    result = asyncio.run(service.verify_receipt(ReceiptEnvelope.model_validate(multiple_evidence_receipt)))
    assert result.historicalAcceptanceValid is expected
    assert result.outcomeConsistencyValid is True
    assert dependencies.calls["historical_acceptance"] == 2
    assert dependencies.calls["outcome_consistency"] == 1

@pytest.mark.parametrize("values,expected", [(["true"],None), ([1],None), ([0],None), ([True,"true"],None), ([False,"true"],False), ([False,1],False)])
def test_malformed_aggregation_values(values, expected):
    assert aggregate_verification_results(values) is expected
