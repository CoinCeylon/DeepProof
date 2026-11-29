"""DeepProof - Request and Challenge Retrieval API Tests.

Owner: Person 2
Reference: Integration Specification v5.4

Tests authorised retrieval using independent,
controlled dependency fixtures.
"""

import sqlite3

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone, timedelta

import pytest

from fastapi.testclient import TestClient

from backend.app.main import app

from backend.app.services import (
    lifecycle_clock,
    request_query_service as service,
)

from backend.app.services.request_api_dependencies import (
    RequestQueryDependencies,
    get_authenticated_user_id,
    get_authenticated_device_id,
    get_request_creation_dependencies,
    get_request_query_dependencies,
)

from backend.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationMembership,
    CreationEligibility,
    CreationDependencyError,
)

from backend.app.repositories.request_repository import (
    initialize_request_tables,
    get_request,
    update_request_status,
)

from backend.app.repositories.challenge_repository import (
    initialize_challenge_tables,
    get_challenge,
    consume_challenge,
    expire_challenge,
)


REQUESTS = "/api/requests"
INBOX = "/api/challenges/inbox"
CHALLENGES = "/api/challenges"

UNKNOWN_REQUEST = (
    "req_550e8400-e29b-41d4-a716-446655440099"
)

UNKNOWN_CHALLENGE = (
    "ch_550e8400-e29b-41d4-a716-446655440099"
)

START = datetime(
    2026, 11, 23, 12, 0, 0,
    tzinfo=timezone.utc,
)


# --------------------------------------------------
# 1. Fixtures
# --------------------------------------------------

@pytest.fixture
def state():

    return {
        "now": START,
        "user": "alex",
        "device": "device_alex",
        "eligible": True,
        "inactive": set(),
        "missing_members": set(),
        "requester_name": "Test requester",
        "device_calls": [],
        "membership_calls": [],
    }


@pytest.fixture(autouse=True)
def controlled_clock(monkeypatch, state):

    monkeypatch.setattr(
        lifecycle_clock,
        "_clock",
        lambda: state["now"],
    )


@pytest.fixture
def connection_factory(tmp_path):

    database = tmp_path / "query_api.db"

    def factory():

        connection = sqlite3.connect(
            database,
            timeout=10,
        )

        connection.row_factory = sqlite3.Row

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        return connection

    with closing(factory()) as connection:

        connection.execute("BEGIN IMMEDIATE")

        initialize_request_tables(connection)
        initialize_challenge_tables(connection)

        connection.commit()

    return factory


@pytest.fixture
def snapshot(connection_factory):

    def retrieve():

        with closing(connection_factory()) as connection:

            requests = connection.execute(
                """
                SELECT *
                FROM requests
                ORDER BY requestId
                """
            ).fetchall()

            challenges = connection.execute(
                """
                SELECT *
                FROM challenges
                ORDER BY challengeId
                """
            ).fetchall()

            return (
                [dict(row) for row in requests],
                [dict(row) for row in challenges],
            )

    return retrieve


@pytest.fixture
def payload():

    return {
        "circleId": "circle_perera",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": "Please confirm this request.",
    }


@pytest.fixture
def membership_lookup(state):

    def lookup(
        *,
        circle_id,
        user_id,
        connection,
    ):

        state["membership_calls"].append({
            "circle_id": circle_id,
            "user_id": user_id,
        })

        if (
            circle_id != "circle_perera"
            or user_id not in {
                "alex", "mum", "dilini", "kamal"
            }
            or user_id in state["missing_members"]
        ):

            return None

        return CreationMembership(
            member_id=f"member_perera_{user_id}",
            user_id=user_id,
            circle_id=circle_id,
            active=user_id not in state["inactive"],
        )

    return lookup


@pytest.fixture
def creation_dependencies(
    connection_factory,
    membership_lookup,
):

    return CreationDependencies(
        connection_factory=connection_factory,
        membership_lookup=membership_lookup,
        eligibility_lookup=lambda **kwargs:
            CreationEligibility(
                eligible=True,
                reason_code="ELIGIBLE",
                policy_version=1,
            ),
        allowed_request_types={"money", "other"},
        supported_currencies={"USD", "LKR"},
        recipient_required_types={"money"},
    )


@pytest.fixture
def query_dependencies(
    connection_factory,
    membership_lookup,
    state,
):

    def device_lookup(**kwargs):

        state["device_calls"].append({
            key: value
            for key, value in kwargs.items()
            if key != "connection"
        })

        return state["eligible"]

    return RequestQueryDependencies(
        connection_factory=connection_factory,
        membership_lookup=membership_lookup,
        requester_name_lookup=lambda **kwargs:
            state["requester_name"],
        sender_device_eligibility_lookup=device_lookup,
    )


