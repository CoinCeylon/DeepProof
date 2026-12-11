"""Read-only corroboration retrieval contract tests."""

import sqlite3

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.corroboration_query_service import CorroborationQueryService
from policy.services.proof_generation import ProofGenerationError


NOW = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)

FIELDS = {
    "requestId",
    "requesterId",
    "expectedSenderId",
    "requestType",
    "amountMinor",
    "currency",
    "createdAt",
    "expiresAt",
    "policyVersion",
    "eligible",
}


@pytest.fixture
def environment(tmp_path):
    path = tmp_path / "query.sqlite3"

    with sqlite3.connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE requests (
                requestId TEXT PRIMARY KEY,
                circleId TEXT,
                requesterId TEXT,
                expectedSenderId TEXT,
                status TEXT,
                createdAt TEXT
            )
            """
        )

        conn.execute(
            """
            INSERT INTO requests
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "request-1",
                "circle-1",
                "requester",
                "sender",
                "delivered",
                NOW.isoformat(),
            ),
        )

    principal = SimpleNamespace(
        user_id="corroborator",
        device_id="device-1",
        circle_id="circle-1",
        simulated=False,
    )

    request = {
        "requestId": "request-1",
        "circleId": "circle-1",
        "requesterId": "requester",
        "expectedSenderId": "sender",
        "requestHash": "private-hash",
        "policyVersion": "v1",
        "requestType": "PAYMENT",
        "channel": "text",
        "recipientName": "Test recipient",
        "description": "Original request description",
        "destinationAccount": "private-account-reference",
        "amountMinor": 1000,
        "currency": "LKR",
        "createdAt": NOW.isoformat(),
        "status": "delivered",
        "privateValue": "must-not-leak",
    }

    context = {
        **request,
        "expiresAt": (
            NOW + timedelta(minutes=5)
        ).isoformat(),
        "challengeCommitment": "private-commitment",
    }

    memberships = Mock()

    memberships.get_circle_member.return_value = {
        "memberId": "member-1",
        "userId": principal.user_id,
        "circleId": principal.circle_id,
        "status": "ACTIVE",
    }

    authorize = Mock(return_value=True)
    validate_session = Mock()

    service = CorroborationQueryService(
        get_connection=lambda: sqlite3.connect(path),
        now=lambda: NOW,
        get_request=Mock(return_value=request),
        get_request_context=Mock(return_value=context),
        memberships=memberships,
        authorize=authorize,
        validate_session=validate_session,
    )

    return SimpleNamespace(
        service=service,
        principal=principal,
        request=request,
        context=context,
        memberships=memberships,
        authorize=authorize,
        validate_session=validate_session,
        path=path,
    )


def review(env):
    return env.service.retrieve_review(
        env.principal,
        "request-1",
    )


def test_authorized_review(environment):
    env = environment
    result = review(env)

    assert set(result) == FIELDS | {"reviewDetails"}
    assert result["reviewDetails"] == {
        "channel": "text",
        "recipientName": "Test recipient",
        "description": "Original request description",
    }
    assert result["eligible"] is True
    assert result["amountMinor"] == 1000

    assert env.authorize.call_count == 2
    assert env.validate_session.call_count == 1


def test_authorized_listing(environment):
    env = environment

    listed = env.service.list_opportunities(env.principal)
    reviewed = review(env)

    assert len(listed) == 1
    assert set(listed[0]) == FIELDS
    assert "reviewDetails" not in listed[0]
    assert listed[0] == {
        key: value
        for key, value in reviewed.items()
        if key != "reviewDetails"
    }


def test_no_private_context(environment):
    result = review(environment)

    assert "requestHash" not in result
    assert "challengeCommitment" not in result
    assert "privateValue" not in result
    assert "circleId" not in result
    assert "destinationAccount" not in result
    assert "destinationAccount" not in result["reviewDetails"]
    assert "private-account-reference" not in repr(result)
    assert "private-commitment" not in repr(result)
    assert "must-not-leak" not in repr(result)


@pytest.mark.parametrize(
    "status",
    [
        "created",
        "cancelled",
        "confirmed",
        "rejected",
        "expired",
    ],
)
def test_non_actionable_request(environment, status):
    env = environment
    env.request["status"] = status

    with pytest.raises(
        ProofGenerationError,
        match="CORROBORATION_INELIGIBLE",
    ):
        review(env)

    env.authorize.assert_not_called()


