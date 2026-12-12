"""Real account revocation during persisted receipt retrieval."""

from copy import deepcopy
from datetime import timedelta

import pytest

from app import account_service as accounts
from app import account_authentication

from tests.test_persisted_receipt_query_integration import (
    receipt_http_runtime,
    signed_receipt_runtime,
    creation_http_runtime,
    authoritative_request_runtime,
    authoritative_policy_runtime,
    authoritative_http_runtime,
    finalise,
    snapshot,
    recovery_record,
)


def receipt_path(endpoint, request_id):
    if endpoint == "history":
        return "/api/receipts"

    return f"/api/receipts/{request_id}"


def assert_refused(response, original):
    assert response.status_code in (401, 403), response.text
    assert response.headers["cache-control"] == "no-store"
    assert original["receipt"]["receiptId"] not in response.text
    assert original["salt"] not in response.text


@pytest.mark.parametrize("endpoint", ["history", "detail"])
def test_actual_revoked_session_refused(
    receipt_http_runtime,
    endpoint,
):
    data = receipt_http_runtime

    client, runtime, owner, _, request_id, _, cardano = data

    original = finalise(data)
    before = snapshot(request_id)
    recovery_before = recovery_record(request_id)
    lookups = deepcopy(cardano.lookups)
    registrations = deepcopy(cardano.registrations)

    accounts.logout_account(
        runtime.requester["accessToken"]
    )

    response = client.get(
        receipt_path(endpoint, request_id),
        headers=owner,
    )

    assert_refused(response, original)
    assert cardano.lookups == lookups
    assert cardano.registrations == registrations
    assert snapshot(request_id) == before
    assert recovery_record(request_id) == recovery_before


@pytest.mark.parametrize("endpoint", ["history", "detail"])
def test_revocation_after_http_authentication(
    receipt_http_runtime,
    monkeypatch,
    endpoint,
):
    data = receipt_http_runtime

    client, runtime, owner, _, request_id, _, cardano = data

    original = finalise(data)
    before = snapshot(request_id)
    lookups = deepcopy(cardano.lookups)

    authenticate = (
        account_authentication
        .AccountAuthenticationService.authenticate
    )

    calls = []

    def authenticate_then_revoke(self, request):
        identity = authenticate(self, request)

        accounts.logout_account(
            runtime.requester["accessToken"]
        )

        calls.append(True)
        return identity

    monkeypatch.setattr(
        account_authentication.AccountAuthenticationService,
        "authenticate",
        authenticate_then_revoke,
    )

    response = client.get(
        receipt_path(endpoint, request_id),
        headers=owner,
    )

    assert calls == [True]
    assert_refused(response, original)
    assert cardano.lookups == lookups
    assert snapshot(request_id) == before
    assert len(cardano.registrations) == 1


@pytest.mark.parametrize("endpoint", ["history", "detail"])
def test_revocation_during_external_receipt_lookup(
    receipt_http_runtime,
    monkeypatch,
    endpoint,
):
    data = receipt_http_runtime

    client, runtime, owner, _, request_id, _, cardano = data

    original = finalise(data)
    before = snapshot(request_id)
    recovery_before = recovery_record(request_id)
    lookup = cardano.get_receipt_by_request_id

    calls = []

    def lookup_then_revoke(identifier):
        result = lookup(identifier)

        accounts.logout_account(
            runtime.requester["accessToken"]
        )

        calls.append(identifier)
        return result

    monkeypatch.setattr(
        cardano,
        "get_receipt_by_request_id",
        lookup_then_revoke,
    )

    response = client.get(
        receipt_path(endpoint, request_id),
        headers=owner,
    )

    assert calls == [request_id]
    assert_refused(response, original)
    assert snapshot(request_id) == before
    assert recovery_record(request_id) == recovery_before
    assert len(cardano.registrations) == 1


@pytest.mark.parametrize("endpoint", ["history", "detail"])
def test_actual_expired_session_refused(
    receipt_http_runtime,
    monkeypatch,
    endpoint,
):
    data = receipt_http_runtime

    client, runtime, owner, _, request_id, _, cardano = data

    original = finalise(data)
    before = snapshot(request_id)
    lookups = deepcopy(cardano.lookups)

    expired_time = accounts._now() + timedelta(
        seconds=accounts.SESSION_TTL_SECONDS + 1
    )

    monkeypatch.setattr(
        accounts,
        "_now",
        lambda: expired_time,
    )

    response = client.get(
        receipt_path(endpoint, request_id),
        headers=owner,
    )

    assert_refused(response, original)
    assert cardano.lookups == lookups
    assert snapshot(request_id) == before
    assert len(cardano.registrations) == 1


@pytest.mark.parametrize("endpoint", ["history", "detail"])
def test_session_expires_during_external_lookup(
    receipt_http_runtime,
    monkeypatch,
    endpoint,
):
    data = receipt_http_runtime

    client, runtime, owner, _, request_id, _, cardano = data

    original = finalise(data)
    before = snapshot(request_id)
    lookup = cardano.get_receipt_by_request_id

    expired_time = accounts._now() + timedelta(
        seconds=accounts.SESSION_TTL_SECONDS + 1
    )

    calls = []

    def lookup_then_expire(identifier):
        result = lookup(identifier)

        monkeypatch.setattr(
            accounts,
            "_now",
            lambda: expired_time,
        )

        calls.append(identifier)
        return result

    monkeypatch.setattr(
        cardano,
        "get_receipt_by_request_id",
        lookup_then_expire,
    )

    response = client.get(
        receipt_path(endpoint, request_id),
        headers=owner,
    )

    assert calls == [request_id]
    assert_refused(response, original)
    assert snapshot(request_id) == before
    assert len(cardano.registrations) == 1
