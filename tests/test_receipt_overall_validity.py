"""Tests for historical overall receipt validity.

All data in this module is synthetic test data.
No production database or external verification service is used.
"""

from copy import deepcopy
from itertools import product

import pytest

from request_management.app.models.receipt_verification import (
    ReceiptEnvelope,
    ReceiptVerificationResult,
)

from request_management.app.routers.receipt_verification import (
    RECEIPT_REQUEST_EXAMPLE,
    RECEIPT_VERIFICATION_RESPONSES,
)

from request_management.app.services.receipt_overall_validity import (
    derive_overall_receipt_validity,
)


def make_envelope(
    outcome="DIRECTLY_AUTHORISED",
    decisions=("CONFIRMED",),
):
    data = deepcopy(RECEIPT_REQUEST_EXAMPLE)
    receipt = data["receipt"]
    template = deepcopy(receipt["evidence"][0])

    receipt["outcome"] = outcome
    receipt["evidence"] = []

    for index, decision in enumerate(decisions):
        evidence = deepcopy(template)
        evidence["signedPayload"]["decision"] = decision
        evidence["policyDecisionId"] = f"test-policy-{index}"
        receipt["evidence"].append(evidence)

    return ReceiptEnvelope.model_validate(data)


def make_report(**overrides):
    data = deepcopy(
        RECEIPT_VERIFICATION_RESPONSES[200]
        ["content"]["application/json"]
        ["examples"]["all_checks_pass"]["value"]
    )

    data.update(overrides)

    if "cardanoCommitmentValid" in overrides:
        value = overrides["cardanoCommitmentValid"]

        data["cardanoVerification"]["cardanoCommitmentValid"] = value

        data["cardanoVerification"]["status"] = (
            "VALID" if value is True
            else "INVALID" if value is False
            else "UNAVAILABLE"
        )

    return ReceiptVerificationResult.model_validate(data)


def make_empty_report(**overrides):
    values = {
        "signatureValid": None,
        "validWhenSigned": None,
        "historicalAcceptanceValid": None,
        "trustedNow": None,
        "midnightHistoricalProofValid": None,
    }

    values.update(overrides)
    return make_report(**values)


def test_directly_authorised_valid():
    assert derive_overall_receipt_validity(
        make_envelope(),
        make_report(),
    ) is True


@pytest.mark.parametrize("current_trust", [True, False, None])
def test_current_trust_does_not_change_historical_validity(
    current_trust,
):
    assert derive_overall_receipt_validity(
        make_envelope(),
        make_report(trustedNow=current_trust),
    ) is True


@pytest.mark.parametrize(
    "field",
    [
        "signatureValid",
        "requestBindingValid",
        "validWhenSigned",
        "historicalAcceptanceValid",
        "outcomeConsistencyValid",
        "cardanoCommitmentValid",
    ],
)
@pytest.mark.parametrize("value", [False, None])
def test_each_required_check(field, value):
    assert derive_overall_receipt_validity(
        make_envelope(),
        make_report(**{field: value}),
    ) is value


def test_failure_takes_precedence_over_unavailability():
    assert derive_overall_receipt_validity(
        make_envelope(),
        make_report(
            signatureValid=False,
            requestBindingValid=None,
            cardanoCommitmentValid=None,
        ),
    ) is False


def test_confirmed_cardano_cannot_override_invalid_signature():
    assert derive_overall_receipt_validity(
        make_envelope(),
        make_report(
            signatureValid=False,
            cardanoCommitmentValid=True,
        ),
    ) is False


def test_rejected_receipt_can_be_valid():
    assert derive_overall_receipt_validity(
        make_envelope("REJECTED", ("REJECTED",)),
        make_report(),
    ) is True


@pytest.mark.parametrize("proof", [True, False, None])
def test_corroboration_requires_historical_midnight_proof(proof):
    assert derive_overall_receipt_validity(
        make_envelope(
            "CORROBORATED_NOT_AUTHORISED",
            ("CORROBORATED",),
        ),
        make_report(midnightHistoricalProofValid=proof),
    ) is proof


@pytest.mark.parametrize("proof", [True, False, None])
def test_mixed_evidence_requires_historical_midnight_proof(proof):
    assert derive_overall_receipt_validity(
        make_envelope(
            "DIRECTLY_AUTHORISED",
            ("CONFIRMED", "CORROBORATED"),
        ),
        make_report(midnightHistoricalProofValid=proof),
    ) is proof


