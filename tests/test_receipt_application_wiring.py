"""Verify authoritative P4 receipt application wiring."""

from unittest.mock import Mock

import pytest

from app import database

from app.receipt_trigger_support import (
    ReceiptTriggerAdapter,
)

from main import create_integrated_app


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "receipt_wiring.db",
    )


def test_default_receipt_adapter(isolated_database):

    application = create_integrated_app(
        policy_service=Mock(),
        corroboration_service=Mock(),
    )

    assert isinstance(
        application.state.services.receipt_service,
        ReceiptTriggerAdapter,
    )


def test_injected_cardano_client(isolated_database):

    cardano_client = Mock()

    application = create_integrated_app(
        policy_service=Mock(),
        corroboration_service=Mock(),
        cardano_client=cardano_client,
    )

    assert isinstance(
        application.state.services.receipt_service,
        ReceiptTriggerAdapter,
    )

    cardano_client.register_receipt.assert_not_called()

    cardano_client.get_receipt_by_request_id.assert_not_called()


def test_explicit_receipt_service_preserved(
    isolated_database,
):

    receipt_service = Mock()

    application = create_integrated_app(
        policy_service=Mock(),
        corroboration_service=Mock(),
        receipt_service=receipt_service,
    )

    assert (
        application.state.services.receipt_service
        is receipt_service
    )


def test_conflicting_receipt_dependencies_rejected(
    isolated_database,
):

    with pytest.raises(
        ValueError,
        match="Supply either",
    ):

        create_integrated_app(
            policy_service=Mock(),
            corroboration_service=Mock(),
            receipt_service=Mock(),
            cardano_client=Mock(),
        )
