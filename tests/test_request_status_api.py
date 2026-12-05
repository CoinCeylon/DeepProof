"""DeepProof - Request Status and Early Corroboration API Tests.

Owner: Person 2
Reference: Integration Specification v5.4

Tests authoritative status retrieval, early corroboration,
policy snapshots, lifecycle boundaries and transaction safety
using independent controlled dependencies.
"""

import sqlite3

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone, timedelta

import pytest

from fastapi.testclient import TestClient

from request_management.app.main import app

from request_management.app.services import (
    lifecycle_clock,
    request_lifecycle_service,
    request_status_service as service,
)

from request_management.app.services.request_api_dependencies import (
    RequestQueryDependencies,
    RequestStatusDependencies,
    RequestPolicySnapshot,
    AcceptedCorroboration,
    AuthoritativeOutcome,
    get_authenticated_user_id,
    get_request_creation_dependencies,
    get_request_status_dependencies,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationMembership,
    CreationEligibility,
    CreationDependencyError,
)

from request_management.app.repositories.request_repository import (
    initialize_request_tables,
    get_request,
    update_request_status,
)

from request_management.app.repositories.challenge_repository import (
    initialize_challenge_tables,
    consume_challenge,
)

from request_management.app.services.request_lifecycle_service import (
    process_request_expiry,
)


START = datetime(
    2026, 11, 23, 12, 0, 0,
    tzinfo=timezone.utc,
)

REQUESTS = "/api/requests"

UNKNOWN_REQUEST = (
    "req_550e8400-e29b-41d4-a716-446655440099"
)


# --------------------------------------------------
# 1. Fixtures
# --------------------------------------------------

@pytest.fixture
def state():

    return {
        "now": START,
        "user": "alex",
        "inactive": set(),
        "missing_members": set(),
        "early_allowed": True,
        "threshold": 2,
        "policy_version": 1,
        "records": {},
        "accepted": set(),
        "outcomes": {},
        "policy_calls": [],
    }


@pytest.fixture(autouse=True)
def controlled_dependencies(monkeypatch, state):

    monkeypatch.setattr(
        lifecycle_clock,
        "_clock",
        lambda: state["now"],
    )

    monkeypatch.setattr(
        request_lifecycle_service,
        "_accepted_decision_lookup",
        lambda request_id, connection=None:
            request_id in state["accepted"],
    )


@pytest.fixture
def connection_factory(tmp_path):

    database = tmp_path / "status_api.db"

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
def membership_lookup(state):

    def lookup(
        *,
        circle_id,
        user_id,
        connection,
    ):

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
):

    return RequestQueryDependencies(
        connection_factory=connection_factory,
        membership_lookup=membership_lookup,
        requester_name_lookup=lambda **kwargs:
            "Test requester",
        sender_device_eligibility_lookup=lambda **kwargs:
            True,
    )


@pytest.fixture
def status_dependencies(
    query_dependencies,
    state,
):

    def policy_lookup(**kwargs):

        state["policy_calls"].append({
            key: value
            for key, value in kwargs.items()
            if key != "connection"
        })

        return RequestPolicySnapshot(
            policy_version=state["policy_version"],
            required_corroborations=state["threshold"],
            early_corroboration_allowed=(
                state["early_allowed"]
            ),
        )

    def corroborations_lookup(
        *,
        request_id,
        connection,
    ):

        return state["records"].get(
            request_id,
            [],
        )

    def outcome_lookup(
        *,
        request_id,
        connection,
    ):

        request = get_request(
            request_id,
            connection=connection,
        )

        outcome, reason, final = (
            state["outcomes"].get(
                request_id,
                (
                    "UNVERIFIED",
                    "AWAITING_RESPONSES",
                    False,
                ),
            )
        )

        return AuthoritativeOutcome(
            request_id=request_id,
            request_hash=request["requestHash"],
            policy_version=request["policyVersion"],
            outcome=outcome,
            reason_code=reason,
            is_final=final,
        )

    return RequestStatusDependencies(
        query_dependencies=query_dependencies,
        accepted_corroborations_lookup=(
            corroborations_lookup
        ),
        policy_snapshot_lookup=policy_lookup,
        outcome_lookup=outcome_lookup,
    )


@pytest.fixture
def api_client(
    creation_dependencies,
    status_dependencies,
    state,
):

    previous_overrides = (
        app.dependency_overrides.copy()
    )

    app.dependency_overrides[
        get_authenticated_user_id
    ] = lambda: state["user"]

    app.dependency_overrides[
        get_request_creation_dependencies
    ] = lambda: creation_dependencies

    app.dependency_overrides[
        get_request_status_dependencies
    ] = lambda: status_dependencies

    try:

        with TestClient(app) as client:

            yield client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )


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
def create(api_client, payload):

    def invoke():

        response = api_client.post(
            REQUESTS,
            json=payload,
        )

        assert response.status_code == 201, (
            response.text
        )

        return response.json()

    return invoke


@pytest.fixture
def created(create):

    return create()


def status_url(created):

    return (
        f'{REQUESTS}/{created["requestId"]}/status'
    )


def early_url(created):

    return (
        f'{REQUESTS}/{created["requestId"]}'
        '/early-corroboration'
    )


def assert_error(response, status, code=None):

    assert response.status_code == status, (
        response.text
    )

    if code is not None:

        assert response.json()["detail"]["code"] == code


def override_status_dependencies(dependencies):

    app.dependency_overrides[
        get_request_status_dependencies
    ] = lambda: dependencies


