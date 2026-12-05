
import sqlite3
import base64

from copy import deepcopy

import pytest

from app.receipt_service import (
    ReceiptService,
    ReceiptConstructionError,
    ReceiptOrchestrationError,
    derive_receipt_id,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

OTHER_REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440099"
)

REQUEST_HASH = "a" * 64

FINALISED_AT = "2026-11-26T12:10:00Z"


@pytest.fixture
def finalisation():
    return {
        "requestId": REQUEST_ID,
        "requestHash": REQUEST_HASH,
        "outcome": "UNVERIFIED",
        "reasonCode": "NO_CORROBORATION",
        "policyVersion": 1,
        "isFinal": True,
        "finalisedAt": FINALISED_AT,
    }


def make_corroboration(
    member_id="member_perera_dilini",
    response="SUPPORTS_REQUEST",
):
    return {
        "signedPayload": {
            "version": 1,
            "requestId": REQUEST_ID,
            "requestHash": REQUEST_HASH,
            "requesterId": "alex",
            "expectedSenderId": "mum",
            "corroboratorId": member_id,
            "deviceId": "device_dilini_01",
            "decision": "CORROBORATED",
            "response": response,
            "challengeId": (
                "ch_550e8400-e29b-41d4-a716-446655440002"
            ),
            "challengeCommitment": "b" * 64,
            "policyVersion": 1,
            "expiresAt": FINALISED_AT,
            "signedAt": "2026-11-26T12:05:00Z",
        },
        "signature": base64.b64encode(
            bytes(64)
        ).decode("ascii"),
        "receivedAt": "2026-11-26T12:05:01Z",
        "acceptedAt": "2026-11-26T12:05:02Z",
        "policyDecisionId": f"policy_{member_id}",
        "verified": True,
        "eligible": True,
    }


def make_direct_decision():
    record = make_corroboration()

    payload = record["signedPayload"]

    del payload["corroboratorId"]
    del payload["response"]

    payload["decision"] = "CONFIRMED"
    payload["deviceId"] = "device_mum_01"

    record["policyDecisionId"] = "policy_direct"

    del record["verified"]
    del record["eligible"]

    return record


@pytest.fixture
def harness(finalisation):
    state = {
        "finalisation": finalisation,
        "direct": None,
        "corroborations": [],
        "connections": [],
        "reads": [],
        "registrations": [],
        "registration_error": None,
        "registration_response": None,
    }

    def connection_factory():
        connection = sqlite3.connect(":memory:")

        state["connections"].append(connection)

        return connection

    def read_record(name, request_id, connection):
        assert request_id == REQUEST_ID
        assert connection.in_transaction

        state["reads"].append(
            (name, connection)
        )

        return deepcopy(state[name])

    def finalisation_provider(
        request_id,
        connection=None,
    ):
        return read_record(
            "finalisation",
            request_id,
            connection,
        )

    def sender_decision_provider(
        request_id,
        connection=None,
    ):
        return read_record(
            "direct",
            request_id,
            connection,
        )

    def corroboration_provider(
        request_id,
        connection=None,
    ):
        return read_record(
            "corroborations",
            request_id,
            connection,
        )

    def registration_provider(receipt):
        # Registration must happen after closing the
        # authoritative database connection.
        connection = state["connections"][-1]

        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")

        state["registrations"].append(
            deepcopy(receipt)
        )

        if state["registration_error"] is not None:
            raise state["registration_error"]

        if state["registration_response"] is not None:
            return state["registration_response"]

        return {
            "receipt": deepcopy(receipt),
            "cardano": {
                "status": "PENDING",
            },
        }

    service = ReceiptService(
        connection_factory=connection_factory,
        finalisation_provider=finalisation_provider,
        sender_decision_provider=sender_decision_provider,
        corroboration_provider=corroboration_provider,
        registration_provider=registration_provider,
    )

    return service, state


def test_stable_receipt_id():
    assert (
        derive_receipt_id(REQUEST_ID)
        == derive_receipt_id(REQUEST_ID)
    )


def test_distinct_request_receipt_ids():
    assert (
        derive_receipt_id(REQUEST_ID)
        != derive_receipt_id(OTHER_REQUEST_ID)
    )


