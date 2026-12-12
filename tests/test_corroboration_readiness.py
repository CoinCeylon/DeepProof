"""Readiness interface contract and delegation tests."""

from unittest.mock import Mock

import pytest

from policy.services.proof_generation import (
    ProofGenerationError,
    ProofGenerationService,
)


@pytest.fixture
def readiness_service():
    service = object.__new__(ProofGenerationService)
    service._snapshot = Mock(
        return_value=(object(), object(), None)
    )
    service._engine = Mock()
    service._store = Mock()
    return service


@pytest.fixture
def readiness_args():
    return {
        "authenticated_user_id": "test-user",
        "authenticated_device_id": "test-device",
        "request_id": "test-request",
        "response": "SUPPORTS_REQUEST",
        "session_validator": Mock(return_value=True),
    }


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_readiness_delegates_without_loading_witness(
    readiness_service,
    readiness_args,
    response,
):
    readiness_args["response"] = response

    assert readiness_service.check_readiness(
        **readiness_args
    ) is True

    readiness_service._snapshot.assert_called_once_with(
        **readiness_args,
        load_witness=False,
    )

    assert readiness_service._engine.mock_calls == []
    assert readiness_service._store.mock_calls == []


@pytest.mark.parametrize(
    "response",
    [None, "", "CONFIRM", "REJECT", "INVALID", 123],
)
def test_invalid_response_refused(
    readiness_service,
    readiness_args,
    response,
):
    readiness_args["response"] = response

    with pytest.raises(
        ProofGenerationError,
        match="INVALID_RESPONSE",
    ):
        readiness_service.check_readiness(**readiness_args)

    readiness_service._snapshot.assert_not_called()


@pytest.mark.parametrize(
    "field",
    [
        "authenticated_user_id",
        "authenticated_device_id",
        "request_id",
    ],
)
@pytest.mark.parametrize(
    "value",
    [None, "", "   ", 123],
)
def test_invalid_identity_refused(
    readiness_service,
    readiness_args,
    field,
    value,
):
    readiness_args[field] = value

    with pytest.raises(
        ProofGenerationError,
        match="INVALID_IDENTITY",
    ):
        readiness_service.check_readiness(**readiness_args)

    readiness_service._snapshot.assert_not_called()


@pytest.mark.parametrize(
    "validator",
    [None, False, True, "validator", 123],
)
def test_missing_session_validator_refused(
    readiness_service,
    readiness_args,
    validator,
):
    readiness_args["session_validator"] = validator

    with pytest.raises(
        ProofGenerationError,
        match="ACCESS_DENIED",
    ):
        readiness_service.check_readiness(**readiness_args)

    readiness_service._snapshot.assert_not_called()


@pytest.mark.parametrize(
    "reason",
    [
        "CORROBORATION_INELIGIBLE",
        "ACCESS_DENIED",
        "CREDENTIAL_MISSING",
        "REQUEST_EXPIRED",
        "REQUEST_CANCELLED",
        "DEVICE_UNTRUSTED",
        "DECISION_ALREADY_ACCEPTED",
    ],
)
def test_authoritative_refusal_is_not_swallowed(
    readiness_service,
    readiness_args,
    reason,
):
    readiness_service._snapshot.side_effect = (
        ProofGenerationError(reason)
    )

    with pytest.raises(
        ProofGenerationError,
        match=reason,
    ):
        readiness_service.check_readiness(**readiness_args)

    assert readiness_service._engine.mock_calls == []
    assert readiness_service._store.mock_calls == []


def test_unexpected_dependency_failure_is_not_success(
    readiness_service,
    readiness_args,
):
    readiness_service._snapshot.side_effect = (
        RuntimeError("dependency unavailable")
    )

    with pytest.raises(
        RuntimeError,
        match="dependency unavailable",
    ):
        readiness_service.check_readiness(**readiness_args)

    assert readiness_service._engine.mock_calls == []
    assert readiness_service._store.mock_calls == []
