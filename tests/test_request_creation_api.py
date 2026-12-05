
"""DeepProof - Request Creation API Tests.

Owner: Person 2
Reference: Integration Specification v5.4

Tests the actual request creation endpoint using
independent, controlled dependency fixtures.
"""

import sqlite3

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from fastapi.testclient import TestClient

from request_management.app.main import app

from request_management.app.models.request import StoredRequest

from request_management.app.services import (
    lifecycle_clock,
    request_creation_service,
)

from request_management.app.services.request_api_dependencies import (
    get_authenticated_user_id,
    get_request_creation_dependencies,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationMembership,
    CreationEligibility,
    CreationDependencyError,
)

from request_management.app.services.request_locking_service import (
    verify_request_integrity,
)

from request_management.app.repositories.request_repository import (
    initialize_request_tables,
    get_request,
)

from request_management.app.repositories.challenge_repository import (
    initialize_challenge_tables,
    get_challenge_for_request,
)


URL = "/api/requests"

START = datetime(
    2026, 11, 23, 12, 0, 0,
    tzinfo=timezone.utc,
)


# --------------------------------------------------
# 1. Fixtures
# --------------------------------------------------

@pytest.fixture(autouse=True)
def controlled_clock(monkeypatch):

    monkeypatch.setattr(
        lifecycle_clock,
        "_clock",
        lambda: START,
    )


@pytest.fixture
def connection_factory(tmp_path):

    database = tmp_path / "creation_api.db"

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
def counts(connection_factory):

    def retrieve():

        with closing(connection_factory()) as connection:

            return (
                connection.execute(
                    "SELECT COUNT(*) FROM requests"
                ).fetchone()[0],
                connection.execute(
                    "SELECT COUNT(*) FROM challenges"
                ).fetchone()[0],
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
def state():

    return {
        "user": "alex",
        "inactive": set(),
        "eligible": True,
        "membership_calls": [],
        "eligibility_calls": [],
    }


@pytest.fixture
def dependencies(connection_factory, state):

    def membership_lookup(
        *,
        circle_id,
        user_id,
        connection,
    ):

        state["membership_calls"].append({
            "circle_id": circle_id,
            "user_id": user_id,
            "in_transaction": (
                connection is not None
            ),
        })

        if (
            circle_id != "circle_perera"
            or user_id not in {
                "alex", "mum", "dilini", "kamal"
            }
        ):

            return None

        return CreationMembership(
            member_id=f"member_perera_{user_id}",
            user_id=user_id,
            circle_id=circle_id,
            active=user_id not in state["inactive"],
        )

    def eligibility_lookup(**kwargs):

        state["eligibility_calls"].append(
            kwargs.copy()
        )

        return CreationEligibility(
            eligible=state["eligible"],
            reason_code=(
                "ELIGIBLE"
                if state["eligible"]
                else "NO_TRUSTED_DEVICE"
            ),
            policy_version=1,
        )

    return CreationDependencies(
        connection_factory=connection_factory,
        membership_lookup=membership_lookup,
        eligibility_lookup=eligibility_lookup,
        allowed_request_types={"money", "other"},
        supported_currencies={"USD", "LKR"},
        recipient_required_types={"money"},
    )


@pytest.fixture
def api_client(dependencies, state):

    previous_overrides = (
        app.dependency_overrides.copy()
    )

    app.dependency_overrides[
        get_authenticated_user_id
    ] = lambda: state["user"]

    app.dependency_overrides[
        get_request_creation_dependencies
    ] = lambda: dependencies

    try:

        with TestClient(app) as client:

            yield client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )


def assert_error(response, status, code=None):

    assert response.status_code == status, (
        response.text
    )

    if code is not None:

        assert response.json()["detail"]["code"] == code


# --------------------------------------------------
# 2. Authentication and dependency availability
# --------------------------------------------------