def test_derived_receipt_id_format():
    receipt_id = derive_receipt_id(REQUEST_ID)

    assert receipt_id.startswith("rcpt_")
    assert len(receipt_id) == 41


def test_invalid_request_id():
    with pytest.raises(ReceiptConstructionError):
        derive_receipt_id("invalid")


def test_create_empty_unverified_receipt(harness):
    service, state = harness

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert result["receipt"]["evidence"] == []
    assert result["receipt"]["outcome"] == "UNVERIFIED"
    assert len(state["registrations"]) == 1


def test_preserve_finalisation_timestamp(harness):
    service, state = harness

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert (
        result["receipt"]["createdAt"]
        == FINALISED_AT
    )


def test_all_reads_share_same_connection(harness):
    service, state = harness

    service.create_receipt_for_request(REQUEST_ID)

    assert [
        name for name, _ in state["reads"]
    ] == [
        "finalisation",
        "direct",
        "corroborations",
    ]

    connection = state["connections"][0]

    assert all(
        conn is connection
        for _, conn in state["reads"]
    )


def test_registration_after_connection_closed(harness):
    service, state = harness

    service.create_receipt_for_request(REQUEST_ID)

    with pytest.raises(sqlite3.ProgrammingError):
        state["connections"][0].execute("SELECT 1")


def test_repeated_generation_preserves_receipt(harness):
    service, state = harness

    first = service.create_receipt_for_request(
        REQUEST_ID
    )

    second = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert first["receipt"] == second["receipt"]

    assert (
        state["registrations"][0]
        == state["registrations"][1]
    )


def test_missing_finalisation(harness):
    service, state = harness

    state["finalisation"] = None

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)

    assert state["registrations"] == []


def test_nonfinal_request(harness):
    service, state = harness

    state["finalisation"]["isFinal"] = False

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)

    assert state["registrations"] == []


def test_invalid_finalisation_type(harness):
    service, state = harness

    state["finalisation"] = []

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)


def test_incomplete_finalisation(harness):
    service, state = harness

    del state["finalisation"]["finalisedAt"]

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)


def test_finalisation_request_mismatch(harness):
    service, state = harness

    state["finalisation"]["requestId"] = OTHER_REQUEST_ID

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)

    assert state["registrations"] == []


def test_invalid_sender_evidence_type(harness):
    service, state = harness

    state["direct"] = []

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)


def test_invalid_corroboration_collection(harness):
    service, state = harness

    state["corroborations"] = None

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)


def test_invalid_corroboration_record(harness):
    service, state = harness

    state["corroborations"] = ["invalid"]

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)


@pytest.mark.parametrize(
    "flag",
    ["verified", "eligible"],
)
def test_reject_unaccepted_corroboration(harness, flag):
    service, state = harness

    record = make_corroboration()

    record[flag] = False

    state["corroborations"] = [record]

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)

    assert state["registrations"] == []


def test_preserve_accepted_corroborations(harness):
    service, state = harness

    state["finalisation"]["reasonCode"] = (
        "THRESHOLD_NOT_MET"
    )

    state["corroborations"] = [
        make_corroboration()
    ]

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    evidence = result["receipt"]["evidence"]

    assert len(evidence) == 1

    assert (
        evidence[0]["signedPayload"]
        == state["corroborations"][0]["signedPayload"]
    )

    assert "verified" not in evidence[0]
    assert "eligible" not in evidence[0]


def test_preserve_direct_and_corroboration(harness):
    service, state = harness

    state["finalisation"]["outcome"] = (
        "DIRECTLY_AUTHORISED"
    )

    state["finalisation"]["reasonCode"] = (
        "SENDER_CONFIRMED"
    )

    state["direct"] = make_direct_decision()

    state["corroborations"] = [
        make_corroboration()
    ]

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    evidence = result["receipt"]["evidence"]

    assert len(evidence) == 2

    assert (
        evidence[0]["signedPayload"]["decision"]
        == "CONFIRMED"
    )

    assert (
        evidence[1]["signedPayload"]["decision"]
        == "CORROBORATED"
    )


