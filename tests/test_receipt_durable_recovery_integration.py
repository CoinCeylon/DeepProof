from copy import deepcopy
from contextlib import closing

import pytest

from app import database
from app.integrated_database import (
    initialize_integrated_database,
)
from app.cardano_client import (
    CardanoUnavailableError,
    CardanoConflictError,
)
from app.receipt_service import ReceiptService
from decisions.finalisation_store import (
    get_finalisation_record,
)
from decisions.durable_receipt_recovery import (
    DurableReceiptTrigger,
    AuthoritativeReceiptRecoverySource,
)
from shared.receipt_commitment import (
    compute_receipt_commitment,
)
from legacy_receipt_fixtures import (
    REQUEST_ID,
    make_finalisation,
)


class SimulatedCardano:

    def __init__(self):
        self.persisted = None
        self.registration_calls = 0
        self.lookup_calls = 0
        self.confirm = False
        self.failure = None

    def lookup(self, request_id):
        assert request_id == REQUEST_ID
        self.lookup_calls += 1
        return deepcopy(self.persisted)

    def register(self, receipt):
        self.registration_calls += 1

        if self.failure is not None:
            raise self.failure

        if self.persisted is None:
            salt = "ab" * 32

            self.persisted = {
                "receipt": deepcopy(receipt),
                "salt": salt,
                "cardano": {
                    "network": "preprod",
                    "metadataLabel": 2026,
                    "commitment": compute_receipt_commitment(
                        receipt,
                        salt,
                    ),
                    "txHash": "c" * 64,
                    "status": "PENDING",
                },
            }
        else:
            assert self.persisted["receipt"] == receipt

        if self.confirm:
            self.persisted["cardano"]["status"] = "CONFIRMED"

        return deepcopy(self.persisted)