def test_missing_authentication(
    api_client, payload, counts
):

    app.dependency_overrides.pop(
        get_authenticated_user_id,
        None,
    )

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        401,
        "AUTHENTICATION_REQUIRED",
    )

    assert response.headers[
        "www-authenticate"
    ] == "Bearer"

    assert counts() == (0, 0)


def test_unverified_bearer_token(
    api_client, payload, counts
):

    app.dependency_overrides.pop(
        get_authenticated_user_id,
        None,
    )

    response = api_client.post(
        URL,
        json=payload,
        headers={
            "Authorization": "Bearer unverified-token",
        },
    )

    assert_error(
        response,
        503,
        "AUTHENTICATION_UNAVAILABLE",
    )

    assert counts() == (0, 0)


def test_missing_creation_dependencies(
    api_client, payload, counts
):

    app.dependency_overrides.pop(
        get_request_creation_dependencies,
        None,
    )

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert counts() == (0, 0)


# --------------------------------------------------
# 3. Successful creation and persistence
# --------------------------------------------------

def test_successful_creation(
    api_client, payload, counts
):

    response = api_client.post(
        URL,
        json=payload,
    )

    assert response.status_code == 201, response.text

    assert counts() == (1, 1)


def test_exact_creation_response(
    api_client, payload
):

    response = api_client.post(
        URL,
        json=payload,
    )

    assert response.status_code == 201

    result = response.json()

    assert set(result) == {
        "requestId",
        "requestHash",
        "policyVersion",
        "status",
        "createdAt",
        "challenge",
    }

    assert set(result["challenge"]) == {
        "challengeId",
        "issuedAt",
        "expiresAt",
        "state",
    }


def test_creation_response_states(
    api_client, payload
):

    result = api_client.post(
        URL,
        json=payload,
    ).json()

    assert result["status"] == "delivered"

    assert result["challenge"]["state"] == "issued"

    assert result["policyVersion"] == 1


def test_creation_response_timestamps(
    api_client, payload
):

    result = api_client.post(
        URL,
        json=payload,
    ).json()

    assert result["createdAt"] == (
        "2026-11-23T12:00:00Z"
    )

    assert result["challenge"]["issuedAt"] == (
        result["createdAt"]
    )

    assert result["challenge"]["expiresAt"] == (
        "2026-11-23T12:10:00Z"
    )


def test_creation_response_matches_database(
    api_client,
    payload,
    connection_factory,
):

    result = api_client.post(
        URL,
        json=payload,
    ).json()

    with closing(connection_factory()) as connection:

        request = get_request(
            result["requestId"],
            connection=connection,
        )

        challenge = get_challenge_for_request(
            result["requestId"],
            connection=connection,
        )

    assert request is not None
    assert challenge is not None

    assert request["requestHash"] == result["requestHash"]

    assert request["status"] == "delivered"

    assert challenge["state"] == "issued"

    assert challenge["requestId"] == request["requestId"]

    assert challenge["requestHash"] == request["requestHash"]

    assert challenge["challengeId"] == (
        result["challenge"]["challengeId"]
    )


def test_persisted_request_integrity(
    api_client,
    payload,
    connection_factory,
):

    result = api_client.post(
        URL,
        json=payload,
    ).json()

    with closing(connection_factory()) as connection:

        request = get_request(
            result["requestId"],
            connection=connection,
        )

    stored = StoredRequest.model_validate(request)

    assert verify_request_integrity(stored)


def test_authenticated_requester_is_persisted(
    api_client,
    payload,
    connection_factory,
):

    result = api_client.post(
        URL,
        json=payload,
    ).json()

    with closing(connection_factory()) as connection:

        request = get_request(
            result["requestId"],
            connection=connection,
        )

    assert request["requesterId"] == "alex"

    assert request["expectedSenderId"] == "mum"