@pytest.mark.parametrize(
    "field",
    ["requesterId", "expectedSenderId"],
)
def test_excluded_participants(environment, field):
    env = environment
    env.request[field] = env.principal.user_id

    with pytest.raises(ProofGenerationError):
        review(env)

    env.authorize.assert_not_called()


def test_other_circle(environment):
    env = environment
    env.request["circleId"] = "other-circle"

    with pytest.raises(ProofGenerationError):
        review(env)

    env.authorize.assert_not_called()


def test_policy_refusal(environment):
    env = environment
    env.authorize.return_value = False

    assert env.service.list_opportunities(
        env.principal
    ) == []

    with pytest.raises(ProofGenerationError):
        review(env)


def test_second_response_refused(environment):
    env = environment
    env.authorize.side_effect = [True, False]

    with pytest.raises(ProofGenerationError):
        review(env)


def test_unknown_request(environment):
    env = environment
    env.service._get_request.return_value = None

    with pytest.raises(
        ProofGenerationError,
        match="CORROBORATION_INELIGIBLE",
    ):
        review(env)


def test_expired_request(environment):
    env = environment
    env.context["expiresAt"] = NOW.isoformat()

    with pytest.raises(ProofGenerationError):
        review(env)

    env.authorize.assert_not_called()


def test_context_binding_mismatch(environment):
    env = environment
    env.context["requestHash"] = "different"

    with pytest.raises(
        ProofGenerationError,
        match="DEPENDENCY_UNAVAILABLE",
    ):
        review(env)


def test_missing_context(environment):
    env = environment
    env.service._get_request_context.return_value = None

    with pytest.raises(ProofGenerationError):
        review(env)


def test_revoked_session(environment):
    env = environment

    env.validate_session.side_effect = ProofGenerationError(
        "UNAUTHENTICATED"
    )

    with pytest.raises(
        ProofGenerationError,
        match="UNAUTHENTICATED",
    ):
        review(env)

    env.service._get_request.assert_not_called()


def test_simulated_identity(environment):
    env = environment
    env.principal.simulated = True

    with pytest.raises(ProofGenerationError):
        review(env)

    env.validate_session.assert_not_called()


def test_inactive_membership(environment):
    env = environment

    env.memberships.get_circle_member.return_value[
        "status"
    ] = "REVOKED"

    with pytest.raises(ProofGenerationError):
        review(env)

    env.authorize.assert_not_called()


def test_read_only_transaction(environment):
    env = environment

    def authorize(**kwargs):
        conn = kwargs["connection"]

        assert conn.in_transaction
        assert conn.execute(
            "PRAGMA query_only"
        ).fetchone()[0] == 1

        return True

    env.authorize.side_effect = authorize

    assert review(env)["eligible"] is True


def test_database_write_refused(environment):
    env = environment

    def authorize(**kwargs):
        kwargs["connection"].execute(
            "DELETE FROM requests"
        )

        return True

    env.authorize.side_effect = authorize

    with pytest.raises(sqlite3.OperationalError):
        review(env)

    with sqlite3.connect(env.path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM requests"
        ).fetchone()[0] == 1


def test_same_transaction(environment):
    env = environment
    connections = []

    def read_request(request_id, *, connection):
        connections.append(connection)
        return env.request

    def read_context(request_id, *, connection):
        connections.append(connection)
        return env.context

    def authorize(**kwargs):
        connections.append(kwargs["connection"])
        return True

    env.service._get_request.side_effect = read_request
    env.service._get_request_context.side_effect = read_context
    env.authorize.side_effect = authorize

    review(env)

    assert len(connections) == 4
    assert all(
        conn is connections[0]
        for conn in connections
    )


def test_empty_request_id(environment):
    env = environment

    with pytest.raises(ProofGenerationError):
        env.service.retrieve_review(
            env.principal,
            "",
        )

    env.validate_session.assert_not_called()

COMPLETED_FIELDS = {
    "requestId",
    "requesterId",
    "expectedSenderId",
    "requestType",
    "amountMinor",
    "currency",
    "requestStatus",
    "policyVersion",
    "response",
    "acceptedAt",
    "policyDecisionId",
    "proofStatus",
}


