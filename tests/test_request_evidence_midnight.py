"""Request Details genuine Midnight presentation regression."""

import sqlite3

import pytest

from app import receipt_midnight_verification as midnight
from app.request_evidence_service import (
    evaluate_corroboration_proofs,
)


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA query_only = ON")
    conn.execute("BEGIN")

    try:
        yield conn
    finally:
        conn.close()


def evidence(identifier):
    return {
        "signedPayload": {
            "requestId": "req_test",
            "decision": "CORROBORATED",
        },
        "signature": "test-signature",
        "receivedAt": "2026-12-10T12:00:00Z",
        "acceptedAt": "2026-12-10T12:00:01Z",
        "policyDecisionId": identifier,
        "verified": True,
        "eligible": True,
    }


@pytest.mark.parametrize(
    "values,expected",
    [
        ([True], ("VERIFIED", "REAL_MIDNIGHT")),
        ([True, True], ("VERIFIED", "REAL_MIDNIGHT")),
        ([True, None], ("UNAVAILABLE", None)),
        ([None, None], ("UNAVAILABLE", None)),
        ([False], ("FAILED", None)),
        ([True, False], ("FAILED", None)),
        ([None, False], ("FAILED", None)),
        ([], ("UNAVAILABLE", None)),
    ],
)
def test_historical_proof_aggregation(
    monkeypatch,
    connection,
    values,
    expected,
):
    records = [
        evidence(f"decision_{index}")
        for index in range(len(values))
    ]

    responses = iter(values)
    calls = []

    def verify(**kwargs):
        assert kwargs["request_id"] == "req_test"
        assert kwargs["connection"] is connection
        assert connection.in_transaction

        assert set(kwargs["evidence"]) == {
            "signedPayload",
            "signature",
            "receivedAt",
            "acceptedAt",
            "policyDecisionId",
        }

        calls.append(kwargs["evidence"]["policyDecisionId"])
        return next(responses)

    monkeypatch.setattr(
        midnight,
        "verify_historical_midnight_evidence",
        verify,
    )

    result = evaluate_corroboration_proofs(
        request_id="req_test",
        corroborations=records,
        connection=connection,
    )

    assert result == expected
    assert calls == [
        record["policyDecisionId"]
        for record in records
    ]

    assert connection.total_changes == 0


def test_verifier_exception_is_unavailable(
    monkeypatch,
    connection,
):
    def unavailable(**kwargs):
        raise RuntimeError("Historical verifier unavailable")

    monkeypatch.setattr(
        midnight,
        "verify_historical_midnight_evidence",
        unavailable,
    )

    assert evaluate_corroboration_proofs(
        request_id="req_test",
        corroborations=[evidence("decision_test")],
        connection=connection,
    ) == ("UNAVAILABLE", None)


def test_missing_portable_evidence_is_not_verified(
    monkeypatch,
    connection,
):
    def forbidden(**kwargs):
        pytest.fail("Incomplete evidence reached verifier")

    monkeypatch.setattr(
        midnight,
        "verify_historical_midnight_evidence",
        forbidden,
    )

    assert evaluate_corroboration_proofs(
        request_id="req_test",
        corroborations=[{"verified": True}],
        connection=connection,
    ) == ("UNAVAILABLE", None)


def test_active_transaction_required():
    with sqlite3.connect(":memory:") as conn:
        with pytest.raises(RuntimeError):
            evaluate_corroboration_proofs(
                request_id="req_test",
                corroborations=[evidence("decision_test")],
                connection=conn,
            )