def test_independent_requests_have_unique_ids(
    api_client, payload, counts
):

    first = api_client.post(
        URL,
        json=payload,
    )

    second = api_client.post(
        URL,
        json=payload,
    )

    assert first.status_code == 201
    assert second.status_code == 201

    first = first.json()
    second = second.json()

    assert first["requestId"] != second["requestId"]

    assert first["requestHash"] != second["requestHash"]

    assert first["challenge"]["challengeId"] != (
        second["challenge"]["challengeId"]
    )

    assert counts() == (2, 2)


def test_non_monetary_request(
    api_client, payload, counts
):

    payload["requestType"] = "other"

    for field in (
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ):

        payload[field] = None

    response = api_client.post(
        URL,
        json=payload,
    )

    assert response.status_code == 201, response.text

    assert counts() == (1, 1)


# --------------------------------------------------
# 4. Backend-owned field injection
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("requesterId", "kamal"),
        ("requestId", "req_injected"),
        ("requestHash", "a" * 64),
        ("schemaVersion", "1.1"),
        ("policyVersion", 99),
        ("createdAt", "2026-11-23T11:00:00Z"),
        ("status", "confirmed"),
        ("challengeId", "ch_injected"),
        ("challengeCommitment", "b" * 64),
        ("expiresAt", "2026-11-23T13:00:00Z"),
        ("earlyCorroborationRequestedAt",
         "2026-11-23T12:00:00Z"),
        ("outcome", "DIRECTLY_AUTHORISED"),
        ("isFinal", True),
        ("unexpectedField", "unexpected"),
    ],
)
def test_backend_owned_field_injection(
    api_client,
    payload,
    counts,
    field,
    value,
):

    payload[field] = value

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(response, 422)

    assert counts() == (0, 0)


# --------------------------------------------------
# 5. Strict input validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("amountMinor", "485000"),
        ("amountMinor", 485000.0),
        ("amountMinor", True),
        ("amountMinor", False),
        ("amountMinor", 0),
        ("amountMinor", -1),
        ("amountMinor", 9007199254740992),
        ("description", ""),
        ("description", "   "),
        ("description", "x" * 281),
        ("description", 123),
        ("channel", "unsupported"),
        ("circleId", ""),
        ("circleId", "   "),
        ("expectedSenderId", ""),
        ("expectedSenderId", "   "),
        ("requestType", ""),
        ("currency", 123),
        ("recipientName", 123),
        ("destinationAccount", 123),
    ],
)
def test_invalid_input(
    api_client,
    payload,
    counts,
    field,
    value,
):

    payload[field] = value

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(response, 422)

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "field",
    [
        "circleId",
        "expectedSenderId",
        "channel",
        "requestType",
        "description",
    ],
)
def test_missing_required_input(
    api_client,
    payload,
    counts,
    field,
):

    payload.pop(field)

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(response, 422)

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "body",
    [
        [],
        "invalid",
        123,
        True,
    ],
)
def test_invalid_json_body(
    api_client, counts, body
):

    response = api_client.post(
        URL,
        json=body,
    )

    assert_error(response, 422)

    assert counts() == (0, 0)


def test_malformed_json(
    api_client, counts
):

    response = api_client.post(
        URL,
        content='{"circleId":',
        headers={
            "Content-Type": "application/json",
        },
    )

    assert_error(response, 422)

    assert counts() == (0, 0)


# --------------------------------------------------
# 6. Business validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("expectedSenderId", "alex"),
        ("requestType", "unsupported"),
        ("currency", "XYZ"),
        ("amountMinor", None),
        ("currency", None),
        ("recipientName", None),
        ("destinationAccount", None),
    ],
)
def test_business_validation_failure(
    api_client,
    payload,
    counts,
    field,
    value,
):

    payload[field] = value

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        422,
        "REQUEST_VALIDATION_FAILED",
    )

    assert field in response.json()[
        "detail"
    ]["fieldErrors"]

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "field,value",
    [
        ("amountMinor", 485000),
        ("currency", "USD"),
        ("recipientName", "Northbridge Supplies"),
        ("destinationAccount", "example-account"),
    ],
)
def test_non_monetary_request_with_money_fields(
    api_client,
    payload,
    counts,
    field,
    value,
):

    payload["requestType"] = "other"

    for monetary_field in (
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ):

        payload[monetary_field] = None

    payload[field] = value

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        422,
        "REQUEST_VALIDATION_FAILED",
    )

    assert counts() == (0, 0)