@pytest.fixture
def api_client(
    creation_dependencies,
    query_dependencies,
    state,
):

    previous_overrides = (
        app.dependency_overrides.copy()
    )

    app.dependency_overrides[
        get_authenticated_user_id
    ] = lambda: state["user"]

    app.dependency_overrides[
        get_authenticated_device_id
    ] = lambda: state["device"]

    app.dependency_overrides[
        get_request_creation_dependencies
    ] = lambda: creation_dependencies

    app.dependency_overrides[
        get_request_query_dependencies
    ] = lambda: query_dependencies

    try:

        with TestClient(app) as client:

            yield client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )


@pytest.fixture
def create(api_client, payload, state):

    def invoke(
        requester="alex",
        sender="mum",
        **changes,
    ):

        previous_user = state["user"]

        state["user"] = requester

        data = payload.copy()

        data["expectedSenderId"] = sender

        data.update(changes)

        try:

            response = api_client.post(
                REQUESTS,
                json=data,
            )

            assert response.status_code == 201, (
                response.text
            )

            return response.json()

        finally:

            state["user"] = previous_user

    return invoke


@pytest.fixture
def created(create):

    return create()


def request_url(created):

    return (
        f'{REQUESTS}/{created["requestId"]}'
    )


def challenge_url(created):

    return (
        f'{CHALLENGES}/'
        f'{created["challenge"]["challengeId"]}'
    )


def assert_error(response, status, code=None):

    assert response.status_code == status, (
        response.text
    )

    if code is not None:

        assert response.json()["detail"]["code"] == code


def select_sender(state):

    state["user"] = "mum"
    state["device"] = "device_mum"


def override_query_dependencies(dependencies):

    app.dependency_overrides[
        get_request_query_dependencies
    ] = lambda: dependencies


# --------------------------------------------------
# 2. Authentication and dependency availability
# --------------------------------------------------

@pytest.mark.parametrize(
    "url",
    [
        REQUESTS,
        f"{REQUESTS}/{UNKNOWN_REQUEST}",
        INBOX,
        f"{CHALLENGES}/{UNKNOWN_CHALLENGE}",
    ],
)
def test_missing_authentication(
    api_client, url
):

    app.dependency_overrides.pop(
        get_authenticated_user_id,
        None,
    )

    response = api_client.get(url)

    assert_error(
        response,
        401,
        "AUTHENTICATION_REQUIRED",
    )


@pytest.mark.parametrize(
    "url",
    [
        REQUESTS,
        f"{REQUESTS}/{UNKNOWN_REQUEST}",
        INBOX,
        f"{CHALLENGES}/{UNKNOWN_CHALLENGE}",
    ],
)
def test_missing_query_dependencies(
    api_client, url
):

    app.dependency_overrides.pop(
        get_request_query_dependencies,
        None,
    )

    response = api_client.get(url)

    assert_error(
        response,
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "url",
    [
        INBOX,
        f"{CHALLENGES}/{UNKNOWN_CHALLENGE}",
    ],
)
def test_missing_device_context(
    api_client, state, url
):

    select_sender(state)

    app.dependency_overrides.pop(
        get_authenticated_device_id,
        None,
    )

    response = api_client.get(url)

    assert_error(
        response,
        503,
        "DEVICE_CONTEXT_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "identity",
    ["", "   ", None, 123],
)
@pytest.mark.parametrize(
    "url",
    [
        REQUESTS,
        f"{REQUESTS}/{UNKNOWN_REQUEST}",
        INBOX,
        f"{CHALLENGES}/{UNKNOWN_CHALLENGE}",
    ],
)
def test_invalid_authenticated_identity(
    api_client, state, identity, url
):

    state["user"] = identity

    response = api_client.get(url)

    assert_error(response, 403)


@pytest.mark.parametrize(
    "device",
    ["", "   ", None, 123],
)
@pytest.mark.parametrize(
    "url",
    [
        INBOX,
        f"{CHALLENGES}/{UNKNOWN_CHALLENGE}",
    ],
)
def test_invalid_authenticated_device(
    api_client, state, device, url
):

    select_sender(state)

    state["device"] = device

    response = api_client.get(url)

    assert_error(response, 403)


# --------------------------------------------------
# 3. My Requests
# --------------------------------------------------

def test_empty_my_requests(api_client):

    response = api_client.get(REQUESTS)

    assert response.status_code == 200

    assert response.json() == {
        "requests": [],
    }