@pytest.fixture
def terminalise(
    connection_factory,
    state,
):

    def invoke(
        created,
        terminal_status,
        outcome=None,
        reason=None,
    ):

        request_id = created["requestId"]

        challenge_id = created[
            "challenge"
        ]["challengeId"]

        with closing(connection_factory()) as connection:

            connection.execute("BEGIN IMMEDIATE")

            if terminal_status == "expired":

                state["now"] = START + timedelta(
                    minutes=10
                )

                assert process_request_expiry(
                    request_id=request_id,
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

        if terminal_status == "confirmed":

            state["accepted"].add(request_id)

            default_outcome = "DIRECTLY_AUTHORISED"
            default_reason = "SENDER_CONFIRMED"

        elif terminal_status == "rejected":

            state["accepted"].add(request_id)

            default_outcome = "REJECTED"
            default_reason = "SENDER_REJECTED"

        else:

            default_outcome = "UNVERIFIED"
            default_reason = "NO_CORROBORATION"

        state["outcomes"][request_id] = (
            outcome or default_outcome,
            reason or default_reason,
            True,
        )

    return invoke


# --------------------------------------------------
# 2. Authentication and dependency availability
# --------------------------------------------------

@pytest.mark.parametrize(
    "method,suffix",
    [
        ("GET", "status"),
        ("POST", "early-corroboration"),
    ],
)
def test_missing_authentication(
    api_client, method, suffix
):

    app.dependency_overrides.pop(
        get_authenticated_user_id,
        None,
    )

    response = api_client.request(
        method,
        f"{REQUESTS}/{UNKNOWN_REQUEST}/{suffix}",
    )

    assert_error(
        response,
        401,
        "AUTHENTICATION_REQUIRED",
    )


@pytest.mark.parametrize(
    "method,suffix",
    [
        ("GET", "status"),
        ("POST", "early-corroboration"),
    ],
)
def test_missing_status_dependencies(
    api_client, method, suffix
):

    app.dependency_overrides.pop(
        get_request_status_dependencies,
        None,
    )

    response = api_client.request(
        method,
        f"{REQUESTS}/{UNKNOWN_REQUEST}/{suffix}",
    )

    assert_error(
        response,
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "identity",
    ["", "   ", None, 123],
)
def test_invalid_authenticated_identity(
    api_client,
    created,
    state,
    identity,
):

    state["user"] = identity

    assert_error(
        api_client.get(status_url(created)),
        403,
    )

    assert_error(
        api_client.post(early_url(created)),
        403,
    )


# --------------------------------------------------
# 3. Ownership and membership
# --------------------------------------------------

@pytest.mark.parametrize(
    "user",
    ["mum", "dilini", "kamal", "unknown"],
)
def test_wrong_owner_refused(
    api_client,
    created,
    state,
    snapshot,
    user,
):

    before = snapshot()

    state["user"] = user

    assert_error(
        api_client.get(status_url(created)),
        404,
        "RESOURCE_NOT_FOUND",
    )

    assert_error(
        api_client.post(early_url(created)),
        404,
        "RESOURCE_NOT_FOUND",
    )

    assert snapshot() == before


@pytest.mark.parametrize(
    "membership_state",
    ["inactive", "missing_members"],
)
def test_membership_required(
    api_client,
    created,
    state,
    membership_state,
):

    state[membership_state].add("alex")

    assert_error(
        api_client.get(status_url(created)),
        404,
        "RESOURCE_NOT_FOUND",
    )

    assert_error(
        api_client.post(early_url(created)),
        404,
        "RESOURCE_NOT_FOUND",
    )


def test_unknown_request(api_client):

    assert_error(
        api_client.get(
            f"{REQUESTS}/{UNKNOWN_REQUEST}/status"
        ),
        404,
        "RESOURCE_NOT_FOUND",
    )

    assert_error(
        api_client.post(
            f"{REQUESTS}/{UNKNOWN_REQUEST}/"
            "early-corroboration"
        ),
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
def test_malformed_request_id(
    api_client, invalid_id
):

    assert_error(
        api_client.get(
            f"{REQUESTS}/{invalid_id}/status"
        ),
        422,
    )

    assert_error(
        api_client.post(
            f"{REQUESTS}/{invalid_id}/"
            "early-corroboration"
        ),
        422,
    )


# --------------------------------------------------
# 4. Waiting status contract
# --------------------------------------------------

def test_waiting_status_success(
    api_client, created
):

    response = api_client.get(
        status_url(created)
    )

    assert response.status_code == 200, (
        response.text
    )


def test_exact_waiting_status_fields(
    api_client, created
):

    result = api_client.get(
        status_url(created)
    ).json()

    assert set(result) == {
        "requestId",
        "requestStatus",
        "challengeState",
        "serverTime",
        "expiresAt",
        "corroborationAvailableAt",
        "corroborationAvailable",
        "earlyCorroborationRequestedAt",
        "corroborationCount",
        "supportingCount",
        "concernCount",
        "requiredCorroborations",
        "policyVersion",
        "outcome",
        "reasonCode",
        "isFinal",
    }


def test_initial_waiting_status(
    api_client, created
):

    result = api_client.get(
        status_url(created)
    ).json()

    assert result == {
        "requestId": created["requestId"],
        "requestStatus": "delivered",
        "challengeState": "issued",
        "serverTime": "2026-11-23T12:00:00Z",
        "expiresAt": "2026-11-23T12:10:00Z",
        "corroborationAvailableAt":
            "2026-11-23T12:05:00Z",
        "corroborationAvailable": False,
        "earlyCorroborationRequestedAt": None,
        "corroborationCount": 0,
        "supportingCount": 0,
        "concernCount": 0,
        "requiredCorroborations": 2,
        "policyVersion": 1,
        "outcome": "UNVERIFIED",
        "reasonCode": "AWAITING_RESPONSES",
        "isFinal": False,
    }


@pytest.mark.parametrize(
    "seconds,available",
    [
        (0, False),
        (1, False),
        (299, False),
        (300, True),
        (301, True),
        (599, True),
        (600, False),
        (601, False),
        (3600, False),
    ],
)
def test_normal_corroboration_boundaries(
    api_client,
    created,
    state,
    snapshot,
    seconds,
    available,
):

    state["now"] = START + timedelta(
        seconds=seconds
    )

    before = snapshot()

    response = api_client.get(
        status_url(created)
    )

    assert response.status_code == 200

    result = response.json()

    assert result["corroborationAvailable"] is (
        available
    )

    assert result["expiresAt"] == (
        "2026-11-23T12:10:00Z"
    )

    assert result["serverTime"] == (
        state["now"].strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
    )

    assert snapshot() == before


def test_status_does_not_finalise_expired_request(
    api_client,
    created,
    state,
    snapshot,
):

    state["now"] = START + timedelta(
        minutes=11
    )

    before = snapshot()

    result = api_client.get(
        status_url(created)
    ).json()

    assert result["requestStatus"] == "delivered"

    assert result["challengeState"] == "issued"

    assert result["corroborationAvailable"] is False

    assert result["isFinal"] is False

    assert snapshot() == before


# --------------------------------------------------
# 5. Early corroboration
# --------------------------------------------------

def test_early_corroboration_success(
    api_client, created, state
):

    state["now"] = START + timedelta(
        minutes=2
    )

    response = api_client.post(
        early_url(created)
    )

    assert response.status_code == 200, (
        response.text
    )

    assert response.json() == {
        "requestId": created["requestId"],
        "earlyCorroborationRequestedAt":
            "2026-11-23T12:02:00Z",
        "corroborationAvailable": True,
        "corroborationAvailableAt":
            "2026-11-23T12:02:00Z",
        "expiresAt": "2026-11-23T12:10:00Z",
    }


@pytest.mark.parametrize(
    "seconds",
    [0, 1, 60, 120, 299],
)
def test_early_request_before_normal_unlock(
    api_client,
    created,
    state,
    seconds,
):

    state["now"] = START + timedelta(
        seconds=seconds
    )

    response = api_client.post(
        early_url(created)
    )

    assert response.status_code == 200

    result = response.json()

    assert result[
        "earlyCorroborationRequestedAt"
    ] == state["now"].strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    assert result["corroborationAvailable"] is True


@pytest.mark.parametrize(
    "seconds",
    [300, 301, 599, 600, 601, 3600],
)
def test_late_early_request_refused(
    api_client,
    created,
    state,
    snapshot,
    seconds,
):

    state["now"] = START + timedelta(
        seconds=seconds
    )

    before = snapshot()

    response = api_client.post(
        early_url(created)
    )

    assert_error(
        response,
        409,
        "LIFECYCLE_CONFLICT",
    )

    assert snapshot() == before


def test_early_request_before_issuance(
    api_client,
    created,
    state,
    snapshot,
):

    state["now"] = START - timedelta(
        seconds=1
    )

    before = snapshot()

    response = api_client.post(
        early_url(created)
    )

    assert_error(response, 409)

    assert snapshot() == before


def test_policy_denies_early_request(
    api_client,
    created,
    state,
    snapshot,
):

    state["early_allowed"] = False

    state["now"] += timedelta(minutes=2)

    before = snapshot()

    response = api_client.post(
        early_url(created)
    )

    assert_error(
        response,
        403,
        "CORROBORATION_FORBIDDEN",
    )

    assert snapshot() == before


def test_early_timestamp_persisted(
    api_client,
    created,
    state,
    connection_factory,
):

    state["now"] += timedelta(minutes=2)

    response = api_client.post(
        early_url(created)
    )

    assert response.status_code == 200

    with closing(connection_factory()) as connection:

        request = get_request(
            created["requestId"],
            connection=connection,
        )

    assert request[
        "earlyCorroborationRequestedAt"
    ] == "2026-11-23T12:02:00Z"

    assert request["requestHash"] == (
        created["requestHash"]
    )

    assert request["status"] == "delivered"


def test_early_request_preserves_deadline(
    api_client, created, state
):

    state["now"] += timedelta(minutes=2)

    result = api_client.post(
        early_url(created)
    ).json()

    assert result["expiresAt"] == (
        created["challenge"]["expiresAt"]
    )


def test_repeated_early_request_idempotent(
    api_client,
    created,
    state,
    snapshot,
):

    state["now"] += timedelta(minutes=2)

    first = api_client.post(
        early_url(created)
    )

    assert first.status_code == 200

    before = snapshot()

    state["now"] += timedelta(minutes=1)

    second = api_client.post(
        early_url(created)
    )

    assert second.status_code == 200

    assert second.json() == first.json()

    assert snapshot() == before


def test_waiting_status_reflects_early_unlock(
    api_client, created, state
):

    state["now"] += timedelta(minutes=2)

    early = api_client.post(
        early_url(created)
    )

    assert early.status_code == 200

    result = api_client.get(
        status_url(created)
    ).json()

    assert result["corroborationAvailable"] is True

    assert result[
        "earlyCorroborationRequestedAt"
    ] == early.json()[
        "earlyCorroborationRequestedAt"
    ]

    assert result[
        "corroborationAvailableAt"
    ] == "2026-11-23T12:02:00Z"


def test_early_unlock_does_not_extend_expiry(
    api_client, created, state
):

    state["now"] += timedelta(minutes=2)

    assert api_client.post(
        early_url(created)
    ).status_code == 200

    state["now"] = START + timedelta(
        minutes=10
    )

    result = api_client.get(
        status_url(created)
    ).json()

    assert result["corroborationAvailable"] is False

    assert result["expiresAt"] == (
        "2026-11-23T12:10:00Z"
    )

    assert_error(
        api_client.post(early_url(created)),
        409,
    )


# --------------------------------------------------
# 6. Client-supplied body rejection
# --------------------------------------------------

@pytest.mark.parametrize(
    "body",
    [
        {},
        {"requesterId": "alex"},
        {"requestId": "req_injected"},
        {"policyVersion": 99},
        {"earlyCorroborationAllowed": True},
        {"earlyCorroborationRequestedAt":
         "2026-11-23T12:00:00Z"},
        {"expiresAt": "2026-11-23T13:00:00Z"},
        {"outcome": "DIRECTLY_AUTHORISED"},
        {"corroborationAvailable": True},
        [],
        "unexpected",
        123,
        True,
    ],
)
def test_early_request_rejects_body(
    api_client,
    created,
    snapshot,
    body,
):

    before = snapshot()

    response = api_client.post(
        early_url(created),
        json=body,
    )

    assert_error(
        response,
        422,
        "UNEXPECTED_REQUEST_BODY",
    )

    assert snapshot() == before


def test_early_request_rejects_raw_body(
    api_client,
    created,
    snapshot,
):

    before = snapshot()

    response = api_client.post(
        early_url(created),
        content="unexpected content",
    )

    assert_error(
        response,
        422,
        "UNEXPECTED_REQUEST_BODY",
    )

    assert snapshot() == before


# --------------------------------------------------
# 7. Original policy snapshot
# --------------------------------------------------

@pytest.mark.parametrize(
    "threshold",
    [1, 2, 3, 5, 9007199254740991],
)
def test_original_policy_threshold(
    api_client,
    created,
    state,
    threshold,
):

    state["threshold"] = threshold

    response = api_client.get(
        status_url(created)
    )

    assert response.status_code == 200

    assert response.json()[
        "requiredCorroborations"
    ] == threshold


def test_policy_lookup_uses_original_context(
    api_client, created, state
):

    assert api_client.get(
        status_url(created)
    ).status_code == 200

    assert state["policy_calls"] == [
        {
            "circle_id": "circle_perera",
            "policy_version": 1,
        }
    ]


@pytest.mark.parametrize(
    "version",
    [0, 2, 99, True, "1", None],
)
def test_policy_version_mismatch(
    api_client,
    created,
    state,
    snapshot,
    version,
):

    state["policy_version"] = version

    before = snapshot()

    assert_error(
        api_client.get(status_url(created)),
        500,
        "INTERNAL_ERROR",
    )

    assert_error(
        api_client.post(early_url(created)),
        500,
        "INTERNAL_ERROR",
    )

    assert snapshot() == before


@pytest.mark.parametrize(
    "threshold",
    [
        0,
        -1,
        True,
        False,
        "2",
        2.0,
        None,
        9007199254740992,
    ],
)
def test_invalid_policy_threshold(
    api_client,
    created,
    state,
    threshold,
):

    state["threshold"] = threshold

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.post(early_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "permission",
    [None, 0, 1, "true", {}, []],
)
def test_invalid_early_permission(
    api_client,
    created,
    state,
    permission,
):

    state["early_allowed"] = permission

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.post(early_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "invalid_snapshot",
    [None, True, {}, "policy"],
)
def test_unavailable_policy_snapshot(
    api_client,
    created,
    status_dependencies,
    invalid_snapshot,
):

    override_status_dependencies(
        replace(
            status_dependencies,
            policy_snapshot_lookup=lambda **kwargs:
                invalid_snapshot,
        )
    )

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.post(early_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


# --------------------------------------------------
# 8. Accepted corroboration counting
# --------------------------------------------------

@pytest.mark.parametrize(
    "records,expected",
    [
        ([], (0, 0, 0)),
        (
            [
                AcceptedCorroboration(
                    "member_dilini",
                    "SUPPORTS_REQUEST",
                ),
            ],
            (1, 1, 0),
        ),
        (
            [
                AcceptedCorroboration(
                    "member_dilini",
                    "RAISES_CONCERN",
                ),
            ],
            (1, 0, 1),
        ),
        (
            [
                AcceptedCorroboration(
                    "member_dilini",
                    "SUPPORTS_REQUEST",
                ),
                AcceptedCorroboration(
                    "member_kamal",
                    "SUPPORTS_REQUEST",
                ),
            ],
            (2, 2, 0),
        ),
        (
            [
                AcceptedCorroboration(
                    "member_dilini",
                    "SUPPORTS_REQUEST",
                ),
                AcceptedCorroboration(
                    "member_kamal",
                    "RAISES_CONCERN",
                ),
            ],
            (2, 1, 1),
        ),
        (
            [
                AcceptedCorroboration(
                    "member_dilini",
                    "SUPPORTS_REQUEST",
                ),
                AcceptedCorroboration(
                    "member_dilini",
                    "SUPPORTS_REQUEST",
                ),
                AcceptedCorroboration(
                    "member_kamal",
                    "RAISES_CONCERN",
                ),
            ],
            (2, 1, 1),
        ),
        (
            [
                AcceptedCorroboration(
                    "member_kamal",
                    "RAISES_CONCERN",
                ),
                AcceptedCorroboration(
                    "member_kamal",
                    "RAISES_CONCERN",
                ),
            ],
            (1, 0, 1),
        ),
    ],
)
def test_distinct_accepted_counts(
    api_client,
    created,
    state,
    records,
    expected,
):

    state["now"] += timedelta(minutes=6)

    state["records"][
        created["requestId"]
    ] = records

    response = api_client.get(
        status_url(created)
    )

    assert response.status_code == 200

    result = response.json()

    assert (
        result["corroborationCount"],
        result["supportingCount"],
        result["concernCount"],
    ) == expected

    assert result["corroborationCount"] == (
        result["supportingCount"]
        + result["concernCount"]
    )


def test_threshold_does_not_create_final_outcome(
    api_client,
    created,
    state,
):

    state["now"] += timedelta(minutes=6)

    state["records"][
        created["requestId"]
    ] = [
        AcceptedCorroboration(
            "member_dilini",
            "SUPPORTS_REQUEST",
        ),
        AcceptedCorroboration(
            "member_kamal",
            "SUPPORTS_REQUEST",
        ),
    ]

    result = api_client.get(
        status_url(created)
    ).json()

    assert result["supportingCount"] == 2

    assert result["outcome"] == "UNVERIFIED"

    assert result["reasonCode"] == (
        "AWAITING_RESPONSES"
    )

    assert result["isFinal"] is False


def test_conflicting_duplicate_responses(
    api_client,
    created,
    state,
    snapshot,
):

    state["now"] += timedelta(minutes=6)

    state["records"][
        created["requestId"]
    ] = [
        AcceptedCorroboration(
            "member_dilini",
            "SUPPORTS_REQUEST",
        ),
        AcceptedCorroboration(
            "member_dilini",
            "RAISES_CONCERN",
        ),
    ]

    before = snapshot()

    assert_error(
        api_client.get(status_url(created)),
        500,
        "INTERNAL_ERROR",
    )

    assert snapshot() == before


@pytest.mark.parametrize(
    "records",
    [
        None,
        True,
        {},
        (),
        [None],
        [{}],
        ["invalid"],
        [
            AcceptedCorroboration(
                "", "SUPPORTS_REQUEST"
            )
        ],
        [
            AcceptedCorroboration(
                "   ", "SUPPORTS_REQUEST"
            )
        ],
        [
            AcceptedCorroboration(
                123, "SUPPORTS_REQUEST"
            )
        ],
        [
            AcceptedCorroboration(
                "member_dilini", "CONFIRMED"
            )
        ],
        [
            AcceptedCorroboration(
                "member_dilini", None
            )
        ],
    ],
)
def test_invalid_corroboration_records(
    api_client,
    created,
    state,
    records,
):

    state["records"][
        created["requestId"]
    ] = records

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


def test_counts_are_request_specific(
    api_client,
    create,
    state,
):

    first = create()
    second = create()

    state["now"] += timedelta(minutes=6)

    state["records"][
        first["requestId"]
    ] = [
        AcceptedCorroboration(
            "member_dilini",
            "SUPPORTS_REQUEST",
        ),
    ]

    first_result = api_client.get(
        status_url(first)
    ).json()

    second_result = api_client.get(
        status_url(second)
    ).json()

    assert first_result["corroborationCount"] == 1

    assert second_result["corroborationCount"] == 0


# --------------------------------------------------
# 9. Authoritative outcomes
# --------------------------------------------------

@pytest.mark.parametrize(
    "terminal_status,outcome,reason",
    [
        (
            "confirmed",
            "DIRECTLY_AUTHORISED",
            "SENDER_CONFIRMED",
        ),
        (
            "rejected",
            "REJECTED",
            "SENDER_REJECTED",
        ),
    ],
)
def test_direct_terminal_outcomes(
    api_client,
    created,
    terminalise,
    terminal_status,
    outcome,
    reason,
):

    terminalise(
        created,
        terminal_status,
    )

    response = api_client.get(
        status_url(created)
    )

    assert response.status_code == 200

    result = response.json()

    assert result["requestStatus"] == (
        terminal_status
    )

    assert result["challengeState"] == "used"

    assert result["outcome"] == outcome

    assert result["reasonCode"] == reason

    assert result["isFinal"] is True

    assert result["corroborationAvailable"] is False


@pytest.mark.parametrize(
    "terminal_status",
    ["confirmed", "rejected", "expired"],
)
def test_terminal_request_refuses_early_request(
    api_client,
    created,
    terminalise,
    snapshot,
    terminal_status,
):

    terminalise(
        created,
        terminal_status,
    )

    before = snapshot()

    assert_error(
        api_client.post(early_url(created)),
        409,
        "LIFECYCLE_CONFLICT",
    )

    assert snapshot() == before


@pytest.mark.parametrize(
    "terminal_status",
    ["confirmed", "rejected"],
)
def test_historical_direct_outcome_preserved(
    api_client,
    created,
    state,
    terminalise,
    terminal_status,
):

    terminalise(
        created,
        terminal_status,
    )

    original = api_client.get(
        status_url(created)
    ).json()

    state["now"] = START + timedelta(
        days=1
    )

    later = api_client.get(
        status_url(created)
    ).json()

    for field in (
        "outcome",
        "reasonCode",
        "isFinal",
        "requestStatus",
        "challengeState",
    ):

        assert later[field] == original[field]


@pytest.mark.parametrize(
    "outcome,reason,responses",
    [
        (
            "CORROBORATED_NOT_AUTHORISED",
            "THRESHOLD_MET",
            ["SUPPORTS_REQUEST", "SUPPORTS_REQUEST"],
        ),
        (
            "UNVERIFIED",
            "CORROBORATION_CONFLICT",
            ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
        ),
        (
            "UNVERIFIED",
            "CORROBORATION_CONCERN",
            ["RAISES_CONCERN"],
        ),
        (
            "UNVERIFIED",
            "THRESHOLD_NOT_MET",
            ["SUPPORTS_REQUEST"],
        ),
        (
            "UNVERIFIED",
            "NO_CORROBORATION",
            [],
        ),
    ],
)
def test_authoritative_expiry_outcomes(
    api_client,
    created,
    state,
    terminalise,
    outcome,
    reason,
    responses,
):

    state["records"][
        created["requestId"]
    ] = [
        AcceptedCorroboration(
            f"member_{index}",
            response,
        )
        for index, response in enumerate(responses)
    ]

    terminalise(
        created,
        "expired",
        outcome=outcome,
        reason=reason,
    )

    response = api_client.get(
        status_url(created)
    )

    assert response.status_code == 200

    result = response.json()

    assert result["requestStatus"] == "expired"

    assert result["challengeState"] == "expired"

    assert result["outcome"] == outcome

    assert result["reasonCode"] == reason

    assert result["isFinal"] is True

    assert result["corroborationAvailable"] is False

    assert result["corroborationCount"] == (
        len(responses)
    )


def test_expired_request_awaiting_finalisation(
    api_client,
    created,
    state,
    terminalise,
):

    terminalise(created, "expired")

    state["outcomes"][
        created["requestId"]
    ] = (
        "UNVERIFIED",
        "AWAITING_RESPONSES",
        False,
    )

    response = api_client.get(
        status_url(created)
    )

    assert response.status_code == 200

    assert response.json()["isFinal"] is False


# --------------------------------------------------
# 10. Invalid outcome dependencies
# --------------------------------------------------

@pytest.mark.parametrize(
    "invalid_outcome",
    [None, {}, True, "UNVERIFIED"],
)
def test_unavailable_authoritative_outcome(
    api_client,
    created,
    status_dependencies,
    invalid_outcome,
):

    override_status_dependencies(
        replace(
            status_dependencies,
            outcome_lookup=lambda **kwargs:
                invalid_outcome,
        )
    )

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_id", UNKNOWN_REQUEST),
        ("request_hash", "f" * 64),
        ("policy_version", 2),
        ("policy_version", True),
        ("policy_version", "1"),
    ],
)
def test_outcome_binding_mismatch(
    api_client,
    created,
    status_dependencies,
    field,
    value,
):

    original = status_dependencies.outcome_lookup

    def invalid(**kwargs):

        return replace(
            original(**kwargs),
            **{field: value},
        )

    override_status_dependencies(
        replace(
            status_dependencies,
            outcome_lookup=invalid,
        )
    )

    assert_error(
        api_client.get(status_url(created)),
        500,
        "INTERNAL_ERROR",
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("is_final", None),
        ("is_final", 0),
        ("is_final", 1),
        ("is_final", "false"),
        ("outcome", "AUTHORISED"),
        ("outcome", None),
        ("reason_code", ""),
        ("reason_code", "   "),
        ("reason_code", None),
        ("reason_code", 123),
    ],
)
def test_malformed_authoritative_outcome(
    api_client,
    created,
    status_dependencies,
    field,
    value,
):

    original = status_dependencies.outcome_lookup

    def invalid(**kwargs):

        return replace(
            original(**kwargs),
            **{field: value},
        )

    override_status_dependencies(
        replace(
            status_dependencies,
            outcome_lookup=invalid,
        )
    )

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "outcome,reason,final",
    [
        (
            "DIRECTLY_AUTHORISED",
            "SENDER_CONFIRMED",
            False,
        ),
        (
            "REJECTED",
            "SENDER_REJECTED",
            False,
        ),
        (
            "UNVERIFIED",
            "NO_CORROBORATION",
            False,
        ),
        (
            "DIRECTLY_AUTHORISED",
            "SENDER_CONFIRMED",
            True,
        ),
        (
            "CORROBORATED_NOT_AUTHORISED",
            "THRESHOLD_MET",
            True,
        ),
        (
            "UNVERIFIED",
            "NO_CORROBORATION",
            True,
        ),
    ],
)
def test_invalid_active_request_outcome(
    api_client,
    created,
    state,
    outcome,
    reason,
    final,
):

    state["outcomes"][
        created["requestId"]
    ] = (
        outcome,
        reason,
        final,
    )

    assert_error(
        api_client.get(status_url(created)),
        500,
        "INTERNAL_ERROR",
    )