# --------------------------------------------------
# 7. Membership and eligibility
# --------------------------------------------------

def test_unknown_expected_sender(
    api_client, payload, counts
):

    payload["expectedSenderId"] = "unknown"

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        403,
        "REQUEST_CREATION_FORBIDDEN",
    )

    assert counts() == (0, 0)


def test_unknown_circle(
    api_client, payload, counts
):

    payload["circleId"] = "unknown_circle"

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        403,
        "REQUEST_CREATION_FORBIDDEN",
    )

    assert counts() == (0, 0)


def test_unknown_authenticated_requester(
    api_client, payload, counts, state
):

    state["user"] = "unknown"

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        403,
        "REQUEST_CREATION_FORBIDDEN",
    )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "inactive_user",
    ["alex", "mum"],
)
def test_inactive_membership(
    api_client,
    payload,
    counts,
    state,
    inactive_user,
):

    state["inactive"].add(inactive_user)

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        403,
        "REQUEST_CREATION_FORBIDDEN",
    )

    assert counts() == (0, 0)


def test_policy_denies_expected_sender(
    api_client, payload, counts, state
):

    state["eligible"] = False

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        403,
        "REQUEST_CREATION_FORBIDDEN",
    )

    assert counts() == (0, 0)


def test_eligibility_rechecked_in_transaction(
    api_client, payload, state
):

    response = api_client.post(
        URL,
        json=payload,
    )

    assert response.status_code == 201

    calls = state["eligibility_calls"]

    assert len(calls) >= 2

    assert all(
        call["action"] == "SELECT_EXPECTED_SENDER"
        for call in calls
    )

    assert any(
        call["connection"] is None
        for call in calls
    )

    assert any(
        call["connection"] is not None
        for call in calls
    )


def test_policy_version_changes_during_creation(
    api_client,
    payload,
    counts,
    dependencies,
):

    def changed_policy(**kwargs):

        return CreationEligibility(
            eligible=True,
            reason_code="ELIGIBLE",
            policy_version=(
                1
                if kwargs["connection"] is None
                else 2
            ),
        )

    modified = replace(
        dependencies,
        eligibility_lookup=changed_policy,
    )

    app.dependency_overrides[
        get_request_creation_dependencies
    ] = lambda: modified

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        409,
        "REQUEST_CREATION_CONFLICT",
    )

    assert counts() == (0, 0)


# --------------------------------------------------
# 8. Malformed authoritative dependencies
# --------------------------------------------------

@pytest.mark.parametrize(
    "invalid_result",
    [
        None,
        True,
        {},
        CreationEligibility(
            "true", "ELIGIBLE", 1
        ),
        CreationEligibility(
            True, "ELIGIBLE", True
        ),
        CreationEligibility(
            True, "ELIGIBLE", 0
        ),
        CreationEligibility(
            True, "ELIGIBLE", -1
        ),
        CreationEligibility(
            True, "", 1
        ),
        CreationEligibility(
            True, "   ", 1
        ),
    ],
)
def test_malformed_eligibility_dependency(
    api_client,
    payload,
    counts,
    dependencies,
    invalid_result,
):

    modified = replace(
        dependencies,
        eligibility_lookup=lambda **kwargs:
            invalid_result,
    )

    app.dependency_overrides[
        get_request_creation_dependencies
    ] = lambda: modified

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "invalid_result",
    [
        True,
        {},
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
def test_malformed_membership_dependency(
    api_client,
    payload,
    counts,
    dependencies,
    invalid_result,
):

    modified = replace(
        dependencies,
        membership_lookup=lambda **kwargs:
            invalid_result,
    )

    app.dependency_overrides[
        get_request_creation_dependencies
    ] = lambda: modified

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert counts() == (0, 0)


def test_dependency_failure(
    api_client,
    payload,
    counts,
    dependencies,
):

    def unavailable(**kwargs):

        raise CreationDependencyError(
            "Simulated dependency failure."
        )

    modified = replace(
        dependencies,
        eligibility_lookup=unavailable,
    )

    app.dependency_overrides[
        get_request_creation_dependencies
    ] = lambda: modified

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        503,
        "DEPENDENCY_UNAVAILABLE",
    )

    assert counts() == (0, 0)