@pytest.fixture
def completed_environment(environment, monkeypatch):
    from app import corroboration_store
    from app import corroboration_history_store

    env = environment

    with sqlite3.connect(env.path) as conn:
        conn.execute("""
            CREATE TABLE corroborations (
                policy_decision_id TEXT PRIMARY KEY,
                request_id TEXT NOT NULL,
                corroborator_member_id TEXT NOT NULL
            )
        """)

        conn.execute("""
            INSERT INTO corroborations
            VALUES ('policy-1', 'request-1', 'member-1')
        """)

    env.evidence = {
        "verified": True,
        "eligible": True,
        "policyDecisionId": "policy-1",
        "acceptedAt": "2026-12-09T10:01:00Z",
        "signature": "private-signature",
        "signedPayload": {
            "requestId": "request-1",
            "corroboratorId": "member-1",
            "decision": "CORROBORATED",
            "response": "SUPPORTS_REQUEST",
            "policyVersion": 1,
        },
    }

    env.history = {
        "signingReference": {"private": "signing"},
        "acceptanceReference": {"private": "acceptance"},
        "credentialReference": {"private": "credential"},
    }

    def load_evidence(policy_decision_id, *, connection):
        assert connection.in_transaction
        assert connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0] == 1

        assert policy_decision_id == "policy-1"
        return env.evidence

    env.load_evidence = Mock(side_effect=load_evidence)
    env.load_history = Mock(return_value=env.history)
    env.validate_history = Mock(return_value=True)

    monkeypatch.setattr(
        corroboration_store,
        "get_corroboration_by_policy_decision_id",
        env.load_evidence,
    )

    monkeypatch.setattr(
        corroboration_history_store,
        "get_corroboration_history",
        env.load_history,
    )

    monkeypatch.setattr(
        corroboration_history_store,
        "validate_corroboration_history",
        env.validate_history,
    )

    return env


def completed(env):
    return env.service.list_completed(env.principal)


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_completed_accepted_responses(
    completed_environment,
    response,
):
    env = completed_environment
    env.evidence["signedPayload"]["response"] = response

    result = completed(env)

    assert len(result) == 1
    assert set(result[0]) == COMPLETED_FIELDS
    assert result[0]["response"] == response
    assert result[0]["proofStatus"] == "VERIFIED"
    assert result[0]["acceptedAt"] == env.evidence["acceptedAt"]

    env.validate_history.assert_called_once()
    assert env.validate_session.call_count == 2
    env.authorize.assert_not_called()


@pytest.mark.parametrize(
    "status",
    ["delivered", "cancelled", "expired", "confirmed", "rejected"],
)
def test_completed_history_preserves_acceptance(
    completed_environment,
    status,
):
    env = completed_environment

    env.request["status"] = status

    with sqlite3.connect(env.path) as conn:
        conn.execute(
            "UPDATE requests SET status = ?",
            (status,),
        )

    result = completed(env)

    assert len(result) == 1
    assert result[0]["requestStatus"] == status
    assert result[0]["response"] == "SUPPORTS_REQUEST"

    env.authorize.assert_not_called()


def test_completed_history_other_member(completed_environment):
    env = completed_environment

    with sqlite3.connect(env.path) as conn:
        conn.execute("""
            UPDATE corroborations
            SET corroborator_member_id = 'another-member'
        """)

    assert completed(env) == []
    env.load_evidence.assert_not_called()


def test_completed_history_other_circle(completed_environment):
    env = completed_environment

    with sqlite3.connect(env.path) as conn:
        conn.execute("""
            UPDATE requests
            SET circleId = 'another-circle'
        """)

    assert completed(env) == []
    env.load_evidence.assert_not_called()


@pytest.mark.parametrize(
    "participant",
    ["requesterId", "expectedSenderId"],
)
def test_completed_history_excluded_participant(
    completed_environment,
    participant,
):
    env = completed_environment

    with sqlite3.connect(env.path) as conn:
        conn.execute(
            f"UPDATE requests SET {participant} = ?",
            (env.principal.user_id,),
        )

    assert completed(env) == []
    env.load_evidence.assert_not_called()