@pytest.mark.parametrize(
    "proof,expected",
    [
        (None, True),
        (False, False),
        (True, None),
    ],
)
def test_unexpected_direct_proof_result(proof, expected):
    assert derive_overall_receipt_validity(
        make_envelope(),
        make_report(midnightHistoricalProofValid=proof),
    ) is expected


def test_unexpected_proof_success_cannot_hide_known_failure():
    assert derive_overall_receipt_validity(
        make_envelope(),
        make_report(
            midnightHistoricalProofValid=True,
            requestBindingValid=False,
        ),
    ) is False


def test_missing_required_proof_cannot_hide_known_failure():
    assert derive_overall_receipt_validity(
        make_envelope(
            "CORROBORATED_NOT_AUTHORISED",
            ("CORROBORATED",),
        ),
        make_report(
            midnightHistoricalProofValid=None,
            signatureValid=False,
        ),
    ) is False


def test_empty_unverified_receipt_can_be_valid():
    assert derive_overall_receipt_validity(
        make_envelope("UNVERIFIED", ()),
        make_empty_report(),
    ) is True


@pytest.mark.parametrize(
    "outcome",
    [
        "DIRECTLY_AUTHORISED",
        "REJECTED",
        "CORROBORATED_NOT_AUTHORISED",
    ],
)
def test_empty_evidence_not_allowed_for_other_outcomes(outcome):
    assert derive_overall_receipt_validity(
        make_envelope(outcome, ()),
        make_empty_report(),
    ) is False


@pytest.mark.parametrize(
    "field",
    [
        "requestBindingValid",
        "outcomeConsistencyValid",
        "cardanoCommitmentValid",
    ],
)
@pytest.mark.parametrize("value", [False, None])
def test_empty_receipt_still_requires_independent_checks(
    field,
    value,
):
    assert derive_overall_receipt_validity(
        make_envelope("UNVERIFIED", ()),
        make_empty_report(**{field: value}),
    ) is value


@pytest.mark.parametrize(
    "field",
    [
        "signatureValid",
        "validWhenSigned",
        "historicalAcceptanceValid",
    ],
)
@pytest.mark.parametrize(
    "value,expected",
    [(True, None), (False, False)],
)
def test_contradictory_empty_evidence_results(
    field,
    value,
    expected,
):
    assert derive_overall_receipt_validity(
        make_envelope("UNVERIFIED", ()),
        make_empty_report(**{field: value}),
    ) is expected


@pytest.mark.parametrize(
    "status",
    ["PENDING", "MISSING", "UNAVAILABLE"],
)
def test_unconfirmed_cardano_is_not_confirmed_failure(status):
    report = make_report(cardanoCommitmentValid=None)

    report = report.model_copy(
        update={
            "cardanoVerification":
                report.cardanoVerification.model_copy(
                    update={"status": status}
                ),
        }
    )

    assert derive_overall_receipt_validity(
        make_envelope(),
        report,
    ) is None


def test_uploaded_registration_claim_cannot_override_verification():
    envelope = make_envelope()

    assert envelope.cardano.status == "CONFIRMED"

    assert derive_overall_receipt_validity(
        envelope,
        make_report(cardanoCommitmentValid=None),
    ) is None


def test_original_receipt_and_report_are_not_modified():
    envelope = make_envelope()
    report = make_report()

    original_envelope = envelope.model_dump(mode="json")
    original_report = report.model_dump(mode="json")

    derive_overall_receipt_validity(envelope, report)

    assert envelope.model_dump(mode="json") == original_envelope
    assert report.model_dump(mode="json") == original_report


REQUIRED_DIRECT_FIELDS = (
    "signatureValid",
    "requestBindingValid",
    "validWhenSigned",
    "historicalAcceptanceValid",
    "outcomeConsistencyValid",
    "cardanoCommitmentValid",
)


@pytest.mark.parametrize(
    "values",
    list(product(
        (True, False, None),
        repeat=len(REQUIRED_DIRECT_FIELDS),
    )),
)
def test_exhaustive_direct_aggregation(values):
    report = make_report(
        **dict(zip(REQUIRED_DIRECT_FIELDS, values))
    )

    expected = (
        False if False in values
        else None if None in values
        else True
    )

    assert derive_overall_receipt_validity(
        make_envelope(),
        report,
    ) is expected


@pytest.mark.parametrize(
    "values",
    list(product((True, False, None), repeat=3)),
)
def test_exhaustive_empty_evidence_aggregation(values):
    fields = (
        "requestBindingValid",
        "outcomeConsistencyValid",
        "cardanoCommitmentValid",
    )

    expected = (
        False if False in values
        else None if None in values
        else True
    )

    assert derive_overall_receipt_validity(
        make_envelope("UNVERIFIED", ()),
        make_empty_report(**dict(zip(fields, values))),
    ) is expected


