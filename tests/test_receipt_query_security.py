"""Receipt evidence and pagination security contracts."""

import sqlite3
from types import SimpleNamespace

import pytest

from app import receipt_query_service as service


@pytest.mark.parametrize(
    "limit,offset",
    [
        (0, 0),
        (-1, 0),
        (21, 0),
        (1000, 0),
        (True, 0),
        (1.5, 0),
        ("20", 0),
        (20, -1),
        (20, True),
        (20, 1000001),
        (20, "0"),
        (None, 0),
    ],
)
def test_invalid_pagination_rejected(limit, offset):
    with pytest.raises(ValueError):
        service.validate_history_page(limit, offset)


@pytest.mark.parametrize(
    "limit,offset",
    [(1, 0), (20, 0), (20, 20), (20, 1000000)],
)
def test_valid_pagination(limit, offset):
    service.validate_history_page(limit, offset)


def test_invalid_page_refused_before_database_access():
    def forbidden():
        pytest.fail("Unexpected database access")

    with pytest.raises(ValueError):
        service.list_owned_receipts(
            identity=object(),
            dependencies=SimpleNamespace(
                query_dependencies=SimpleNamespace(
                    connection_factory=forbidden
                )
            ),
            limit=1000,
        )


@pytest.mark.parametrize("result", [False, None, 0, 1, "true"])
def test_evidence_must_be_explicitly_valid(
    monkeypatch, result
):
    monkeypatch.setattr(
        service,
        "verify_finalised_receipt",
        lambda **kwargs: result,
    )

    with pytest.raises(service.ReceiptUnavailableError):
        service.require_persisted_evidence(
            {"receipt": {}},
            object(),
        )


def test_evidence_verifier_receives_same_transaction(
    monkeypatch,
):
    connection = sqlite3.connect(":memory:")

    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("BEGIN")

        receipt = {"receiptId": "test"}

        def verify(**kwargs):
            assert kwargs["connection"] is connection
            assert connection.in_transaction
            assert connection.execute(
                "PRAGMA query_only"
            ).fetchone()[0] == 1
            assert kwargs["receipt"] is receipt
            assert (
                kwargs["finalisation_provider"]
                is service.get_finalisation_record
            )
            assert (
                kwargs["sender_decision_provider"]
                is service.receipt_sender_provider
            )
            return True

        monkeypatch.setattr(
            service, "verify_finalised_receipt", verify
        )

        service.require_persisted_evidence(
            {"receipt": receipt},
            connection,
        )

        assert connection.in_transaction

    finally:
        connection.rollback()
        connection.close()


def test_missing_envelope_does_not_invent_evidence(
    monkeypatch,
):
    def forbidden(**kwargs):
        pytest.fail("Unexpected evidence verification")

    monkeypatch.setattr(
        service, "verify_finalised_receipt", forbidden
    )

    service.require_persisted_evidence(None, object())


def test_non_account_identity_denied_before_membership(
    monkeypatch,
):
    def forbidden(**kwargs):
        pytest.fail("Unexpected membership lookup")

    monkeypatch.setattr(
        service, "is_active_member", forbidden
    )

    with pytest.raises(service.ReceiptAccessError):
        service.require_receipt_account(
            object(),
            object(),
            object(),
        )


def test_query_transaction_is_read_only(tmp_path):
    path = tmp_path / "receipt-security.sqlite"

    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE protected (value TEXT)"
        )

    def factory():
        return sqlite3.connect(path)

    dependencies = SimpleNamespace(
        connection_factory=factory
    )

    with service.query_transaction(
        dependencies
    ) as connection:
        assert connection.in_transaction

        with pytest.raises(sqlite3.OperationalError):
            connection.execute(
                "INSERT INTO protected VALUES ('invalid')"
            )

    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM protected"
        ).fetchone()[0] == 0