@pytest.fixture
def recovery_environment(tmp_path, monkeypatch):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / 'receipt_recovery.db',
    )

    initialize_integrated_database()

    finalisation = make_finalisation()

    with database.transaction() as connection:
        connection.execute(
            """
            INSERT INTO finalisations
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                REQUEST_ID,
                finalisation["requestHash"],
                finalisation["outcome"],
                finalisation["reasonCode"],
                finalisation["policyVersion"],
                1,
                finalisation["finalisedAt"],
            ),
        )

    cardano = SimulatedCardano()

    service = ReceiptService(
        connection_factory=database.get_connection,
        finalisation_provider=get_finalisation_record,
        sender_decision_provider=lambda request_id, connection: None,
        corroboration_provider=lambda request_id, connection: [],
        registration_provider=cardano.register,
        receipt_lookup_provider=cardano.lookup,
    )

    trigger = DurableReceiptTrigger(service)
    source = AuthoritativeReceiptRecoverySource()

    return cardano, trigger, source


def recovery_record():

    with closing(database.get_connection()) as connection:
        row = connection.execute(
            """
            SELECT state, status, attempts
            FROM receipt_recovery
            WHERE request_id = ?
            """,
            (REQUEST_ID,),
        ).fetchone()

        return dict(row) if row is not None else None


def test_pending_receipt_recovers_to_confirmed(
    recovery_environment,
):

    cardano, trigger, source = recovery_environment

    assert source.get_pending_receipt_request_ids() == [
        REQUEST_ID
    ]

    first = trigger.create_receipt_for_request(REQUEST_ID)

    assert first["cardano"]["status"] == "PENDING"
    assert recovery_record()["state"] == "RETRY"
    assert recovery_record()["attempts"] == 1

    cardano.confirm = True

    second = trigger.create_receipt_for_request(REQUEST_ID)

    assert second["cardano"]["status"] == "CONFIRMED"
    assert recovery_record()["state"] == "COMPLETE"
    assert recovery_record()["attempts"] == 2
    assert source.get_pending_receipt_request_ids() == []


def test_recovery_preserves_receipt_identity(
    recovery_environment,
):

    cardano, trigger, source = recovery_environment

    first = trigger.create_receipt_for_request(REQUEST_ID)

    cardano.confirm = True

    second = trigger.create_receipt_for_request(REQUEST_ID)

    assert first["receipt"] == second["receipt"]
    assert first["salt"] == second["salt"]

    assert (
        first["cardano"]["commitment"]
        == second["cardano"]["commitment"]
    )

    assert (
        first["cardano"]["txHash"]
        == second["cardano"]["txHash"]
    )

    assert cardano.registration_calls == 2


def test_completed_recovery_prevents_duplicate_processing(
    recovery_environment,
):

    cardano, trigger, source = recovery_environment

    cardano.confirm = True

    trigger.create_receipt_for_request(REQUEST_ID)

    calls_before = cardano.registration_calls
    lookups_before = cardano.lookup_calls

    with pytest.raises(Exception):
        trigger.create_receipt_for_request(REQUEST_ID)

    assert cardano.registration_calls == calls_before
    assert cardano.lookup_calls == lookups_before
    assert recovery_record()["state"] == "COMPLETE"


def test_retryable_failure_can_recover(
    recovery_environment,
):

    cardano, trigger, source = recovery_environment

    cardano.failure = CardanoUnavailableError(
        "Temporary service failure",
        retryable=True,
    )

    with pytest.raises(CardanoUnavailableError):
        trigger.create_receipt_for_request(REQUEST_ID)

    assert recovery_record()["state"] == "RETRY"

    assert source.get_pending_receipt_request_ids() == [
        REQUEST_ID
    ]

    cardano.failure = None
    cardano.confirm = True

    result = trigger.create_receipt_for_request(REQUEST_ID)

    assert result["cardano"]["status"] == "CONFIRMED"
    assert recovery_record()["state"] == "COMPLETE"


def test_conflict_blocks_further_recovery(
    recovery_environment,
):

    cardano, trigger, source = recovery_environment

    cardano.failure = CardanoConflictError(
        "Receipt conflict"
    )

    with pytest.raises(CardanoConflictError):
        trigger.create_receipt_for_request(REQUEST_ID)

    assert recovery_record()["state"] == "BLOCKED"
    assert source.get_pending_receipt_request_ids() == []

    calls_before = cardano.registration_calls

    with pytest.raises(Exception):
        trigger.create_receipt_for_request(REQUEST_ID)

    assert cardano.registration_calls == calls_before


def test_interrupted_claim_suppresses_registration(
    recovery_environment,
):

    cardano, trigger, source = recovery_environment

    with database.transaction() as connection:
        connection.execute(
            """
            INSERT INTO receipt_recovery
                (request_id, state, status)
            VALUES (?, 'IN_PROGRESS', 'IN_PROGRESS')
            """,
            (REQUEST_ID,),
        )

    assert source.get_pending_receipt_request_ids() == []

    with pytest.raises(Exception):
        trigger.create_receipt_for_request(REQUEST_ID)

    assert cardano.registration_calls == 0
    assert cardano.lookup_calls == 0
    assert recovery_record()["state"] == "IN_PROGRESS"

# 77.13C: Authoritative receipt recovery protection

from unittest.mock import Mock


def test_7713_authoritative_factory_wires_request_repository():
    from decisions.receipt_integration_adapter import (
        create_authoritative_receipt_service,
    )
    from request_management.app.repositories.request_repository import (
        get_request,
    )

    service = create_authoritative_receipt_service(
        cardano_client=Mock(),
    )

    assert service.request_status_provider is get_request


@pytest.mark.parametrize(
    "status",
    ["cancelled", "created", "delivered"],
)
def test_7713_recovery_refuses_nonfinal_request(
    recovery_environment,
    status,
):
    from app.receipt_service import ReceiptOrchestrationError
    from app.cardano_client import CardanoResponseError

    cardano, _, source = recovery_environment

    def request_provider(request_id, connection):
        assert connection.in_transaction

        return {
            "requestId": request_id,
            "status": status,
        }

    service = ReceiptService(
        connection_factory=database.get_connection,
        finalisation_provider=get_finalisation_record,
        sender_decision_provider=Mock(),
        corroboration_provider=Mock(),
        registration_provider=cardano.register,
        receipt_lookup_provider=cardano.lookup,
        request_status_provider=request_provider,
    )

    trigger = DurableReceiptTrigger(service)

    with pytest.raises(ReceiptOrchestrationError):
        trigger.create_receipt_for_request(REQUEST_ID)

    assert cardano.registration_calls == 0
    assert cardano.lookup_calls == 0

    record = recovery_record()

    assert record["state"] == "BLOCKED"
    assert record["attempts"] == 1
    assert REQUEST_ID not in source.get_pending_receipt_request_ids()

    with pytest.raises(CardanoResponseError):
        trigger.create_receipt_for_request(REQUEST_ID)

    assert recovery_record()["attempts"] == 1
    assert cardano.registration_calls == 0


def test_7713_recovery_allows_consistent_expired_request(
    recovery_environment,
):
    cardano, _, source = recovery_environment

    def request_provider(request_id, connection):
        assert connection.in_transaction

        finalisation = get_finalisation_record(
            request_id,
            connection=connection,
        )

        return {
            "requestId": request_id,
            "status": "expired",
            "requestHash": finalisation["requestHash"],
            "policyVersion": finalisation["policyVersion"],
        }

    service = ReceiptService(
        connection_factory=database.get_connection,
        finalisation_provider=get_finalisation_record,
        sender_decision_provider=lambda request_id, connection: None,
        corroboration_provider=lambda request_id, connection: [],
        registration_provider=cardano.register,
        receipt_lookup_provider=cardano.lookup,
        request_status_provider=request_provider,
    )

    trigger = DurableReceiptTrigger(service)

    first = trigger.create_receipt_for_request(REQUEST_ID)

    assert first["cardano"]["status"] == "PENDING"
    assert recovery_record()["state"] == "RETRY"

    cardano.confirm = True

    second = trigger.create_receipt_for_request(REQUEST_ID)

    assert second["cardano"]["status"] == "CONFIRMED"
    assert recovery_record()["state"] == "COMPLETE"
    assert recovery_record()["attempts"] == 2

    assert first["receipt"] == second["receipt"]
    assert first["salt"] == second["salt"]

    assert (
        first["cardano"]["commitment"]
        == second["cardano"]["commitment"]
    )

    assert (
        first["cardano"]["txHash"]
        == second["cardano"]["txHash"]
    )

    assert REQUEST_ID not in source.get_pending_receipt_request_ids()
