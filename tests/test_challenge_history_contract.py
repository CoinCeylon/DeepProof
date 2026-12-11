import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import challenge_history_api as history


REQUEST_ID = "req_11111111-1111-4111-8111-111111111111"
CHALLENGE_ID = "ch_22222222-2222-4222-8222-222222222222"
NOW = "2026-12-09T10:00:00Z"
EXPIRY = "2026-12-09T10:10:00Z"
HASH = "a" * 64


@pytest.fixture
def runtime(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row

    connection.execute(
        "CREATE TABLE requests ("
        "requestId TEXT PRIMARY KEY, "
        "expectedSenderId TEXT, "
        "circleId TEXT, "
        "status TEXT, "
        "createdAt TEXT)"
    )

    class Identity:
        simulated = False
        user_id = "sender"
        circle_id = "circle"

    identity = Identity()

    request = {
        "requestId": REQUEST_ID,
        "requestHash": HASH,
        "requesterId": "requester",
        "expectedSenderId": "sender",
        "circleId": "circle",
        "requestType": "message_verification",
        "amountMinor": None,
        "currency": None,
        "policyVersion": 1,
        "status": "confirmed",
    }

    challenge = {
        "requestId": REQUEST_ID,
        "challengeId": CHALLENGE_ID,
        "requestHash": HASH,
        "requesterId": "requester",
        "expectedSenderId": "sender",
        "issuedAt": NOW,
        "expiresAt": EXPIRY,
        "state": "used",
    }

    state = SimpleNamespace(
        member=True,
        cancellation=None,
        direct={
            "signedPayload": {
                "requestId": REQUEST_ID,
                "requestHash": HASH,
                "challengeId": CHALLENGE_ID,
                "decision": "CONFIRMED",
            }
        },
        finalisation={
            "requestId": REQUEST_ID,
            "requestHash": HASH,
            "policyVersion": 1,
            "isFinal": True,
            "outcome": "DIRECTLY_AUTHORISED",
            "reasonCode": "SENDER_CONFIRMED",
            "finalisedAt": NOW,
        },
    )

    @contextmanager
    def transaction(dependencies):
        connection.execute("PRAGMA query_only = ON")
        try:
            yield connection
        finally:
            connection.execute("PRAGMA query_only = OFF")

    monkeypatch.setattr(
        history, "AccountAuthenticatedIdentity", Identity
    )
    monkeypatch.setattr(
        history, "query_transaction", transaction
    )
    monkeypatch.setattr(
        history, "is_active_member",
        lambda **kwargs: state.member
    )
    monkeypatch.setattr(
        history, "get_request",
        lambda *args, **kwargs: request
    )
    monkeypatch.setattr(
        history, "get_challenge_for_request",
        lambda *args, **kwargs: challenge
    )
    monkeypatch.setattr(
        history, "get_accepted_sender_decision",
        lambda *args, **kwargs: state.direct
    )
    monkeypatch.setattr(
        history, "get_finalisation_record",
        lambda *args, **kwargs: state.finalisation
    )
    monkeypatch.setattr(
        history, "get_request_cancellation",
        lambda *args, **kwargs: state.cancellation
    )
    monkeypatch.setattr(
        history, "resolve_requester_name",
        lambda **kwargs: "Requester"
    )

    def insert(
        status="confirmed",
        sender="sender",
        circle="circle",
    ):
        connection.execute(
            "INSERT INTO requests VALUES (?, ?, ?, ?, ?)",
            (REQUEST_ID, sender, circle, status, NOW),
        )
        connection.commit()

    def read():
        return history.get_challenge_history(
            identity=identity,
            dependencies=object(),
        )

    yield SimpleNamespace(
        identity=identity,
        request=request,
        challenge=challenge,
        state=state,
        insert=insert,
        read=read,
        connection=connection,
    )

    connection.close()


def test_confirmed(runtime):
    runtime.insert()
    result = runtime.read().challenges
    assert len(result) == 1
    assert result[0].senderResponse == "CONFIRMED"
    assert result[0].outcome == "DIRECTLY_AUTHORISED"
    assert result[0].requestStatus == "confirmed"


def test_rejected(runtime):
    runtime.insert("rejected")
    runtime.request["status"] = "rejected"
    runtime.state.direct["signedPayload"]["decision"] = "REJECTED"
    runtime.state.finalisation["outcome"] = "REJECTED"
    runtime.state.finalisation["reasonCode"] = "SENDER_REJECTED"

    result = runtime.read().challenges[0]

    assert result.senderResponse == "REJECTED"
    assert result.outcome == "REJECTED"


@pytest.mark.parametrize(
    "outcome",
    ["UNVERIFIED", "CORROBORATED_NOT_AUTHORISED"],
)
def test_expired(runtime, outcome):
    runtime.insert("expired")
    runtime.request["status"] = "expired"
    runtime.challenge["state"] = "expired"
    runtime.state.direct = None
    runtime.state.finalisation["outcome"] = outcome
    runtime.state.finalisation["reasonCode"] = "TEST_REASON"

    result = runtime.read().challenges[0]

    assert result.requestStatus == "expired"
    assert result.senderResponse is None
    assert result.outcome == outcome


def test_cancelled(runtime):
    runtime.insert("cancelled")
    runtime.request["status"] = "cancelled"
    runtime.challenge["state"] = "cancelled"
    runtime.state.direct = None
    runtime.state.finalisation = None
    runtime.state.cancellation = {
        "requestId": REQUEST_ID,
        "cancelledBy": "requester",
        "cancelledAt": "2026-12-09T10:05:00Z",
    }

    result = runtime.read().challenges[0]

    assert result.cancelledAt == "2026-12-09T10:05:00Z"
    assert result.requestStatus == "cancelled"
    assert result.senderResponse is None
    assert result.outcome is None
    assert result.reasonCode == "REQUEST_CANCELLED"


@pytest.mark.parametrize(
    "status,sender,circle",
    [
        ("delivered", "sender", "circle"),
        ("confirmed", "another-sender", "circle"),
        ("confirmed", "sender", "another-circle"),
    ],
)
def test_excluded_requests(runtime, status, sender, circle):
    runtime.insert(status, sender, circle)
    assert runtime.read().challenges == []


def test_empty_history(runtime):
    assert runtime.read().challenges == []


def test_inactive_membership(runtime):
    runtime.insert()
    runtime.state.member = False

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 403


def test_simulated_identity(runtime):
    runtime.identity.simulated = True

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 403


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "wrong-request"),
        ("requestHash", "b" * 64),
        ("requesterId", "wrong-requester"),
        ("expectedSenderId", "wrong-sender"),
        ("state", "issued"),
    ],
)
def test_invalid_challenge_binding(runtime, field, value):
    runtime.insert()
    runtime.challenge[field] = value

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 503


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "wrong-request"),
        ("requestHash", "b" * 64),
        ("challengeId", "wrong-challenge"),
        ("decision", "REJECTED"),
    ],
)
def test_invalid_direct_binding(runtime, field, value):
    runtime.insert()
    runtime.state.direct["signedPayload"][field] = value

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 503


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "wrong-request"),
        ("requestHash", "b" * 64),
        ("policyVersion", 2),
        ("isFinal", False),
        ("outcome", "UNVERIFIED"),
    ],
)
def test_invalid_finalisation(runtime, field, value):
    runtime.insert()
    runtime.state.finalisation[field] = value

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 503


