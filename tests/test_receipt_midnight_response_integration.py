"""Historical Midnight receipt verification integration."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import app.integration_adapters as adapters

from request_management.app.models.receipt_verification import (
    ReceiptVerificationResult,
)

from request_management.app.services.receipt_verification_service import (
    ReceiptVerificationService,
    aggregate_verification_results,
)


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        ([], None),
        ([True], True),
        ([False], False),
        ([None], None),
        ([True, True], True),
        ([True, None], None),
        ([True, False], False),
        ([None, False], False),
        ([None, None], None),
        ([True, None, False], False),
    ],
)
def test_historical_midnight_aggregation(results, expected):
    assert aggregate_verification_results(results) is expected


def test_response_model_declares_historical_midnight_field():
    field = ReceiptVerificationResult.model_fields[
        "midnightHistoricalProofValid"
    ]
    assert field.default is None


@pytest.mark.parametrize("expected", [True, False, None])
def test_production_adapter_delegates_historical_proof(
    monkeypatch,
    expected,
):
    connection = object()

    dependency = object.__new__(
        adapters.IntegratedReceiptVerificationDependencies
    )

    dependency._connection = connection

    dependency._require_snapshot = Mock()

    helper = Mock(return_value=expected)

    monkeypatch.setattr(
        adapters,
        "verify_historical_midnight_evidence",
        helper,
    )

    envelope = SimpleNamespace(
        receipt=SimpleNamespace(requestId="test-request"),
    )

    evidence_data = {
        "signedPayload": {
            "decision": "CORROBORATED",
        },
    }

    evidence = SimpleNamespace(
        signedPayload=evidence_data["signedPayload"],
        model_dump=Mock(return_value=evidence_data),
    )

    result = asyncio.run(
        dependency.verify_historical_midnight_proof(
            envelope,
            evidence,
        )
    )

    assert result is expected

    dependency._require_snapshot.assert_called_once_with()

    helper.assert_called_once_with(
        request_id="test-request",
        evidence=evidence_data,
        connection=connection,
    )


@pytest.mark.parametrize("decision", ["CONFIRMED", "REJECTED"])
def test_direct_response_does_not_invoke_midnight(
    monkeypatch,
    decision,
):
    dependency = object.__new__(
        adapters.IntegratedReceiptVerificationDependencies
    )

    dependency._require_snapshot = Mock()

    helper = Mock()

    monkeypatch.setattr(
        adapters,
        "verify_historical_midnight_evidence",
        helper,
    )

    evidence = SimpleNamespace(
        signedPayload={"decision": decision},
    )

    result = asyncio.run(
        dependency.verify_historical_midnight_proof(
            SimpleNamespace(),
            evidence,
        )
    )

    assert result is None
    helper.assert_not_called()


def test_production_adapter_requires_active_snapshot(monkeypatch):
    dependency = object.__new__(
        adapters.IntegratedReceiptVerificationDependencies
    )

    dependency._require_snapshot = Mock(
        side_effect=RuntimeError("Active snapshot required"),
    )

    helper = Mock()

    monkeypatch.setattr(
        adapters,
        "verify_historical_midnight_evidence",
        helper,
    )

    with pytest.raises(RuntimeError):
        asyncio.run(
            dependency.verify_historical_midnight_proof(
                SimpleNamespace(),
                SimpleNamespace(
                    signedPayload={"decision": "CORROBORATED"},
                ),
            )
        )

    helper.assert_not_called()


@pytest.mark.parametrize("expected", [True, False, None])
def test_service_check_preserves_explicit_proof_result(expected):
    service = object.__new__(ReceiptVerificationService)

    envelope = Mock()
    envelope.model_copy.return_value = envelope

    evidence = Mock()
    evidence.model_copy.return_value = evidence

    check = AsyncMock(return_value=expected)

    result = asyncio.run(
        service._check(check, envelope, evidence)
    )

    assert result is expected
    check.assert_awaited_once()


def test_service_check_does_not_invent_success_on_exception():
    service = object.__new__(ReceiptVerificationService)

    envelope = Mock()
    envelope.model_copy.return_value = envelope

    evidence = Mock()
    evidence.model_copy.return_value = evidence

    check = AsyncMock(
        side_effect=ValueError("Historical proof unavailable"),
    )

    result = asyncio.run(
        service._check(check, envelope, evidence)
    )

    assert result is None