def test_preserve_conflicting_evidence(harness):
    service, state = harness

    state["finalisation"]["reasonCode"] = (
        "CORROBORATION_CONFLICT"
    )

    state["corroborations"] = [
        make_corroboration(),
        make_corroboration(
            member_id="member_perera_kamal",
            response="RAISES_CONCERN",
        ),
    ]

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert len(result["receipt"]["evidence"]) == 2


def test_construction_failure_prevents_registration(harness):
    service, state = harness

    state["finalisation"]["requestHash"] = "invalid"

    with pytest.raises(ReceiptConstructionError):
        service.create_receipt_for_request(REQUEST_ID)

    assert state["registrations"] == []


def test_failed_read_closes_connection(harness):
    service, state = harness

    state["finalisation"] = None

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)

    with pytest.raises(sqlite3.ProgrammingError):
        state["connections"][0].execute("SELECT 1")


def test_registration_failure_preserves_finalisation(harness):
    service, state = harness

    original = deepcopy(state["finalisation"])

    state["registration_error"] = RuntimeError(
        "Cardano unavailable"
    )

    with pytest.raises(RuntimeError):
        service.create_receipt_for_request(REQUEST_ID)

    assert state["finalisation"] == original


def test_registration_retry_preserves_original_receipt(harness):
    service, state = harness

    state["registration_error"] = RuntimeError(
        "Temporary registration failure"
    )

    with pytest.raises(RuntimeError):
        service.create_receipt_for_request(REQUEST_ID)

    state["registration_error"] = None

    service.create_receipt_for_request(REQUEST_ID)

    assert (
        state["registrations"][0]
        == state["registrations"][1]
    )


def test_invalid_registration_response(harness):
    service, state = harness

    state["registration_response"] = "invalid"

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)


def test_mismatched_registered_receipt(harness):
    service, state = harness

    state["registration_response"] = {
        "receipt": {
            "receiptId": "different",
        },
    }

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(REQUEST_ID)


# Step 73.6 — Existing receipt recovery tests

from shared.receipt_commitment import (
    compute_receipt_commitment,
)


LEGACY_RECEIPT_ID = (
    "rcpt_550e8400-e29b-41d4-a716-446655440088"
)

RECOVERY_SALT = "ab" * 32


def make_existing_envelope(
    service,
    state,
    *,
    status="PENDING",
    legacy_id=False,
):
    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    receipt = deepcopy(result["receipt"])

    if legacy_id:
        receipt["receiptId"] = LEGACY_RECEIPT_ID

    envelope = {
        "receipt": receipt,
        "salt": RECOVERY_SALT,
        "cardano": {
            "network": "preprod",
            "metadataLabel": 2026,
            "commitment": compute_receipt_commitment(
                receipt,
                RECOVERY_SALT,
            ),
            "txHash": (
                "c" * 64
                if status == "CONFIRMED"
                else None
            ),
            "status": status,
        },
    }

    state["registrations"].clear()

    return envelope


def attach_existing_lookup(
    service,
    state,
    envelope,
):
    def lookup(request_id):
        assert request_id == REQUEST_ID

        connection = state["connections"][-1]

        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")

        return deepcopy(envelope)

    service.receipt_lookup_provider = lookup


def test_lookup_missing_receipt_registers_new(harness):
    service, state = harness

    service.receipt_lookup_provider = (
        lambda request_id: None
    )

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert (
        result["receipt"]["receiptId"]
        == derive_receipt_id(REQUEST_ID)
    )

    assert len(state["registrations"]) == 1


def test_reuse_confirmed_receipt(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
        status="CONFIRMED",
    )

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert result == envelope
    assert state["registrations"] == []


def test_reuse_legacy_confirmed_receipt_id(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
        status="CONFIRMED",
        legacy_id=True,
    )

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert (
        result["receipt"]["receiptId"]
        == LEGACY_RECEIPT_ID
    )

    assert state["registrations"] == []


@pytest.mark.parametrize(
    "status",
    ["PENDING", "FAILED", "UNAVAILABLE"],
)
def test_retry_existing_unconfirmed_receipt(
    harness,
    status,
):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
        status=status,
    )

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    state["registration_response"] = deepcopy(
        envelope
    )

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert result == envelope

    assert state["registrations"] == [
        envelope["receipt"]
    ]