@pytest.mark.parametrize(
    "terminal_status,outcome,reason,final",
    [
        (
            "confirmed",
            "REJECTED",
            "SENDER_REJECTED",
            True,
        ),
        (
            "confirmed",
            "DIRECTLY_AUTHORISED",
            "WRONG_REASON",
            True,
        ),
        (
            "confirmed",
            "UNVERIFIED",
            "AWAITING_RESPONSES",
            False,
        ),
        (
            "rejected",
            "DIRECTLY_AUTHORISED",
            "SENDER_CONFIRMED",
            True,
        ),
        (
            "rejected",
            "REJECTED",
            "WRONG_REASON",
            True,
        ),
        (
            "rejected",
            "UNVERIFIED",
            "AWAITING_RESPONSES",
            False,
        ),
        (
            "expired",
            "DIRECTLY_AUTHORISED",
            "SENDER_CONFIRMED",
            True,
        ),
        (
            "expired",
            "REJECTED",
            "SENDER_REJECTED",
            True,
        ),

        # B4.3 - Invalid final outcome reason combinations
        (
            "expired",
            "CORROBORATED_NOT_AUTHORISED",
            "SENDER_CONFIRMED",
            True,
        ),
        (
            "expired",
            "CORROBORATED_NOT_AUTHORISED",
            "NO_CORROBORATION",
            True,
        ),
        (
            "expired",
            "CORROBORATED_NOT_AUTHORISED",
            "AWAITING_RESPONSES",
            True,
        ),
        (
            "expired",
            "CORROBORATED_NOT_AUTHORISED",
            "UNKNOWN_REASON",
            True,
        ),
        (
            "expired",
            "UNVERIFIED",
            "THRESHOLD_MET",
            True,
        ),
        (
            "expired",
            "UNVERIFIED",
            "SENDER_REJECTED",
            True,
        ),
        (
            "expired",
            "UNVERIFIED",
            "AWAITING_RESPONSES",
            True,
        ),
        (
            "expired",
            "UNVERIFIED",
            "UNKNOWN_REASON",
            True,
        ),
    ],
)
def test_terminal_outcome_mismatch(
    api_client,
    created,
    state,
    terminalise,
    snapshot,
    terminal_status,
    outcome,
    reason,
    final,
):

    terminalise(
        created,
        terminal_status,
    )

    state["outcomes"][
        created["requestId"]
    ] = (
        outcome,
        reason,
        final,
    )

    before = snapshot()

    assert_error(
        api_client.get(status_url(created)),
        500,
        "INTERNAL_ERROR",
    )

    assert snapshot() == before


