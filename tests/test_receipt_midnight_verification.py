import sqlite3
from unittest.mock import Mock

import pytest

from app import receipt_midnight_verification as module


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA query_only = ON")
    conn.execute("BEGIN")

    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.fixture
def evidence():
    return {
        "policyDecisionId": "policy-test",
        "signedPayload": {
            "decision": "CORROBORATED",
            "requestId": "req-test",
        },
    }


@pytest.fixture
def dependencies(monkeypatch):
    exact = Mock(return_value=True)

    history = Mock(return_value={
        "signingReference": {"test": "signing"},
        "acceptanceReference": {"test": "acceptance"},
        "credentialReference": {"test": "credential"},
    })

    validator = Mock(return_value=True)

    monkeypatch.setattr(
        module, "verify_corroboration_record", exact
    )

    monkeypatch.setattr(
        module, "get_corroboration_history", history
    )

    monkeypatch.setattr(
        module, "validate_corroboration_history", validator
    )

    return exact, history, validator


def verify(connection, evidence):
    return module.verify_historical_midnight_evidence(
        request_id="req-test",
        evidence=evidence,
        connection=connection,
    )


def test_validated_original_proof(
    connection, evidence, dependencies
):
    exact, history, validator = dependencies

    assert verify(connection, evidence) is True

    exact.assert_called_once_with(
        request_id="req-test",
        evidence=evidence,
        connection=connection,
    )

    history.assert_called_once_with(
        policy_decision_id="policy-test",
        connection=connection,
    )

    validator.assert_called_once_with(
        policy_decision_id="policy-test",
        signing_reference={"test": "signing"},
        acceptance_reference={"test": "acceptance"},
        credential_reference={"test": "credential"},
        connection=connection,
    )


@pytest.mark.parametrize("result", [False, None])
def test_exact_match_required(
    connection, evidence, dependencies, result
):
    exact, history, validator = dependencies
    exact.return_value = result

    assert verify(connection, evidence) is result

    history.assert_not_called()
    validator.assert_not_called()


@pytest.mark.parametrize("references", [
    None,
    {},
    {
        "signingReference": {},
        "acceptanceReference": {},
        "credentialReference": None,
    },
])
def test_missing_historical_references(
    connection, evidence, dependencies, references
):
    _, history, validator = dependencies
    history.return_value = references

    assert verify(connection, evidence) is None

    validator.assert_not_called()


@pytest.mark.parametrize("result", [False, None, 1])
def test_only_explicit_true_establishes_proof(
    connection, evidence, dependencies, result
):
    _, _, validator = dependencies
    validator.return_value = result

    assert verify(connection, evidence) is None


@pytest.mark.parametrize("error", [
    ValueError("Invalid historical proof"),
    sqlite3.OperationalError("Unavailable history"),
    KeyError("missing reference"),
    TypeError("Malformed reference"),
])
def test_validation_error_never_reports_success(
    connection, evidence, dependencies, error
):
    _, _, validator = dependencies
    validator.side_effect = error

    assert verify(connection, evidence) is None


def test_direct_evidence_not_verified_as_midnight(
    connection, evidence, dependencies
):
    exact, history, validator = dependencies

    evidence["signedPayload"]["decision"] = "CONFIRMED"

    assert verify(connection, evidence) is None

    exact.assert_not_called()
    history.assert_not_called()
    validator.assert_not_called()


def test_wrong_request_binding(
    connection, evidence, dependencies
):
    evidence["signedPayload"]["requestId"] = "different"

    assert verify(connection, evidence) is False

    dependencies[0].assert_not_called()


@pytest.mark.parametrize("identifier", [None, "", " ", 123])
def test_invalid_policy_identifier(
    connection, evidence, dependencies, identifier
):
    evidence["policyDecisionId"] = identifier

    assert verify(connection, evidence) is False

    dependencies[0].assert_not_called()


@pytest.mark.parametrize("value", [
    None,
    [],
    {},
    {"signedPayload": None},
])
def test_malformed_evidence(
    connection, dependencies, value
):
    assert verify(connection, value) is False

    dependencies[0].assert_not_called()


def test_uploaded_proof_status_not_trusted(
    connection, evidence, dependencies
):
    evidence["proofStatus"] = "VERIFIED"
    evidence["verificationMode"] = "REAL_MIDNIGHT"

    dependencies[1].return_value = None

    assert verify(connection, evidence) is None


def test_transaction_remains_caller_owned(
    connection, evidence, dependencies
):
    assert verify(connection, evidence) is True
    assert connection.in_transaction

    assert connection.execute(
        "PRAGMA query_only"
    ).fetchone()[0] == 1

    assert connection.total_changes == 0


def test_requires_active_transaction(evidence):
    conn = sqlite3.connect(":memory:")

    try:
        with pytest.raises(
            RuntimeError,
            match="Active verification transaction",
        ):
            verify(conn, evidence)
    finally:
        conn.close()