def test_retrieve_own_request(
    api_client, created
):

    response = api_client.get(REQUESTS)

    assert response.status_code == 200

    items = response.json()["requests"]

    assert len(items) == 1

    assert items[0]["requestId"] == (
        created["requestId"]
    )

    assert items[0]["requestHash"] == (
        created["requestHash"]
    )


def test_exact_request_summary_fields(
    api_client, created
):

    response = api_client.get(REQUESTS)

    assert response.status_code == 200

    item = response.json()["requests"][0]

    assert set(item) == {
        "requestId",
        "requestHash",
        "circleId",
        "expectedSenderId",
        "requestType",
        "channel",
        "amountMinor",
        "currency",
        "createdAt",
        "status",
        "policyVersion",
    }


def test_request_summary_values(
    api_client, created
):

    item = api_client.get(
        REQUESTS
    ).json()["requests"][0]

    assert item["circleId"] == "circle_perera"

    assert item["expectedSenderId"] == "mum"

    assert item["requestType"] == "money"

    assert item["channel"] == "email"

    assert item["amountMinor"] == 485000

    assert item["currency"] == "USD"

    assert item["status"] == "delivered"

    assert item["policyVersion"] == 1


def test_my_requests_excludes_other_owners(
    api_client, create
):

    own = create()

    create(
        requester="kamal",
        sender="mum",
    )

    items = api_client.get(
        REQUESTS
    ).json()["requests"]

    assert len(items) == 1

    assert items[0]["requestId"] == (
        own["requestId"]
    )


def test_my_requests_owner_switch(
    api_client, create, state
):

    create()

    other = create(
        requester="kamal",
        sender="mum",
    )

    state["user"] = "kamal"

    items = api_client.get(
        REQUESTS
    ).json()["requests"]

    assert len(items) == 1

    assert items[0]["requestId"] == (
        other["requestId"]
    )


def test_my_requests_newest_first(
    api_client, create, state
):

    first = create()

    state["now"] += timedelta(seconds=1)

    second = create()

    state["now"] += timedelta(seconds=1)

    third = create()

    items = api_client.get(
        REQUESTS
    ).json()["requests"]

    assert [
        item["requestId"]
        for item in items
    ] == [
        third["requestId"],
        second["requestId"],
        first["requestId"],
    ]


def test_my_requests_deterministic_tie_order(
    api_client, create
):

    first = create()
    second = create()

    items = api_client.get(
        REQUESTS
    ).json()["requests"]

    assert [
        item["requestId"]
        for item in items
    ] == sorted(
        [
            first["requestId"],
            second["requestId"],
        ],
        reverse=True,
    )


@pytest.mark.parametrize(
    "membership_state",
    ["inactive", "missing_members"],
)
def test_my_requests_membership_required(
    api_client,
    created,
    state,
    membership_state,
):

    state[membership_state].add("alex")

    response = api_client.get(REQUESTS)

    assert response.status_code == 200

    assert response.json() == {
        "requests": [],
    }


def test_non_monetary_request_summary(
    api_client, create
):

    create(
        requestType="other",
        amountMinor=None,
        currency=None,
        recipientName=None,
        destinationAccount=None,
    )

    item = api_client.get(
        REQUESTS
    ).json()["requests"][0]

    assert item["requestType"] == "other"

    assert item["amountMinor"] is None

    assert item["currency"] is None


def test_my_requests_does_not_require_sender_device(
    api_client, created, state
):

    state["eligible"] = False

    response = api_client.get(REQUESTS)

    assert response.status_code == 200

    assert len(response.json()["requests"]) == 1

    assert state["device_calls"] == []


# --------------------------------------------------
# 4. Request details
# --------------------------------------------------

def test_request_details_success(
    api_client, created
):

    response = api_client.get(
        request_url(created)
    )

    assert response.status_code == 200

    result = response.json()

    assert set(result) == {
        "request",
        "challenge",
    }

    assert result["request"]["requestId"] == (
        created["requestId"]
    )

    assert result["request"]["requestHash"] == (
        created["requestHash"]
    )


def test_request_details_matches_database(
    api_client,
    created,
    connection_factory,
):

    result = api_client.get(
        request_url(created)
    ).json()

    with closing(connection_factory()) as connection:

        stored = get_request(
            created["requestId"],
            connection=connection,
        )

    assert result["request"] == stored


def test_request_details_challenge_fields(
    api_client, created
):

    result = api_client.get(
        request_url(created)
    ).json()

    assert set(result["challenge"]) == {
        "challengeId",
        "issuedAt",
        "expiresAt",
        "state",
    }

    assert result["challenge"] == (
        created["challenge"]
    )