# --------------------------------------------------
# 11. Dependency failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "dependency",
    [
        "policy_snapshot_lookup",
        "accepted_corroborations_lookup",
        "outcome_lookup",
    ],
)
def test_authoritative_dependency_failure(
    api_client,
    created,
    status_dependencies,
    dependency,
):

    def unavailable(**kwargs):

        raise CreationDependencyError(
            "Simulated dependency failure."
        )

    override_status_dependencies(
        replace(
            status_dependencies,
            **{dependency: unavailable},
        )
    )

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "invalid_result",
    [None, 0, 1, "true", {}],
)
def test_invalid_accepted_decision_lookup(
    api_client,
    created,
    monkeypatch,
    invalid_result,
):

    monkeypatch.setattr(
        request_lifecycle_service,
        "_accepted_decision_lookup",
        lambda *args, **kwargs:
            invalid_result,
    )

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.post(early_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


def test_missing_accepted_decision_lookup(
    api_client,
    created,
    monkeypatch,
):

    monkeypatch.setattr(
        request_lifecycle_service,
        "_accepted_decision_lookup",
        None,
    )

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.post(early_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


def test_inconsistent_accepted_decision_state(
    api_client,
    created,
    state,
):

    state["accepted"].add(
        created["requestId"]
    )

    assert_error(
        api_client.get(status_url(created)),
        500,
        "INTERNAL_ERROR",
    )

    assert_error(
        api_client.post(early_url(created)),
        500,
        "INTERNAL_ERROR",
    )


def test_database_unavailable(
    api_client,
    created,
    status_dependencies,
):

    def unavailable():

        raise sqlite3.OperationalError(
            "Simulated database failure."
        )

    modified_query = replace(
        status_dependencies.query_dependencies,
        connection_factory=unavailable,
    )

    override_status_dependencies(
        replace(
            status_dependencies,
            query_dependencies=modified_query,
        )
    )

    assert_error(
        api_client.get(status_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert_error(
        api_client.post(early_url(created)),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


# --------------------------------------------------
# 12. Read-only and atomic transaction protection
# --------------------------------------------------

def test_status_is_read_only(
    api_client,
    created,
    snapshot,
):

    before = snapshot()

    assert api_client.get(
        status_url(created)
    ).status_code == 200

    assert snapshot() == before


def test_status_dependency_cannot_write(
    api_client,
    created,
    status_dependencies,
    snapshot,
):

    before = snapshot()

    original = status_dependencies.policy_snapshot_lookup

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

        return original(**kwargs)

    override_status_dependencies(
        replace(
            status_dependencies,
            policy_snapshot_lookup=attempted_write,
        )
    )

    assert_error(
        api_client.get(status_url(created)),
        503,
    )

    assert snapshot() == before


def test_status_uses_read_transaction(
    api_client,
    created,
    status_dependencies,
):

    original = status_dependencies.policy_snapshot_lookup

    def inspect_connection(**kwargs):

        connection = kwargs["connection"]

        assert connection.in_transaction

        assert connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0] == 1

        return original(**kwargs)

    override_status_dependencies(
        replace(
            status_dependencies,
            policy_snapshot_lookup=inspect_connection,
        )
    )

    assert api_client.get(
        status_url(created)
    ).status_code == 200


def test_early_request_uses_write_transaction(
    api_client,
    created,
    status_dependencies,
):

    original = status_dependencies.policy_snapshot_lookup

    def inspect_connection(**kwargs):

        connection = kwargs["connection"]

        assert connection.in_transaction

        assert connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0] == 0

        assert connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0] == 1

        return original(**kwargs)

    override_status_dependencies(
        replace(
            status_dependencies,
            policy_snapshot_lookup=inspect_connection,
        )
    )

    assert api_client.post(
        early_url(created)
    ).status_code == 200


def test_early_request_rolls_back_after_write_failure(
    api_client,
    created,
    state,
    snapshot,
    monkeypatch,
):

    state["now"] += timedelta(minutes=2)

    before = snapshot()

    original = service.request_early_corroboration

    def fail_after_write(**kwargs):

        original(**kwargs)

        raise sqlite3.OperationalError(
            "Simulated failure after timestamp write."
        )

    monkeypatch.setattr(
        service,
        "request_early_corroboration",
        fail_after_write,
    )

    response = api_client.post(
        early_url(created)
    )

    assert_error(
        response,
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert snapshot() == before


def test_response_validation_failure_rolls_back(
    api_client,
    created,
    snapshot,
    monkeypatch,
):

    before = snapshot()

    original = service.request_early_corroboration

    def invalid_response(**kwargs):

        result = original(**kwargs)

        result["expiresAt"] = "invalid"

        return result

    monkeypatch.setattr(
        service,
        "request_early_corroboration",
        invalid_response,
    )

    response = api_client.post(
        early_url(created)
    )

    assert_error(
        response,
        500,
        "INTERNAL_ERROR",
    )

    assert snapshot() == before


def test_recovery_after_early_transaction_failure(
    api_client,
    created,
    snapshot,
    monkeypatch,
):

    before = snapshot()

    original = service.request_early_corroboration

    def fail_after_write(**kwargs):

        original(**kwargs)

        raise sqlite3.OperationalError(
            "Temporary write failure."
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            service,
            "request_early_corroboration",
            fail_after_write,
        )

        assert_error(
            api_client.post(early_url(created)),
            503,
        )

        assert snapshot() == before

    response = api_client.post(
        early_url(created)
    )

    assert response.status_code == 200


def test_unexpected_error_does_not_leak_details(
    api_client,
    created,
    status_dependencies,
):

    def fail(**kwargs):

        raise RuntimeError(
            "PRIVATE_STATUS_ERROR_DETAILS"
        )

    override_status_dependencies(
        replace(
            status_dependencies,
            outcome_lookup=fail,
        )
    )

    response = api_client.get(
        status_url(created)
    )

    assert_error(
        response,
        500,
        "INTERNAL_ERROR",
    )

    assert "PRIVATE_STATUS_ERROR_DETAILS" not in (
        response.text
    )


# --------------------------------------------------
# 13. OpenAPI and existing application routes
# --------------------------------------------------

@pytest.mark.parametrize(
    "path,method",
    [
        (
            "/api/requests/{requestId}/status",
            "get",
        ),
        (
            "/api/requests/{requestId}/early-corroboration",
            "post",
        ),
    ],
)
def test_status_endpoints_registered(
    api_client, path, method
):

    response = api_client.get(
        "/openapi.json"
    )

    assert response.status_code == 200

    operation = response.json()[
        "paths"
    ][path][method]

    assert "200" in operation["responses"]

    assert "requestBody" not in operation


def test_waiting_status_openapi_schema(
    api_client,
):

    schema = api_client.get(
        "/openapi.json"
    ).json()

    properties = schema[
        "components"
    ]["schemas"][
        "WaitingStatusResponse"
    ]["properties"]

    assert set(properties) == {
        "requestId",
        "requestStatus",
        "challengeState",
        "serverTime",
        "expiresAt",
        "corroborationAvailableAt",
        "corroborationAvailable",
        "earlyCorroborationRequestedAt",
        "corroborationCount",
        "supportingCount",
        "concernCount",
        "requiredCorroborations",
        "policyVersion",
        "outcome",
        "reasonCode",
        "isFinal",
    }


def test_early_response_openapi_schema(
    api_client,
):

    schema = api_client.get(
        "/openapi.json"
    ).json()

    properties = schema[
        "components"
    ]["schemas"][
        "EarlyCorroborationResponse"
    ]["properties"]

    assert set(properties) == {
        "requestId",
        "earlyCorroborationRequestedAt",
        "corroborationAvailable",
        "corroborationAvailableAt",
        "expiresAt",
    }


def test_all_person_two_routes_preserved(
    api_client,
):

    schema = api_client.get(
        "/openapi.json"
    ).json()

    routes = [
        ("/api/requests", "post"),
        ("/api/requests", "get"),
        ("/api/requests/{requestId}", "get"),
        ("/api/challenges/inbox", "get"),
        ("/api/challenges/{challengeId}", "get"),
        ("/api/requests/{requestId}/status", "get"),
        (
            "/api/requests/{requestId}/early-corroboration",
            "post",
        ),
        ("/api/receipts/verify", "post"),
    ]

    for path, method in routes:

        assert method in schema["paths"][path]


def test_existing_health_endpoint(
    api_client,
):

    response = api_client.get("/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok",
        "service": "deepProof-receipt-verification",
    }



# --------------------------------------------------
# Cancelled request status and integrity
# --------------------------------------------------

from request_management.app.models.request import (
    RequestCancellation,
)

from request_management.app.models.request_api import (
    WaitingStatusResponse,
)

from request_management.app.repositories.cancellation_repository import (
    persist_request_cancellation,
)

from pydantic import ValidationError


@pytest.fixture
def cancelled_request(
    created,
    state,
    connection_factory,
    status_dependencies,
):

    state["now"] = START + timedelta(minutes=3)

    metadata = RequestCancellation(
        requestId=created["requestId"],
        cancelledAt="2026-11-23T12:03:00Z",
        cancelledBy="alex",
        cancellationPolicyDecisionId=(
            "policy_decision_001"
        ),
    )

    with closing(connection_factory()) as connection:

        connection.execute("BEGIN IMMEDIATE")

        persist_request_cancellation(
            metadata,
            connection=connection,
        )

        connection.commit()

    override_status_dependencies(
        replace(
            status_dependencies,
            cancellation_finalisation_lookup=(
                lambda **kwargs: None
            ),
        )
    )

    return created


def test_cancelled_status_success(
    api_client,
    cancelled_request,
):

    response = api_client.get(
        status_url(cancelled_request)
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["requestStatus"] == "cancelled"
    assert result["challengeState"] == "cancelled"
    assert result["outcome"] is None
    assert result["reasonCode"] == "REQUEST_CANCELLED"
    assert result["isFinal"] is True
    assert result["corroborationAvailable"] is False


@pytest.mark.parametrize(
    "minutes",
    [3, 5, 9, 10, 11, 60, 1440],
)
def test_cancelled_status_remains_terminal(
    api_client,
    cancelled_request,
    state,
    snapshot,
    minutes,
):

    state["now"] = START + timedelta(
        minutes=minutes
    )

    before = snapshot()

    response = api_client.get(
        status_url(cancelled_request)
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["requestStatus"] == "cancelled"
    assert result["challengeState"] == "cancelled"
    assert result["outcome"] is None
    assert result["isFinal"] is True
    assert result["corroborationAvailable"] is False

    assert snapshot() == before


def test_cancelled_status_preserves_counts(
    api_client,
    cancelled_request,
    state,
):

    state["records"][
        cancelled_request["requestId"]
    ] = [
        AcceptedCorroboration(
            "member_dilini",
            "SUPPORTS_REQUEST",
        ),
        AcceptedCorroboration(
            "member_kamal",
            "RAISES_CONCERN",
        ),
    ]

    response = api_client.get(
        status_url(cancelled_request)
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["corroborationCount"] == 2
    assert result["supportingCount"] == 1
    assert result["concernCount"] == 1
    assert result["outcome"] is None


def test_cancelled_status_requires_finalisation_lookup(
    api_client,
    cancelled_request,
    status_dependencies,
):

    override_status_dependencies(
        replace(
            status_dependencies,
            cancellation_finalisation_lookup=None,
        )
    )

    assert_error(
        api_client.get(
            status_url(cancelled_request)
        ),
        503,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.parametrize(
    "finalisation",
    [{}, False, True, "invalid", {"outcome": "UNVERIFIED"}],
)
def test_cancelled_status_refuses_finalisation(
    api_client,
    cancelled_request,
    status_dependencies,
    snapshot,
    finalisation,
):

    override_status_dependencies(
        replace(
            status_dependencies,
            cancellation_finalisation_lookup=(
                lambda **kwargs: finalisation
            ),
        )
    )

    before = snapshot()

    assert_error(
        api_client.get(
            status_url(cancelled_request)
        ),
        500,
        "INTERNAL_ERROR",
    )

    assert snapshot() == before


def test_cancelled_status_refuses_early_corroboration(
    api_client,
    cancelled_request,
    snapshot,
):

    before = snapshot()

    assert_error(
        api_client.post(
            early_url(cancelled_request)
        ),
        409,
        "LIFECYCLE_CONFLICT",
    )

    assert snapshot() == before


def test_cancelled_status_requires_metadata(
    api_client,
    cancelled_request,
    monkeypatch,
):

    from request_management.app.services import cancellation_service

    monkeypatch.setattr(
        cancellation_service,
        "get_request_cancellation",
        lambda *args, **kwargs: None,
    )

    assert_error(
        api_client.get(
            status_url(cancelled_request)
        ),
        500,
        "INTERNAL_ERROR",
    )


def test_cancelled_status_skips_outcome_lookup(
    api_client,
    cancelled_request,
    status_dependencies,
):

    def forbidden_lookup(**kwargs):

        pytest.fail(
            "Cancelled status must not resolve "
            "a verification outcome."
        )

    override_status_dependencies(
        replace(
            status_dependencies,
            outcome_lookup=forbidden_lookup,
            cancellation_finalisation_lookup=(
                lambda **kwargs: None
            ),
        )
    )

    response = api_client.get(
        status_url(cancelled_request)
    )

    assert response.status_code == 200, response.text
    assert response.json()["outcome"] is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("outcome", "UNVERIFIED"),
        ("reasonCode", "AWAITING_RESPONSES"),
        ("isFinal", False),
        ("corroborationAvailable", True),
        ("challengeState", "issued"),
        ("requestStatus", "delivered"),
    ],
)
def test_cancelled_response_model_invariants(
    api_client,
    cancelled_request,
    field,
    value,
):

    response = api_client.get(
        status_url(cancelled_request)
    )

    assert response.status_code == 200, response.text

    result = response.json()

    result[field] = value

    with pytest.raises(ValidationError):

        WaitingStatusResponse.model_validate(
            result
        )


def test_active_status_cannot_have_null_outcome(
    api_client,
    created,
):

    response = api_client.get(
        status_url(created)
    )

    assert response.status_code == 200, response.text

    result = response.json()

    result["outcome"] = None

    with pytest.raises(ValidationError):

        WaitingStatusResponse.model_validate(
            result
        )



# --------------------------------------------------
# I4.2 - Strict early corroboration body validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "body",
    [
        b" ",
        b"\t",
        b"\n",
        b"\r\n",
        b" \t\r\n ",
    ],
)
def test_early_corroboration_rejects_whitespace_body(
    api_client,
    created,
    body,
):

    response = api_client.post(
        f"/api/requests/{created['requestId']}"
        "/early-corroboration",
        content=body,
    )

    assert response.status_code == 422, response.text

    assert response.json()["detail"]["code"] == (
        "UNEXPECTED_REQUEST_BODY"
    )