@pytest.mark.parametrize(
    "signature,current_trust,cardano,expected",
    [
        (True, True, True, True),
        (True, False, True, True),
        (True, None, True, True),
        (False, True, True, False),
        (None, True, True, None),
        (True, True, False, False),
        (True, True, None, None),
        (False, False, None, False),
    ],
)
def test_service_returns_authoritative_overall_validity(
    monkeypatch,
    signature,
    current_trust,
    cardano,
    expected,
):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from request_management.app.services import (
        receipt_verification_service as service_module,
    )

    for name in (
        "validate_signed_payload_contract",
        "validate_local_request_binding",
        "validate_acceptance_timestamps",
        "validate_shared_evidence_context",
        "validate_local_outcome_consistency",
    ):
        monkeypatch.setattr(
            service_module,
            name,
            lambda *args: True,
        )

    dependencies = SimpleNamespace(
        verify_receipt_request_binding=AsyncMock(return_value=True),
        verify_signature=AsyncMock(return_value=signature),
        verify_evidence_request_binding=AsyncMock(return_value=True),
        verify_historical_device_trust=AsyncMock(return_value=True),
        verify_historical_acceptance=AsyncMock(return_value=True),
        verify_outcome_consistency=AsyncMock(return_value=True),
        verify_current_device_trust=AsyncMock(return_value=current_trust),
    )

    service = service_module.ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=object(),
    )

    monkeypatch.setattr(
        service,
        "verify_cardano",
        AsyncMock(
            return_value=make_report(
                cardanoCommitmentValid=cardano
            ).cardanoVerification
        ),
    )

    envelope = make_envelope()
    original = envelope.model_dump(mode="json")

    result = asyncio.run(service.verify_receipt(envelope))

    assert result.overallReceiptValid is expected
    assert result.trustedNow is current_trust
    assert result.signatureValid is signature
    assert result.cardanoCommitmentValid is cardano
    assert envelope.model_dump(mode="json") == original


@pytest.mark.parametrize("proof", [True, False, None])
def test_service_aggregate_includes_required_midnight(
    monkeypatch,
    proof,
):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from request_management.app.services import (
        receipt_verification_service as service_module,
    )

    for name in (
        "validate_signed_payload_contract",
        "validate_local_request_binding",
        "validate_acceptance_timestamps",
        "validate_shared_evidence_context",
        "validate_local_outcome_consistency",
    ):
        monkeypatch.setattr(
            service_module,
            name,
            lambda *args: True,
        )

    dependencies = SimpleNamespace(
        verify_receipt_request_binding=AsyncMock(return_value=True),
        verify_signature=AsyncMock(return_value=True),
        verify_evidence_request_binding=AsyncMock(return_value=True),
        verify_historical_device_trust=AsyncMock(return_value=True),
        verify_historical_acceptance=AsyncMock(return_value=True),
        verify_outcome_consistency=AsyncMock(return_value=True),
        verify_current_device_trust=AsyncMock(return_value=False),
        verify_historical_midnight_proof=AsyncMock(return_value=proof),
    )

    service = service_module.ReceiptVerificationService(
        dependencies=dependencies,
        cardano_client=object(),
    )

    monkeypatch.setattr(
        service,
        "verify_cardano",
        AsyncMock(return_value=make_report().cardanoVerification),
    )

    result = asyncio.run(
        service.verify_receipt(
            make_envelope(
                "CORROBORATED_NOT_AUTHORISED",
                ("CORROBORATED",),
            )
        )
    )

    assert result.midnightHistoricalProofValid is proof
    assert result.overallReceiptValid is proof
    assert result.trustedNow is False
    assert dependencies.verify_historical_midnight_proof.await_count == 1


def test_overall_validity_response_field_is_strict():
    from pydantic import ValidationError

    for invalid in ("true", "false", 1, 0, [], {}):
        with pytest.raises(ValidationError):
            make_report(overallReceiptValid=invalid)


@pytest.mark.parametrize("value", [True, False, None])
def test_overall_validity_response_serialisation(value):
    report = make_report(overallReceiptValid=value)

    assert report.model_dump(mode="json")[
        "overallReceiptValid"
    ] is value


def test_legacy_response_defaults_to_unavailable():
    data = make_report().model_dump(mode="json")
    data.pop("overallReceiptValid")

    report = ReceiptVerificationResult.model_validate(data)

    assert report.overallReceiptValid is None
