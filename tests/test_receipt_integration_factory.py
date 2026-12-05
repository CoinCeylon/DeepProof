
"""Tests for Person 4 receipt dependency composition."""

import sqlite3

from copy import deepcopy

import pytest

from app.integration_adapters import (
    create_receipt_service,
)

from app.receipt_service import ReceiptService

from app.database import get_connection

from app.corroboration_store import (
    get_verified_corroborations,
)

from shared.receipt_commitment import (
    compute_receipt_commitment,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)


class FakeCardanoClient:
    def __init__(self):
        self.lookups = []
        self.registrations = []

    def get_receipt_by_request_id(self, request_id):
        self.lookups.append(request_id)
        return None

    def register_receipt(self, receipt):
        self.registrations.append(
            deepcopy(receipt)
        )

        salt = "ab" * 32

        return {
            "receipt": deepcopy(receipt),
            "salt": salt,
            "cardano": {
                "network": "preprod",
                "metadataLabel": 2026,
                "commitment": compute_receipt_commitment(
                    receipt,
                    salt,
                ),
                "txHash": None,
                "status": "PENDING",
            },
        }


def finalisation_provider(
    request_id,
    connection=None,
):
    assert connection.in_transaction

    return {
        "requestId": request_id,
        "requestHash": "a" * 64,
        "outcome": "UNVERIFIED",
        "reasonCode": "NO_CORROBORATION",
        "policyVersion": 1,
        "isFinal": True,
        "finalisedAt": "2026-11-26T12:10:00Z",
    }


def sender_decision_provider(
    request_id,
    connection=None,
):
    assert connection.in_transaction
    return None


def corroboration_provider(
    request_id,
    connection=None,
):
    assert connection.in_transaction
    return []


def connection_factory():
    return sqlite3.connect(":memory:")


def make_service(**overrides):
    arguments = {
        "finalisation_provider": finalisation_provider,
        "sender_decision_provider": sender_decision_provider,
        "corroboration_provider": corroboration_provider,
        "connection_factory": connection_factory,
        "cardano_client": FakeCardanoClient(),
    }

    arguments.update(overrides)

    return create_receipt_service(**arguments)


def test_factory_creates_receipt_service():
    service = make_service()

    assert isinstance(service, ReceiptService)


def test_factory_default_database_connection():
    service = make_service(
        connection_factory=None,
    )

    assert service.connection_factory is get_connection


def test_factory_default_corroboration_provider():
    service = make_service(
        corroboration_provider=None,
    )

    assert (
        service.corroboration_provider
        is get_verified_corroborations
    )


def test_factory_preserves_authoritative_providers():
    service = make_service()

    assert (
        service.finalisation_provider
        is finalisation_provider
    )

    assert (
        service.sender_decision_provider
        is sender_decision_provider
    )


def test_factory_wires_cardano_client():
    client = FakeCardanoClient()

    service = make_service(
        cardano_client=client,
    )

    assert (
        service.registration_provider
        == client.register_receipt
    )

    assert (
        service.receipt_lookup_provider
        == client.get_receipt_by_request_id
    )


def test_factory_receipt_workflow():
    client = FakeCardanoClient()

    service = make_service(
        cardano_client=client,
    )

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert client.lookups == [REQUEST_ID]
    assert len(client.registrations) == 1

    assert result["receipt"]["requestId"] == REQUEST_ID
    assert result["receipt"]["outcome"] == "UNVERIFIED"
    assert result["receipt"]["evidence"] == []

    assert result["cardano"]["status"] == "PENDING"


@pytest.mark.parametrize(
    "dependency",
    [
        "finalisation_provider",
        "sender_decision_provider",
        "corroboration_provider",
        "connection_factory",
        "cardano_client",
    ],
)
def test_factory_rejects_invalid_dependency(dependency):
    with pytest.raises(TypeError):
        make_service(
            **{dependency: "invalid"}
        )


def test_factory_network_calls_after_database_close():
    connections = []

    def tracked_connection():
        connection = sqlite3.connect(":memory:")
        connections.append(connection)
        return connection

    class CheckedCardanoClient(FakeCardanoClient):
        def assert_connection_closed(self):
            with pytest.raises(sqlite3.ProgrammingError):
                connections[-1].execute("SELECT 1")

        def get_receipt_by_request_id(self, request_id):
            self.assert_connection_closed()

            return super().get_receipt_by_request_id(
                request_id
            )

        def register_receipt(self, receipt):
            self.assert_connection_closed()

            return super().register_receipt(receipt)

    service = make_service(
        connection_factory=tracked_connection,
        cardano_client=CheckedCardanoClient(),
    )

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert result["cardano"]["status"] == "PENDING"
    assert len(connections) == 1