def test_request_details_excludes_commitment(
    api_client, created
):

    result = api_client.get(
        request_url(created)
    ).json()

    assert "challengeCommitment" not in (
        result["challenge"]
    )


@pytest.mark.parametrize(
    "user",
    ["mum", "kamal", "dilini", "unknown"],
)
def test_request_details_wrong_owner(
    api_client, created, state, user
):

    state["user"] = user

    response = api_client.get(
        request_url(created)
    )

    assert_error(
        response,
        404,
        "RESOURCE_NOT_FOUND",
    )


@pytest.mark.parametrize(
    "membership_state",
    ["inactive", "missing_members"],
)
def test_request_details_membership_required(
    api_client,
    created,
    state,
    membership_state,
):

    state[membership_state].add("alex")

    response = api_client.get(
        request_url(created)
    )

    assert_error(
        response,
        404,
        "RESOURCE_NOT_FOUND",
    )


def test_unknown_request_details(api_client):

    response = api_client.get(
        f"{REQUESTS}/{UNKNOWN_REQUEST}"
    )

    assert_error(
        response,
        404,
        "RESOURCE_NOT_FOUND",
    )


@pytest.mark.parametrize(
    "invalid_id",
    [
        "invalid",
        "req_invalid",
        "550e8400-e29b-41d4-a716-446655440000",
        "req_550E8400-E29B-41D4-A716-446655440000",
        "req_550e8400-E29b-41d4-a716-446655440000",
        "REQ_550e8400-e29b-41d4-a716-446655440000",
    ],
)
def test_malformed_request_identifier(
    api_client, invalid_id
):

    response = api_client.get(
        f"{REQUESTS}/{invalid_id}"
    )

    assert_error(response, 422)


def test_request_details_after_deadline(
    api_client, created, state
):

    state["now"] += timedelta(minutes=11)

    response = api_client.get(
        request_url(created)
    )

    assert response.status_code == 200

    assert response.json()["request"][
        "requestId"
    ] == created["requestId"]


# --------------------------------------------------
# 5. Challenge inbox
# --------------------------------------------------

def test_empty_inbox(api_client, state):

    select_sender(state)

    response = api_client.get(INBOX)

    assert response.status_code == 200

    assert response.json() == {
        "challenges": [],
    }


def test_sender_inbox_success(
    api_client, created, state
):

    select_sender(state)

    response = api_client.get(INBOX)

    assert response.status_code == 200

    items = response.json()["challenges"]

    assert len(items) == 1

    assert items[0]["requestId"] == (
        created["requestId"]
    )

    assert items[0]["challengeId"] == (
        created["challenge"]["challengeId"]
    )


def test_exact_inbox_fields(
    api_client, created, state
):

    select_sender(state)

    item = api_client.get(
        INBOX
    ).json()["challenges"][0]

    assert set(item) == {
        "requestId",
        "challengeId",
        "requesterId",
        "requesterName",
        "requestType",
        "amountMinor",
        "currency",
        "issuedAt",
        "expiresAt",
        "state",
        "policyVersion",
    }


def test_inbox_authoritative_values(
    api_client, created, state
):

    select_sender(state)

    item = api_client.get(
        INBOX
    ).json()["challenges"][0]

    assert item["requesterId"] == "alex"

    assert item["requesterName"] == "Test requester"

    assert item["requestType"] == "money"

    assert item["amountMinor"] == 485000

    assert item["currency"] == "USD"

    assert item["state"] == "issued"

    assert item["policyVersion"] == 1

    assert item["issuedAt"] == (
        created["challenge"]["issuedAt"]
    )

    assert item["expiresAt"] == (
        created["challenge"]["expiresAt"]
    )


@pytest.mark.parametrize(
    "user",
    ["alex", "kamal", "dilini", "unknown"],
)
def test_inbox_excludes_other_senders(
    api_client, created, state, user
):

    state["user"] = user
    state["device"] = f"device_{user}"

    response = api_client.get(INBOX)

    assert response.status_code == 200

    assert response.json() == {
        "challenges": [],
    }


def test_inbox_multiple_requests(
    api_client, create, state
):

    first = create()

    second = create(
        requester="kamal",
        sender="mum",
    )

    create(
        requester="alex",
        sender="dilini",
    )

    select_sender(state)

    items = api_client.get(
        INBOX
    ).json()["challenges"]

    assert {
        item["requestId"]
        for item in items
    } == {
        first["requestId"],
        second["requestId"],
    }