def test_missing_direct_decision(runtime):
    runtime.insert()
    runtime.state.direct = None

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 503


def test_repeated_reads_do_not_modify_database(runtime):
    runtime.insert()

    before = list(runtime.connection.iterdump())
    changes = runtime.connection.total_changes

    first = runtime.read().model_dump()
    second = runtime.read().model_dump()

    assert first == second
    assert list(runtime.connection.iterdump()) == before
    assert runtime.connection.total_changes == changes


def test_response_does_not_expose_private_evidence(runtime):
    runtime.insert()
    result = runtime.read().model_dump()["challenges"][0]

    assert set(result) == {
        "requestId",
        "challengeId",
        "requesterName",
        "requestType",
        "amountMinor",
        "currency",
        "issuedAt",
        "expiresAt",
        "policyVersion",
        "requestStatus",
        "challengeState",
        "senderResponse",
        "outcome",
        "reasonCode",
        "finalisedAt",
        "cancelledAt",
    }


# Persisted cancellation integrity regression.

def prepare_cancelled_history(runtime):
    runtime.insert("cancelled")
    runtime.request["status"] = "cancelled"
    runtime.challenge["state"] = "cancelled"
    runtime.state.direct = None
    runtime.state.finalisation = None
    runtime.state.cancellation = {
        "requestId": REQUEST_ID,
        "cancelledBy": "requester",
        "cancelledAt": "2026-12-09T10:05:00Z",
    }


def test_history_missing_cancellation_metadata(runtime):
    prepare_cancelled_history(runtime)
    runtime.state.cancellation = None

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 503


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "wrong-request"),
        ("cancelledBy", "wrong-requester"),
        ("cancelledAt", "2026-12-09T09:59:59Z"),
        ("cancelledAt", EXPIRY),
        ("cancelledAt", "2026-12-09T10:11:00Z"),
        ("cancelledAt", "invalid-timestamp"),
    ],
)
def test_history_invalid_cancellation_metadata(
    runtime, field, value
):
    prepare_cancelled_history(runtime)
    runtime.state.cancellation[field] = value

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 503


def test_history_unexpected_cancellation_metadata(runtime):
    runtime.insert()
    runtime.state.cancellation = {
        "requestId": REQUEST_ID,
        "cancelledBy": "requester",
        "cancelledAt": NOW,
    }

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 503


def test_history_cancellation_repository_failure(
    runtime, monkeypatch
):
    prepare_cancelled_history(runtime)

    def unavailable_repository(*args, **kwargs):
        raise sqlite3.OperationalError("Unavailable")

    monkeypatch.setattr(
        history,
        "get_request_cancellation",
        unavailable_repository,
    )

    with pytest.raises(HTTPException) as error:
        runtime.read()

    assert error.value.status_code == 503


def test_history_confirmed_has_no_cancellation_time(runtime):
    runtime.insert()
    assert runtime.read().challenges[0].cancelledAt is None
