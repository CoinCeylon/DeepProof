import sqlite3

from dataclasses import replace

import pytest

from app import corroboration_account_session as session
from app import corroboration_service as service
from app.account_authentication import AccountAuthenticatedIdentity


@pytest.fixture
def identity():
    return AccountAuthenticatedIdentity(
        user_id="dilini",
        device_id="device_dilini_01",
        circle_id="circle_test",
        member_id="member_dilini",
        membership_status="ACTIVE",
        device_status="ACTIVE",
        circle_trust_status="TRUSTED",
        verification_access_granted=True,
        simulated=False,
        _session_reference="controlled-session-reference",
    )


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.execute("BEGIN")

    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


def validate(identity, connection):
    validator = session.build_account_session_validator(
        identity=identity,
        request_id="req_controlled",
    )

    return validator(
        connection=connection,
        authenticated_user_id=identity.user_id,
        authenticated_device_id=identity.device_id,
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"verification_access_granted": False},
        {"membership_status": "REVOKED"},
        {"device_status": "REVOKED"},
        {"circle_trust_status": "REVOKED"},
        {"_session_reference": "different-session"},
        {"circle_id": "circle_other"},
    ],
)
def test_invalid_session_cannot_retrieve_request(
    monkeypatch, identity, connection, changes
):
    calls = []

    def revalidate(**kwargs):
        calls.append("session")
        return replace(identity, **changes)

    def lookup(*args, **kwargs):
        pytest.fail(
            "Invalid session must not retrieve request information"
        )

    monkeypatch.setattr(
        session, "revalidate_authenticated_identity", revalidate
    )

    monkeypatch.setattr(session, "get_request", lookup)

    assert validate(identity, connection) is False
    assert calls == ["session"]
    assert connection.in_transaction


@pytest.mark.parametrize(
    "stored_request,expected_code",
    [
        (None, "REQUEST_NOT_FOUND"),
        ({"circleId": "circle_other"}, "ACCESS_DENIED"),
    ],
)
def test_valid_session_precedes_request_lookup(
    monkeypatch, identity, connection, stored_request, expected_code
):
    calls = []

    def revalidate(**kwargs):
        calls.append("session")
        assert kwargs["connection"] is connection
        return identity

    def lookup(*args, **kwargs):
        calls.append("request")
        assert kwargs["connection"] is connection
        return stored_request

    monkeypatch.setattr(
        session, "revalidate_authenticated_identity", revalidate
    )

    monkeypatch.setattr(session, "get_request", lookup)

    with pytest.raises(service.CorroborationError) as error:
        validate(identity, connection)

    assert error.value.code == expected_code
    assert calls == ["session", "request"]
    assert connection.in_transaction


def test_valid_same_circle_session(
    monkeypatch, identity, connection
):
    monkeypatch.setattr(
        session,
        "revalidate_authenticated_identity",
        lambda **kwargs: identity,
    )

    monkeypatch.setattr(
        session,
        "get_request",
        lambda *args, **kwargs: {"circleId": identity.circle_id},
    )

    assert validate(identity, connection) is True
    assert connection.in_transaction