def test_retry_preserves_legacy_receipt_id(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
        legacy_id=True,
    )

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    state["registration_response"] = deepcopy(
        envelope
    )

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert (
        result["receipt"]["receiptId"]
        == LEGACY_RECEIPT_ID
    )

    assert (
        state["registrations"][0]["receiptId"]
        == LEGACY_RECEIPT_ID
    )


def test_existing_receipt_content_conflict(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    envelope["receipt"]["requestHash"] = "b" * 64

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(
            REQUEST_ID
        )

    assert state["registrations"] == []


def test_existing_receipt_wrong_request(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    envelope["receipt"]["requestId"] = (
        OTHER_REQUEST_ID
    )

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(
            REQUEST_ID
        )

    assert state["registrations"] == []


def test_existing_receipt_invalid_id(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    envelope["receipt"]["receiptId"] = "invalid"

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    with pytest.raises(ReceiptConstructionError):
        service.create_receipt_for_request(
            REQUEST_ID
        )

    assert state["registrations"] == []


@pytest.mark.parametrize(
    "existing",
    [
        [],
        {},
        {"receipt": None},
    ],
)
def test_invalid_existing_envelope(harness, existing):
    service, state = harness

    service.receipt_lookup_provider = (
        lambda request_id: existing
    )

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(
            REQUEST_ID
        )

    assert state["registrations"] == []


def test_invalid_existing_cardano_details(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    envelope["cardano"] = None

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(
            REQUEST_ID
        )


def test_retry_rejects_changed_salt(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    changed = deepcopy(envelope)
    changed["salt"] = "cd" * 32

    state["registration_response"] = changed

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(
            REQUEST_ID
        )


def test_retry_rejects_changed_commitment(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    changed = deepcopy(envelope)

    changed["cardano"]["commitment"] = "f" * 64

    state["registration_response"] = changed

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(
            REQUEST_ID
        )


def test_lookup_failure_prevents_registration(harness):
    service, state = harness

    def failed_lookup(request_id):
        raise RuntimeError(
            "Receipt database unavailable"
        )

    service.receipt_lookup_provider = failed_lookup

    with pytest.raises(RuntimeError):
        service.create_receipt_for_request(
            REQUEST_ID
        )

    assert state["registrations"] == []


def test_retry_can_return_confirmed_receipt(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    confirmed = deepcopy(envelope)

    confirmed["cardano"]["status"] = "CONFIRMED"
    confirmed["cardano"]["txHash"] = "c" * 64

    state["registration_response"] = confirmed

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert result == confirmed
    assert result["salt"] == envelope["salt"]

    assert (
        result["cardano"]["commitment"]
        == envelope["cardano"]["commitment"]
    )


# Step 73.7D - Transaction identity preservation


@pytest.mark.parametrize(
    "returned_tx_hash",
    [
        None,
        "d" * 64,
    ],
)
def test_retry_rejects_replaced_transaction_hash(
    harness,
    returned_tx_hash,
):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    envelope["cardano"]["txHash"] = "c" * 64

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    changed = deepcopy(envelope)

    changed["cardano"]["txHash"] = returned_tx_hash

    state["registration_response"] = changed

    with pytest.raises(
        ReceiptOrchestrationError,
        match="transaction hash",
    ):
        service.create_receipt_for_request(
            REQUEST_ID
        )


@pytest.mark.parametrize(
    "status",
    [
        "PENDING",
        "CONFIRMED",
        "FAILED",
        "UNAVAILABLE",
    ],
)
def test_retry_preserves_original_transaction_hash(
    harness,
    status,
):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    envelope["cardano"]["txHash"] = "c" * 64

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    recovered = deepcopy(envelope)

    recovered["cardano"]["status"] = status

    state["registration_response"] = recovered

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert result["cardano"]["txHash"] == "c" * 64
    assert result["salt"] == envelope["salt"]

    assert (
        result["cardano"]["commitment"]
        == envelope["cardano"]["commitment"]
    )


def test_retry_can_attach_first_transaction_hash(harness):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
    )

    assert envelope["cardano"]["txHash"] is None

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    recovered = deepcopy(envelope)

    recovered["cardano"]["txHash"] = "c" * 64

    state["registration_response"] = recovered

    result = service.create_receipt_for_request(
        REQUEST_ID
    )

    assert result["cardano"]["txHash"] == "c" * 64


def test_failed_receipt_cannot_replace_existing_hash(
    harness,
):
    service, state = harness

    envelope = make_existing_envelope(
        service,
        state,
        status="FAILED",
    )

    envelope["cardano"]["txHash"] = "c" * 64

    attach_existing_lookup(
        service,
        state,
        envelope,
    )

    changed = deepcopy(envelope)

    changed["cardano"]["txHash"] = "d" * 64

    state["registration_response"] = changed

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(
            REQUEST_ID
        )


# 77.13B.2: Receipt lifecycle regression

from unittest.mock import Mock


@pytest.mark.parametrize(
    "status",
    [
        "cancelled",
        "created",
        "delivered",
        "unknown",
        None,
    ],
)
def test_7713_receipt_refuses_nonfinal_request(status):
    request_id = (
        "req_550e8400-e29b-41d4-a716-446655440000"
    )

    finalisation = Mock()
    registration = Mock()
    lookup = Mock()

    def request_provider(request_id, connection):
        assert connection.in_transaction

        return {
            "requestId": request_id,
            "status": status,
        }

    service = ReceiptService(
        connection_factory=lambda: sqlite3.connect(":memory:"),
        finalisation_provider=finalisation,
        sender_decision_provider=Mock(),
        corroboration_provider=Mock(),
        registration_provider=registration,
        receipt_lookup_provider=lookup,
        request_status_provider=request_provider,
    )

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(request_id)

    finalisation.assert_not_called()
    lookup.assert_not_called()
    registration.assert_not_called()


@pytest.mark.parametrize(
    "record",
    [
        None,
        [],
        {},
        {"requestId": "req_wrong", "status": "expired"},
    ],
)
def test_7713_receipt_refuses_invalid_request_context(record):
    registration = Mock()

    service = ReceiptService(
        connection_factory=lambda: sqlite3.connect(":memory:"),
        finalisation_provider=Mock(),
        sender_decision_provider=Mock(),
        corroboration_provider=Mock(),
        registration_provider=registration,
        request_status_provider=Mock(return_value=record),
    )

    with pytest.raises(ReceiptOrchestrationError):
        service.create_receipt_for_request(
            "req_550e8400-e29b-41d4-a716-446655440000"
        )

    registration.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "confirmed"),
        ("status", "rejected"),
        ("requestHash", "b" * 64),
        ("policyVersion", 2),
    ],
)
def test_7713_receipt_refuses_finalisation_mismatch(
    field,
    value,
):
    request_id = (
        "req_550e8400-e29b-41d4-a716-446655440000"
    )

    request = {
        "requestId": request_id,
        "requestHash": "a" * 64,
        "policyVersion": 1,
        "status": "expired",
    }

    request[field] = value

    finalisation = {
        "requestId": request_id,
        "requestHash": "a" * 64,
        "policyVersion": 1,
        "isFinal": True,
        "outcome": "UNVERIFIED",
        "reasonCode": "NO_CORROBORATION",
        "finalisedAt": "2026-11-26T10:10:00Z",
    }

    registration = Mock()

    service = ReceiptService(
        connection_factory=lambda: sqlite3.connect(":memory:"),
        finalisation_provider=Mock(return_value=finalisation),
        sender_decision_provider=Mock(),
        corroboration_provider=Mock(),
        registration_provider=registration,
        request_status_provider=Mock(return_value=request),
    )

    with pytest.raises(
        ReceiptOrchestrationError,
        match="binding mismatch",
    ):
        service.create_receipt_for_request(request_id)

    registration.assert_not_called()


def test_7713_receipt_factory_preserves_status_provider():
    from app.integration_adapters import create_receipt_service

    provider = Mock()

    service = create_receipt_service(
        finalisation_provider=Mock(),
        sender_decision_provider=Mock(),
        connection_factory=Mock(),
        corroboration_provider=Mock(),
        cardano_client=Mock(),
        request_status_provider=provider,
    )

    assert service.request_status_provider is provider