def test_completed_history_no_private_fields(completed_environment):
    result = completed(completed_environment)[0]

    assert set(result) == COMPLETED_FIELDS
    assert "signature" not in result
    assert "signedPayload" not in result
    assert "credentialReference" not in result
    assert "requestHash" not in result
    assert "circleId" not in result


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("eligible", False),
        ("policyDecisionId", "wrong-policy"),
    ],
)
def test_completed_history_invalid_evidence(
    completed_environment,
    field,
    value,
):
    env = completed_environment
    env.evidence[field] = value

    with pytest.raises(
        ProofGenerationError,
        match="DEPENDENCY_UNAVAILABLE",
    ):
        completed(env)


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "wrong-request"),
        ("corroboratorId", "wrong-member"),
        ("decision", "CONFIRMED"),
        ("response", "INVALID_RESPONSE"),
    ],
)
def test_completed_history_invalid_payload(
    completed_environment,
    field,
    value,
):
    env = completed_environment
    env.evidence["signedPayload"][field] = value

    with pytest.raises(
        ProofGenerationError,
        match="DEPENDENCY_UNAVAILABLE",
    ):
        completed(env)


def test_completed_history_missing_references(completed_environment):
    env = completed_environment
    env.load_history.return_value = None

    with pytest.raises(
        ProofGenerationError,
        match="DEPENDENCY_UNAVAILABLE",
    ):
        completed(env)


def test_completed_history_invalid_references(completed_environment):
    env = completed_environment
    env.validate_history.return_value = False

    with pytest.raises(
        ProofGenerationError,
        match="DEPENDENCY_UNAVAILABLE",
    ):
        completed(env)


def test_completed_history_revoked_session(completed_environment):
    env = completed_environment

    env.validate_session.side_effect = ProofGenerationError(
        "UNAUTHENTICATED"
    )

    with pytest.raises(
        ProofGenerationError,
        match="UNAUTHENTICATED",
    ):
        completed(env)

    env.load_evidence.assert_not_called()


def test_completed_history_session_invalidated_before_return(
    completed_environment,
):
    env = completed_environment

    env.validate_session.side_effect = [
        None,
        ProofGenerationError("UNAUTHENTICATED"),
    ]

    with pytest.raises(
        ProofGenerationError,
        match="UNAUTHENTICATED",
    ):
        completed(env)


def test_completed_history_inactive_member(completed_environment):
    env = completed_environment

    env.memberships.get_circle_member.return_value[
        "status"
    ] = "INACTIVE"

    with pytest.raises(
        ProofGenerationError,
        match="ACCESS_DENIED",
    ):
        completed(env)

    env.load_evidence.assert_not_called()


def test_completed_history_simulated_identity(completed_environment):
    env = completed_environment
    env.principal.simulated = True

    with pytest.raises(
        ProofGenerationError,
        match="UNAUTHENTICATED",
    ):
        completed(env)

    env.load_evidence.assert_not_called()


def test_completed_history_write_blocked(completed_environment):
    env = completed_environment

    def attempt_write(*, connection, **kwargs):
        connection.execute(
            "DELETE FROM corroborations"
        )
        return True

    env.validate_history.side_effect = attempt_write

    with pytest.raises(sqlite3.OperationalError):
        completed(env)

    with sqlite3.connect(env.path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM corroborations"
        ).fetchone()[0] == 1


def test_completed_history_repeated_retrieval(completed_environment):
    env = completed_environment

    first = completed(env)
    second = completed(env)

    assert first == second

    with sqlite3.connect(env.path) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM corroborations"
        ).fetchone()[0] == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("channel", None),
        ("channel", ""),
        ("recipientName", 123),
        ("description", None),
    ],
)
def test_invalid_review_details_fail_closed(
    environment, field, value
):
    environment.request[field] = value

    with pytest.raises(
        ProofGenerationError,
        match="DEPENDENCY_UNAVAILABLE",
    ):
        review(environment)


def test_review_with_no_recipient(environment):
    environment.request["recipientName"] = None

    assert review(environment)["reviewDetails"]["recipientName"] is None


def test_review_details_not_exposed_in_listing(environment):
    result = environment.service.list_opportunities(
        environment.principal
    )

    assert len(result) == 1
    assert set(result[0]) == FIELDS
    assert "Original request description" not in repr(result)
    assert "Test recipient" not in repr(result)
    assert "private-account-reference" not in repr(result)