# --------------------------------------------------
# 9. Database failures and rollback
# --------------------------------------------------

def test_database_unavailable(
    api_client,
    payload,
    counts,
    dependencies,
):

    def unavailable():

        raise sqlite3.OperationalError(
            "Simulated database failure."
        )

    modified = replace(
        dependencies,
        connection_factory=unavailable,
    )

    app.dependency_overrides[
        get_request_creation_dependencies
    ] = lambda: modified

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        503,
        "DATABASE_UNAVAILABLE",
    )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "operation",
    [
        "insert_request",
        "insert_challenge",
        "update_request_status",
    ],
)
def test_transaction_failure_rolls_back(
    api_client,
    payload,
    counts,
    monkeypatch,
    operation,
):

    def fail(*args, **kwargs):

        raise sqlite3.OperationalError(
            "Simulated transaction failure."
        )

    monkeypatch.setattr(
        request_creation_service,
        operation,
        fail,
    )

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        503,
        "DATABASE_UNAVAILABLE",
    )

    assert counts() == (0, 0)


def test_unexpected_failure_does_not_leak_details(
    api_client,
    payload,
    counts,
    monkeypatch,
):

    def fail(*args, **kwargs):

        raise RuntimeError(
            "PRIVATE_INTERNAL_ERROR_DETAILS"
        )

    monkeypatch.setattr(
        request_creation_service,
        "insert_challenge",
        fail,
    )

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        500,
        "INTERNAL_ERROR",
    )

    assert "PRIVATE_INTERNAL_ERROR_DETAILS" not in (
        response.text
    )

    assert counts() == (0, 0)


def test_failed_request_preserves_existing_records(
    api_client,
    payload,
    counts,
    monkeypatch,
):

    first = api_client.post(
        URL,
        json=payload,
    )

    assert first.status_code == 201

    def fail(*args, **kwargs):

        raise sqlite3.OperationalError(
            "Simulated challenge insertion failure."
        )

    monkeypatch.setattr(
        request_creation_service,
        "insert_challenge",
        fail,
    )

    second = api_client.post(
        URL,
        json=payload,
    )

    assert_error(second, 503)

    assert counts() == (1, 1)


def test_recovery_after_transaction_failure(
    api_client,
    payload,
    counts,
    monkeypatch,
):

    def fail(*args, **kwargs):

        raise sqlite3.OperationalError(
            "Temporary database failure."
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            request_creation_service,
            "insert_challenge",
            fail,
        )

        response = api_client.post(
            URL,
            json=payload,
        )

        assert_error(response, 503)

        assert counts() == (0, 0)

    response = api_client.post(
        URL,
        json=payload,
    )

    assert response.status_code == 201

    assert counts() == (1, 1)


# --------------------------------------------------
# 10. OpenAPI contract
# --------------------------------------------------

def test_creation_endpoint_openapi(
    api_client,
):

    response = api_client.get(
        "/openapi.json"
    )

    assert response.status_code == 200

    operation = response.json()[
        "paths"
    ][URL]["post"]

    assert {
        "201",
        "401",
        "403",
        "409",
        "422",
        "500",
        "503",
    }.issubset(
        operation["responses"]
    )

    assert "requestBody" in operation