def test_inbox_newest_first(
    api_client, create, state
):

    first = create()

    state["now"] += timedelta(seconds=1)

    second = create()

    select_sender(state)

    items = api_client.get(
        INBOX
    ).json()["challenges"]

    assert [
        item["requestId"]
        for item in items
    ] == [
        second["requestId"],
        first["requestId"],
    ]


def test_inbox_deterministic_tie_order(
    api_client, create, state
):

    first = create()
    second = create()

    select_sender(state)

    items = api_client.get(
        INBOX
    ).json()["challenges"]

    assert [
        item["challengeId"]
        for item in items
    ] == sorted(
        [
            first["challenge"]["challengeId"],
            second["challenge"]["challengeId"],
        ],
        reverse=True,
    )


@pytest.mark.parametrize(
    "membership_state",
    ["inactive", "missing_members"],
)
def test_inbox_membership_required(
    api_client,
    created,
    state,
    membership_state,
):

    select_sender(state)

    state[membership_state].add("mum")

    response = api_client.get(INBOX)

    assert response.status_code == 200

    assert response.json() == {
        "challenges": [],
    }


def test_inbox_device_ineligible(
    api_client, created, state
):

    select_sender(state)

    state["eligible"] = False

    response = api_client.get(INBOX)

    assert response.status_code == 200

    assert response.json() == {
        "challenges": [],
    }


def test_inbox_device_lookup_context(
    api_client, created, state
):

    select_sender(state)

    response = api_client.get(INBOX)

    assert response.status_code == 200

    assert state["device_calls"] == [
        {
            "user_id": "mum",
            "device_id": "device_mum",
            "circle_id": "circle_perera",
            "request_id": created["requestId"],
            "policy_version": 1,
        }
    ]


# --------------------------------------------------
# 6. Challenge details
# --------------------------------------------------

def test_challenge_details_success(
    api_client, created, state
):

    select_sender(state)

    response = api_client.get(
        challenge_url(created)
    )

    assert response.status_code == 200

    result = response.json()

    assert result["requestId"] == (
        created["requestId"]
    )

    assert result["challengeId"] == (
        created["challenge"]["challengeId"]
    )


def test_exact_challenge_details_fields(
    api_client, created, state
):

    select_sender(state)

    result = api_client.get(
        challenge_url(created)
    ).json()

    assert set(result) == {
        "requestId",
        "challengeId",
        "requesterId",
        "requesterName",
        "expectedSenderId",
        "requestType",
        "channel",
        "description",
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
        "requestHash",
        "issuedAt",
        "expiresAt",
        "state",
        "policyVersion",
    }


def test_challenge_details_values(
    api_client, created, state, payload
):

    select_sender(state)

    result = api_client.get(
        challenge_url(created)
    ).json()

    for field in (
        "expectedSenderId",
        "requestType",
        "channel",
        "description",
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ):

        assert result[field] == payload[field]

    assert result["requesterId"] == "alex"

    assert result["requesterName"] == "Test requester"

    assert result["requestHash"] == (
        created["requestHash"]
    )

    assert result["state"] == "issued"

    assert result["policyVersion"] == 1


def test_challenge_details_no_commitment(
    api_client, created, state
):

    select_sender(state)

    result = api_client.get(
        challenge_url(created)
    ).json()

    assert "challengeCommitment" not in result


@pytest.mark.parametrize(
    "user",
    ["alex", "kamal", "dilini", "unknown"],
)
def test_challenge_details_wrong_sender(
    api_client, created, state, user
):

    state["user"] = user
    state["device"] = f"device_{user}"

    response = api_client.get(
        challenge_url(created)
    )

    assert_error(
        response,
        404,
        "RESOURCE_NOT_FOUND",
    )


@pytest.mark.parametrize(
    "membership_state",
    ["inactive", "missing_members"],
)
def test_challenge_details_membership_required(
    api_client,
    created,
    state,
    membership_state,
):

    select_sender(state)

    state[membership_state].add("mum")

    response = api_client.get(
        challenge_url(created)
    )

    assert_error(
        response,
        404,
        "RESOURCE_NOT_FOUND",
    )


def test_challenge_details_ineligible_device(
    api_client, created, state
):

    select_sender(state)

    state["eligible"] = False

    response = api_client.get(
        challenge_url(created)
    )

    assert_error(
        response,
        404,
        "RESOURCE_NOT_FOUND",
    )


def test_unknown_challenge(api_client, state):

    select_sender(state)

    response = api_client.get(
        f"{CHALLENGES}/{UNKNOWN_CHALLENGE}"
    )

    assert_error(
        response,
        404,
        "RESOURCE_NOT_FOUND",
    )


@pytest.mark.parametrize(
    "invalid_id",
    [
        "invalid",
        "ch_invalid",
        "550e8400-e29b-41d4-a716-446655440000",
        "ch_550E8400-E29B-41D4-A716-446655440000",
        "ch_550e8400-E29b-41d4-a716-446655440000",
        "CH_550e8400-e29b-41d4-a716-446655440000",
    ],
)
def test_malformed_challenge_identifier(
    api_client, state, invalid_id
):

    select_sender(state)

    response = api_client.get(
        f"{CHALLENGES}/{invalid_id}"
    )

    assert_error(response, 422)


# --------------------------------------------------
# 7. Challenge timing and terminal states
# --------------------------------------------------

@pytest.mark.parametrize(
    "seconds,available",
    [
        (-1, False),
        (0, True),
        (1, True),
        (299, True),
        (300, True),
        (599, True),
        (600, False),
        (601, False),
        (3600, False),
    ],
)
def test_challenge_timing_boundaries(
    api_client,
    created,
    state,
    snapshot,
    seconds,
    available,
):

    select_sender(state)

    state["now"] = START + timedelta(
        seconds=seconds
    )

    before = snapshot()

    inbox = api_client.get(INBOX)

    assert inbox.status_code == 200

    assert len(
        inbox.json()["challenges"]
    ) == (1 if available else 0)

    details = api_client.get(
        challenge_url(created)
    )

    assert details.status_code == (
        200 if available else 404
    )

    assert snapshot() == before


@pytest.mark.parametrize(
    "terminal_status",
    ["confirmed", "rejected", "expired"],
)
def test_terminal_challenge_excluded(
    api_client,
    created,
    state,
    connection_factory,
    terminal_status,
):

    challenge_id = created[
        "challenge"
    ]["challengeId"]

    request_id = created["requestId"]

    with closing(connection_factory()) as connection:

        connection.execute("BEGIN IMMEDIATE")

        if terminal_status == "expired":

            state["now"] = START + timedelta(
                minutes=10
            )

            assert expire_challenge(
                challenge_id=challenge_id,
                connection=connection,
            )

        else:

            state["now"] = START + timedelta(
                minutes=2
            )

            assert consume_challenge(
                challenge_id=challenge_id,
                connection=connection,
            )

        assert update_request_status(
            request_id=request_id,
            status=terminal_status,
            connection=connection,
        )

        connection.commit()

    select_sender(state)

    inbox = api_client.get(INBOX)

    assert inbox.status_code == 200

    assert inbox.json() == {
        "challenges": [],
    }

    details = api_client.get(
        challenge_url(created)
    )

    assert_error(details, 404)

    state["user"] = "alex"

    response = api_client.get(
        request_url(created)
    )

    assert response.status_code == 200

    result = response.json()

    assert result["request"]["status"] == (
        terminal_status
    )

    assert result["challenge"]["state"] == (
        "expired"
        if terminal_status == "expired"
        else "used"
    )

    items = api_client.get(
        REQUESTS
    ).json()["requests"]

    assert items[0]["status"] == terminal_status


# --------------------------------------------------
# 8. Malformed dependencies
# --------------------------------------------------