def test_creation_response_openapi_schema(
    api_client,
):

    schema = api_client.get(
        "/openapi.json"
    ).json()

    response_model = schema[
        "components"
    ]["schemas"]["CreateRequestResponse"]

    assert set(
        response_model["properties"]
    ) == {
        "requestId",
        "requestHash",
        "policyVersion",
        "status",
        "createdAt",
        "challenge",
    }

    challenge_model = schema[
        "components"
    ]["schemas"]["CreatedChallengeResponse"]

    assert set(
        challenge_model["properties"]
    ) == {
        "challengeId",
        "issuedAt",
        "expiresAt",
        "state",
    }

# --------------------------------------------------
# 11. Pre-commit response preparation and rollback
# --------------------------------------------------

from request_management.app.routers import requests as requests_router


def test_response_prepared_before_commit(
    api_client,
    payload,
    counts,
    monkeypatch,
):

    original_builder = (
        requests_router.build_creation_response
    )

    observed_counts = []

    def inspect_response(result):

        # A separate database connection must not
        # see the uncommitted request or challenge.

        observed_counts.append(counts())

        return original_builder(result)

    monkeypatch.setattr(
        requests_router,
        "build_creation_response",
        inspect_response,
    )

    response = api_client.post(
        URL,
        json=payload,
    )

    assert response.status_code == 201, response.text

    assert observed_counts == [(0, 0)]

    assert counts() == (1, 1)


def test_response_construction_failure_rolls_back(
    api_client,
    payload,
    counts,
    monkeypatch,
):

    def fail_response(result):

        raise RuntimeError(
            "PRIVATE_RESPONSE_CONSTRUCTION_FAILURE"
        )

    monkeypatch.setattr(
        requests_router,
        "build_creation_response",
        fail_response,
    )

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        500,
        "INTERNAL_ERROR",
    )

    assert (
        "PRIVATE_RESPONSE_CONSTRUCTION_FAILURE"
        not in response.text
    )

    assert counts() == (0, 0)


def test_response_model_validation_failure_rolls_back(
    api_client,
    payload,
    counts,
    monkeypatch,
):

    original_builder = (
        requests_router.build_creation_response
    )

    def invalid_response(result):

        malformed_result = {
            "request": {
                **result["request"],
                "requestHash": "invalid-hash",
            },
            "challenge": {
                **result["challenge"],
            },
        }

        return original_builder(
            malformed_result
        )

    monkeypatch.setattr(
        requests_router,
        "build_creation_response",
        invalid_response,
    )

    response = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        response,
        500,
        "INTERNAL_ERROR",
    )

    assert counts() == (0, 0)


def test_response_failure_preserves_existing_records(
    api_client,
    payload,
    counts,
    monkeypatch,
):

    first = api_client.post(
        URL,
        json=payload,
    )

    assert first.status_code == 201

    assert counts() == (1, 1)

    def fail_response(result):

        raise RuntimeError(
            "Simulated response failure."
        )

    monkeypatch.setattr(
        requests_router,
        "build_creation_response",
        fail_response,
    )

    second = api_client.post(
        URL,
        json=payload,
    )

    assert_error(
        second,
        500,
        "INTERNAL_ERROR",
    )

    assert counts() == (1, 1)


def test_recovery_after_response_preparation_failure(
    api_client,
    payload,
    counts,
    monkeypatch,
):

    def fail_response(result):

        raise RuntimeError(
            "Temporary response failure."
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            requests_router,
            "build_creation_response",
            fail_response,
        )

        response = api_client.post(
            URL,
            json=payload,
        )

        assert_error(
            response,
            500,
            "INTERNAL_ERROR",
        )

        assert counts() == (0, 0)

    response = api_client.post(
        URL,
        json=payload,
    )

    assert response.status_code == 201, response.text

    assert counts() == (1, 1)