@pytest.mark.parametrize(
    "invalid_membership",
    [
        True,
        {},
        "member",
        CreationMembership(
            "", "alex", "circle_perera", True
        ),
        CreationMembership(
            "member_alex", "wrong_user",
            "circle_perera", True
        ),
        CreationMembership(
            "member_alex", "alex",
            "wrong_circle", True
        ),
        CreationMembership(
            "member_alex", "alex",
            "circle_perera", "true"
        ),
    ],
)
def test_malformed_request_membership(
    api_client,
    created,
    query_dependencies,
    invalid_membership,
):

    override_query_dependencies(
        replace(
            query_dependencies,
            membership_lookup=lambda **kwargs:
                invalid_membership,
        )
    )

    assert_error(
        api_client.get(REQUESTS),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.get(request_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "invalid_eligibility",
    [None, 0, 1, "true", {}, []],
)
def test_malformed_device_eligibility(
    api_client,
    created,
    state,
    invalid_eligibility,
):

    select_sender(state)

    state["eligible"] = invalid_eligibility

    assert_error(
        api_client.get(INBOX),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.get(challenge_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "invalid_name",
    [None, "", "   ", 123, True, {}],
)
def test_unavailable_requester_name(
    api_client,
    created,
    state,
    invalid_name,
):

    select_sender(state)

    state["requester_name"] = invalid_name

    assert_error(
        api_client.get(INBOX),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.get(challenge_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "dependency",
    [
        "membership_lookup",
        "requester_name_lookup",
        "sender_device_eligibility_lookup",
    ],
)
def test_unavailable_sender_dependency(
    api_client,
    created,
    state,
    query_dependencies,
    dependency,
):

    select_sender(state)

    def unavailable(**kwargs):

        raise CreationDependencyError(
            "Simulated dependency failure."
        )

    override_query_dependencies(
        replace(
            query_dependencies,
            **{dependency: unavailable},
        )
    )

    assert_error(
        api_client.get(INBOX),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.get(challenge_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


# --------------------------------------------------
# 9. Integrity and database failures
# --------------------------------------------------

def test_missing_request_during_list(
    api_client,
    created,
    monkeypatch,
):

    monkeypatch.setattr(
        service,
        "get_request",
        lambda *args, **kwargs: None,
    )

    assert_error(
        api_client.get(REQUESTS),
        500,
        "INTERNAL_ERROR",
    )


def test_missing_associated_challenge(
    api_client,
    created,
    monkeypatch,
):

    monkeypatch.setattr(
        service,
        "get_challenge_for_request",
        lambda *args, **kwargs: None,
    )

    assert_error(
        api_client.get(request_url(created)),
        500,
        "INTERNAL_ERROR",
    )


def test_missing_challenge_during_inbox(
    api_client,
    created,
    state,
    monkeypatch,
):

    select_sender(state)

    monkeypatch.setattr(
        service,
        "get_challenge",
        lambda *args, **kwargs: None,
    )

    assert_error(
        api_client.get(INBOX),
        500,
        "INTERNAL_ERROR",
    )


def test_missing_associated_request(
    api_client,
    created,
    state,
    monkeypatch,
):

    select_sender(state)

    monkeypatch.setattr(
        service,
        "get_request",
        lambda *args, **kwargs: None,
    )

    assert_error(
        api_client.get(INBOX),
        500,
        "INTERNAL_ERROR",
    )

    assert_error(
        api_client.get(challenge_url(created)),
        500,
        "INTERNAL_ERROR",
    )


def test_unexpected_request_ownership(
    api_client,
    created,
    monkeypatch,
):

    original = service.get_request

    def wrong_owner(*args, **kwargs):

        request = original(*args, **kwargs)

        request["requesterId"] = "kamal"

        return request

    monkeypatch.setattr(
        service,
        "get_request",
        wrong_owner,
    )

    assert_error(
        api_client.get(REQUESTS),
        500,
        "INTERNAL_ERROR",
    )


@pytest.mark.parametrize(
    "endpoint",
    [
        "requests",
        "request_details",
        "inbox",
        "challenge_details",
    ],
)
def test_database_unavailable(
    api_client,
    created,
    state,
    query_dependencies,
    endpoint,
):

    def unavailable():

        raise sqlite3.OperationalError(
            "Simulated database failure."
        )

    override_query_dependencies(
        replace(
            query_dependencies,
            connection_factory=unavailable,
        )
    )

    if endpoint in {
        "inbox",
        "challenge_details",
    }:

        select_sender(state)

    urls = {
        "requests": REQUESTS,
        "request_details": request_url(created),
        "inbox": INBOX,
        "challenge_details": challenge_url(created),
    }

    response = api_client.get(
        urls[endpoint]
    )

    assert_error(
        response,
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


def test_unexpected_error_does_not_leak_details(
    api_client,
    created,
    monkeypatch,
):

    def fail(*args, **kwargs):

        raise RuntimeError(
            "PRIVATE_QUERY_ERROR_DETAILS"
        )

    monkeypatch.setattr(
        service,
        "get_request",
        fail,
    )

    response = api_client.get(REQUESTS)

    assert_error(
        response,
        500,
        "INTERNAL_ERROR",
    )

    assert "PRIVATE_QUERY_ERROR_DETAILS" not in (
        response.text
    )


# --------------------------------------------------
# 10. Read-only transactions
# --------------------------------------------------

def test_retrieval_does_not_modify_records(
    api_client,
    created,
    state,
    snapshot,
):

    before = snapshot()

    assert api_client.get(
        REQUESTS
    ).status_code == 200

    assert api_client.get(
        request_url(created)
    ).status_code == 200

    select_sender(state)

    assert api_client.get(
        INBOX
    ).status_code == 200

    assert api_client.get(
        challenge_url(created)
    ).status_code == 200

    assert snapshot() == before


def test_query_dependency_cannot_write(
    api_client,
    created,
    query_dependencies,
    snapshot,
):

    before = snapshot()

    def attempted_write(**kwargs):

        connection = kwargs["connection"]

        connection.execute(
            """
            UPDATE requests
            SET status = 'delivered'
            WHERE requestId = ?
            """,
            (created["requestId"],),
        )

        return CreationMembership(
            member_id="member_perera_alex",
            user_id="alex",
            circle_id="circle_perera",
            active=True,
        )

    override_query_dependencies(
        replace(
            query_dependencies,
            membership_lookup=attempted_write,
        )
    )

    response = api_client.get(REQUESTS)

    assert_error(response, 503)

    assert snapshot() == before


def test_query_connection_is_read_only(
    api_client,
    created,
    query_dependencies,
):

    original = query_dependencies.membership_lookup

    def inspect_connection(**kwargs):

        connection = kwargs["connection"]

        assert connection.in_transaction

        assert connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0] == 1

        assert connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0] == 1

        return original(**kwargs)

    override_query_dependencies(
        replace(
            query_dependencies,
            membership_lookup=inspect_connection,
        )
    )

    response = api_client.get(REQUESTS)

    assert response.status_code == 200


def test_query_connection_closed_after_success(
    api_client,
    created,
    query_dependencies,
    connection_factory,
):

    opened = []

    def tracked_factory():

        connection = connection_factory()

        opened.append(connection)

        return connection

    override_query_dependencies(
        replace(
            query_dependencies,
            connection_factory=tracked_factory,
        )
    )

    response = api_client.get(REQUESTS)

    assert response.status_code == 200

    assert len(opened) == 1

    with pytest.raises(sqlite3.ProgrammingError):

        opened[0].execute("SELECT 1")


def test_query_connection_closed_after_failure(
    api_client,
    created,
    query_dependencies,
    connection_factory,
):

    opened = []

    def tracked_factory():

        connection = connection_factory()

        opened.append(connection)

        return connection

    def fail(**kwargs):

        raise CreationDependencyError(
            "Simulated lookup failure."
        )

    override_query_dependencies(
        replace(
            query_dependencies,
            connection_factory=tracked_factory,
            membership_lookup=fail,
        )
    )

    response = api_client.get(REQUESTS)

    assert_error(response, 503)

    assert len(opened) == 1

    with pytest.raises(sqlite3.ProgrammingError):

        opened[0].execute("SELECT 1")


def test_recovery_after_query_failure(
    api_client,
    created,
    query_dependencies,
):

    def unavailable(**kwargs):

        raise CreationDependencyError(
            "Temporary lookup failure."
        )

    override_query_dependencies(
        replace(
            query_dependencies,
            membership_lookup=unavailable,
        )
    )

    assert_error(
        api_client.get(REQUESTS),
        503,
    )

    override_query_dependencies(
        query_dependencies
    )

    response = api_client.get(REQUESTS)

    assert response.status_code == 200

    assert len(response.json()["requests"]) == 1


# --------------------------------------------------
# 11. OpenAPI contract
# --------------------------------------------------

@pytest.mark.parametrize(
    "path",
    [
        "/api/requests",
        "/api/requests/{requestId}",
        "/api/challenges/inbox",
        "/api/challenges/{challengeId}",
    ],
)
def test_retrieval_endpoint_registered(
    api_client, path
):

    response = api_client.get(
        "/openapi.json"
    )

    assert response.status_code == 200

    operation = response.json()[
        "paths"
    ][path]["get"]

    assert "200" in operation["responses"]

    assert "requestBody" not in operation


@pytest.mark.parametrize(
    "model,field",
    [
        ("MyRequestsResponse", "requests"),
        ("ChallengeInboxResponse", "challenges"),
    ],
)
def test_collection_response_schema(
    api_client, model, field
):

    schema = api_client.get(
        "/openapi.json"
    ).json()

    properties = schema[
        "components"
    ]["schemas"][model]["properties"]

    assert set(properties) == {field}

    assert properties[field]["type"] == "array"


def test_request_details_response_schema(
    api_client,
):

    schema = api_client.get(
        "/openapi.json"
    ).json()

    properties = schema[
        "components"
    ]["schemas"][
        "RequestDetailsResponse"
    ]["properties"]

    assert set(properties) == {
        "request",
        "challenge",
    }


def test_static_inbox_route_not_shadowed(
    api_client, state
):

    select_sender(state)

    response = api_client.get(INBOX)

    assert response.status_code == 200

    assert response.json() == {
        "challenges": [],
    }
