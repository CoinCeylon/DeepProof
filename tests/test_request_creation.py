
"""DeepProof - Atomic Request Creation Tests."""

import sqlite3

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from request_management.app.models.request import (
    CreateRequestInput,
    StoredRequest,
)

from request_management.app.services import (
    lifecycle_clock,
    request_creation_service as service,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
    CreationMembership,
    CreationEligibility,
    CreationForbiddenError,
    CreationConflictError,
    CreationDependencyError,
    creation_transaction,
)

from request_management.app.services.request_creation_service import (
    create_request,
)

from request_management.app.services.request_validation_service import (
    RequestBusinessValidationError,
)

from request_management.app.services.request_locking_service import (
    verify_request_integrity,
)

from request_management.app.repositories.request_repository import (
    initialize_request_tables,
)

from request_management.app.repositories.challenge_repository import (
    initialize_challenge_tables,
)


# --------------------------------------------------
# 1. Fixtures
# --------------------------------------------------

@pytest.fixture(autouse=True)
def controlled_clock(monkeypatch):

    monkeypatch.setattr(
        lifecycle_clock,
        "_clock",
        lambda: datetime(
            2026, 11, 23, 12, 0, 0,
            tzinfo=timezone.utc,
        ),
    )


@pytest.fixture
def connection_factory(tmp_path):

    database = tmp_path / "creation.db"

    def factory():

        conn = sqlite3.connect(
            database,
            timeout=10,
        )

        conn.row_factory = sqlite3.Row

        conn.execute(
            "PRAGMA foreign_keys = ON"
        )

        return conn

    with closing(factory()) as conn:

        conn.execute("BEGIN IMMEDIATE")

        initialize_request_tables(conn)
        initialize_challenge_tables(conn)

        conn.commit()

    return factory


@pytest.fixture
def counts(connection_factory):

    def retrieve():

        with closing(connection_factory()) as conn:

            return (
                conn.execute(
                    "SELECT COUNT(*) FROM requests"
                ).fetchone()[0],
                conn.execute(
                    "SELECT COUNT(*) FROM challenges"
                ).fetchone()[0],
            )

    return retrieve


@pytest.fixture
def membership_calls():

    return []


@pytest.fixture
def eligibility_calls():

    return []


@pytest.fixture
def dependencies(
    connection_factory,
    membership_calls,
    eligibility_calls,
):

    def membership_lookup(
        *,
        circle_id,
        user_id,
        connection,
    ):

        membership_calls.append(
            (
                circle_id,
                user_id,
                connection is not None,
            )
        )

        if (
            circle_id != "circle_perera"
            or user_id not in {"alex", "mum"}
        ):

            return None

        return CreationMembership(
            member_id=f"member_perera_{user_id}",
            user_id=user_id,
            circle_id=circle_id,
            active=True,
        )

    def eligibility_lookup(**kwargs):

        eligibility_calls.append(kwargs.copy())

        return CreationEligibility(
            eligible=True,
            reason_code="ELIGIBLE",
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
def request_input():

    return CreateRequestInput(
        circleId="circle_perera",
        expectedSenderId="mum",
        channel="email",
        requestType="money",
        amountMinor=485000,
        currency="USD",
        recipientName="Northbridge Supplies",
        destinationAccount="example-account",
        description="Please confirm this request.",
    )


@pytest.fixture
def create(dependencies, request_input):

    def invoke(
        deps=dependencies,
        data=request_input,
        user="alex",
    ):

        return create_request(
            data,
            authenticated_requester_id=user,
            dependencies=deps,
        )

    return invoke


# --------------------------------------------------
# 2. Successful creation
# --------------------------------------------------

def test_creation_response(create):

    result = create()

    assert set(result) == {
        "request", "challenge"
    }

    assert len(result["request"]) == 17
    assert len(result["challenge"]) == 10


def test_final_creation_states(create):

    result = create()

    assert result["request"]["status"] == "delivered"

    assert result["challenge"]["state"] == "issued"


def test_authoritative_identities(create):

    result = create()

    for record in result.values():

        assert record["requesterId"] == "alex"

        assert record["expectedSenderId"] == "mum"


def test_creation_timestamp(create):

    result = create()

    assert result["request"]["createdAt"] == (
        "2026-11-23T12:00:00Z"
    )

    assert result["challenge"]["issuedAt"] == (
        result["request"]["createdAt"]
    )

    assert result["challenge"]["expiresAt"] == (
        "2026-11-23T12:10:00Z"
    )


def test_initial_early_timestamp(create):

    assert create()["request"][
        "earlyCorroborationRequestedAt"
    ] is None


def test_request_hash_integrity(create):

    result = create()

    stored = StoredRequest.model_validate(
        result["request"]
    )

    assert verify_request_integrity(stored)


@pytest.mark.parametrize(
    "field",
    [
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
    ],
)
def test_challenge_binding(create, field):

    result = create()

    assert result["request"][field] == (
        result["challenge"][field]
    )


def test_committed_persistence(create, counts):

    create()

    assert counts() == (1, 1)


def test_multiple_independent_requests(create, counts):

    results = [create() for _ in range(5)]

    assert len({
        item["request"]["requestId"]
        for item in results
    }) == 5

    assert len({
        item["challenge"]["challengeId"]
        for item in results
    }) == 5

    assert len({
        item["challenge"]["challengeCommitment"]
        for item in results
    }) == 5

    assert counts() == (5, 5)


def test_original_input_not_modified(
    create,
    request_input,
):

    before = request_input.model_dump()

    create()

    assert request_input.model_dump() == before


@pytest.mark.parametrize(
    "channel",
    ["voice", "video", "text", "email"],
)
def test_supported_channels(
    create,
    request_input,
    channel,
):

    data = request_input.model_copy(
        update={"channel": channel}
    )

    assert create(data=data)["request"][
        "channel"
    ] == channel


@pytest.mark.parametrize(
    "currency",
    ["USD", "LKR"],
)
def test_supported_currencies(
    create,
    request_input,
    currency,
):

    data = request_input.model_copy(
        update={"currency": currency}
    )

    assert create(data=data)["request"][
        "currency"
    ] == currency


def test_non_monetary_request(create):

    data = CreateRequestInput(
        circleId="circle_perera",
        expectedSenderId="mum",
        channel="text",
        requestType="other",
        description="Please confirm this message.",
    )

    result = create(data=data)["request"]

    for field in (
        "amountMinor",
        "currency",
        "recipientName",
        "destinationAccount",
    ):

        assert result[field] is None


# --------------------------------------------------
# 3. Input and authentication failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "user",
    ["", " ", None, 123, [], {}],
)
def test_invalid_authenticated_identity(
    create,
    counts,
    user,
):

    with pytest.raises(CreationForbiddenError):

        create(user=user)

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "data",
    [None, {}, [], "request", 123],
)
def test_invalid_input_model(
    create,
    counts,
    data,
):

    with pytest.raises(TypeError):

        create(data=data)

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "changes",
    [
        {"expectedSenderId": "alex"},
        {"requestType": "unsupported"},
        {"currency": "EUR"},
        {"amountMinor": None},
        {"currency": None},
        {"recipientName": None},
        {"destinationAccount": None},
        {"requestType": "other"},
    ],
)
def test_business_validation_refusal(
    create,
    request_input,
    counts,
    changes,
):

    data = request_input.model_copy(
        update=changes
    )

    with pytest.raises(
        RequestBusinessValidationError
    ):

        create(data=data)

    assert counts() == (0, 0)


def test_business_validation_precedes_dependencies(
    create,
    request_input,
    membership_calls,
    eligibility_calls,
):

    data = request_input.model_copy(
        update={"expectedSenderId": "alex"}
    )

    with pytest.raises(
        RequestBusinessValidationError
    ):

        create(data=data)

    assert membership_calls == []
    assert eligibility_calls == []


# --------------------------------------------------
# 4. Membership validation
# --------------------------------------------------

def test_memberships_checked_twice(
    create,
    membership_calls,
):

    create()

    assert membership_calls == [
        ("circle_perera", "alex", False),
        ("circle_perera", "mum", False),
        ("circle_perera", "alex", True),
        ("circle_perera", "mum", True),
    ]


def test_missing_requester(create, counts):

    with pytest.raises(CreationForbiddenError):

        create(user="unknown")

    assert counts() == (0, 0)


def test_missing_sender(
    create,
    request_input,
    counts,
):

    data = request_input.model_copy(
        update={"expectedSenderId": "unknown"}
    )

    with pytest.raises(CreationForbiddenError):

        create(data=data)

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "user",
    ["alex", "mum"],
)
@pytest.mark.parametrize(
    "transactional",
    [False, True],
)
def test_inactive_membership(
    create,
    dependencies,
    counts,
    user,
    transactional,
):

    original = dependencies.membership_lookup

    def lookup(**kwargs):

        result = original(**kwargs)

        if (
            kwargs["user_id"] == user
            and (
                kwargs["connection"] is not None
            ) == transactional
        ):

            return replace(
                result,
                active=False,
            )

        return result

    with pytest.raises(CreationForbiddenError):

        create(
            deps=replace(
                dependencies,
                membership_lookup=lookup,
            )
        )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "changes",
    [
        {"user_id": "wrong-user"},
        {"circle_id": "wrong-circle"},
        {"member_id": ""},
        {"member_id": " "},
        {"member_id": None},
        {"active": 1},
        {"active": "true"},
    ],
)
def test_malformed_membership(
    create,
    dependencies,
    counts,
    changes,
):

    original = dependencies.membership_lookup

    def lookup(**kwargs):

        return replace(
            original(**kwargs),
            **changes,
        )

    with pytest.raises(CreationDependencyError):

        create(
            deps=replace(
                dependencies,
                membership_lookup=lookup,
            )
        )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "result",
    [True, False, {}, [], "member", 123],
)
def test_invalid_membership_response_type(
    create,
    dependencies,
    counts,
    result,
):

    with pytest.raises(CreationDependencyError):

        create(
            deps=replace(
                dependencies,
                membership_lookup=lambda **kwargs:
                    result,
            )
        )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "user",
    ["alex", "mum"],
)
def test_membership_changes_during_creation(
    create,
    dependencies,
    counts,
    user,
):

    original = dependencies.membership_lookup

    def lookup(**kwargs):

        result = original(**kwargs)

        if (
            kwargs["connection"] is not None
            and kwargs["user_id"] == user
        ):

            return replace(
                result,
                member_id="changed-membership",
            )

        return result

    with pytest.raises(CreationConflictError):

        create(
            deps=replace(
                dependencies,
                membership_lookup=lookup,
            )
        )

    assert counts() == (0, 0)


# --------------------------------------------------
# 5. Eligibility and policy binding
# --------------------------------------------------

def test_eligibility_called_twice(
    create,
    eligibility_calls,
):

    create()

    assert len(eligibility_calls) == 2

    initial, transactional = eligibility_calls

    assert initial["connection"] is None

    assert transactional["connection"] is not None

    assert initial["policy_version"] is None

    assert transactional["policy_version"] == 1

    for call in eligibility_calls:

        assert call["action"] == (
            "SELECT_EXPECTED_SENDER"
        )

        assert call["member_id"] == (
            "member_perera_mum"
        )

        assert call["requester_id"] == "alex"

        assert call["circle_id"] == "circle_perera"


@pytest.mark.parametrize(
    "version",
    [1, 2, 10, 100, 9007199254740991],
)
def test_policy_version_preserved(
    create,
    dependencies,
    version,
):

    deps = replace(
        dependencies,
        eligibility_lookup=lambda **kwargs:
            CreationEligibility(
                True,
                "ELIGIBLE",
                version,
            ),
    )

    assert create(deps=deps)["request"][
        "policyVersion"
    ] == version


@pytest.mark.parametrize(
    "transactional",
    [False, True],
)
def test_eligibility_refusal(
    create,
    dependencies,
    counts,
    transactional,
):

    def lookup(**kwargs):

        denied = (
            kwargs["connection"] is not None
        ) == transactional

        return CreationEligibility(
            not denied,
            "NOT_ELIGIBLE" if denied else "ELIGIBLE",
            1,
        )

    with pytest.raises(CreationForbiddenError):

        create(
            deps=replace(
                dependencies,
                eligibility_lookup=lookup,
            )
        )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "version",
    [2, 3, 100],
)
def test_changed_policy_version(
    create,
    dependencies,
    counts,
    version,
):

    def lookup(**kwargs):

        return CreationEligibility(
            True,
            "ELIGIBLE",
            1 if kwargs["connection"] is None
            else version,
        )

    with pytest.raises(CreationConflictError):

        create(
            deps=replace(
                dependencies,
                eligibility_lookup=lookup,
            )
        )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "version",
    [
        0,
        -1,
        True,
        1.0,
        "1",
        None,
        9007199254740992,
    ],
)
def test_invalid_policy_version(
    create,
    dependencies,
    counts,
    version,
):

    with pytest.raises(CreationDependencyError):

        create(
            deps=replace(
                dependencies,
                eligibility_lookup=lambda **kwargs:
                    CreationEligibility(
                        True,
                        "ELIGIBLE",
                        version,
                    ),
            )
        )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "eligible",
    [None, 0, 1, "true", [], {}],
)
def test_invalid_eligibility_boolean(
    create,
    dependencies,
    counts,
    eligible,
):

    with pytest.raises(CreationDependencyError):

        create(
            deps=replace(
                dependencies,
                eligibility_lookup=lambda **kwargs:
                    CreationEligibility(
                        eligible,
                        "ELIGIBLE",
                        1,
                    ),
            )
        )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "reason",
    ["", " ", None, 123],
)
def test_invalid_eligibility_reason(
    create,
    dependencies,
    counts,
    reason,
):

    with pytest.raises(CreationDependencyError):

        create(
            deps=replace(
                dependencies,
                eligibility_lookup=lambda **kwargs:
                    CreationEligibility(
                        True,
                        reason,
                        1,
                    ),
            )
        )

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "result",
    [None, True, False, {}, [], "eligible"],
)
def test_invalid_eligibility_response_type(
    create,
    dependencies,
    counts,
    result,
):

    with pytest.raises(CreationDependencyError):

        create(
            deps=replace(
                dependencies,
                eligibility_lookup=lambda **kwargs:
                    result,
            )
        )

    assert counts() == (0, 0)


# --------------------------------------------------
# 6. Dependency failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "dependency",
    ["membership_lookup", "eligibility_lookup"],
)
@pytest.mark.parametrize(
    "transactional",
    [False, True],
)
def test_dependency_failure_propagates(
    create,
    dependencies,
    counts,
    dependency,
    transactional,
):

    original = getattr(
        dependencies,
        dependency,
    )

    def unavailable(**kwargs):

        if (
            kwargs["connection"] is not None
        ) == transactional:

            raise sqlite3.OperationalError(
                "Simulated dependency failure."
            )

        return original(**kwargs)

    deps = replace(
        dependencies,
        **{dependency: unavailable},
    )

    with pytest.raises(sqlite3.OperationalError):

        create(deps=deps)

    assert counts() == (0, 0)


def test_missing_clock_configuration(
    create,
    counts,
    monkeypatch,
):

    monkeypatch.setattr(
        lifecycle_clock,
        "_clock",
        None,
    )

    with pytest.raises(RuntimeError):

        create()

    assert counts() == (0, 0)


# --------------------------------------------------
# 7. Atomic rollback and failure injection
# --------------------------------------------------

@pytest.mark.parametrize(
    "function_name",
    [
        "build_canonical_request",
        "lock_request",
        "build_challenge",
        "insert_request",
        "insert_challenge",
        "update_request_status",
        "get_request",
        "get_challenge",
    ],
)
def test_creation_failure_rolls_back(
    create,
    counts,
    monkeypatch,
    function_name,
):

    def fail(*args, **kwargs):

        raise sqlite3.OperationalError(
            f"Simulated failure: {function_name}"
        )

    monkeypatch.setattr(
        service,
        function_name,
        fail,
    )

    with pytest.raises(sqlite3.OperationalError):

        create()

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "result",
    [False, None, 0, 1, "true"],
)
def test_delivery_transition_refusal(
    create,
    counts,
    monkeypatch,
    result,
):

    monkeypatch.setattr(
        service,
        "update_request_status",
        lambda **kwargs: result,
    )

    with pytest.raises(CreationConflictError):

        create()

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "function_name",
    ["get_request", "get_challenge"],
)
def test_missing_created_record(
    create,
    counts,
    monkeypatch,
    function_name,
):

    monkeypatch.setattr(
        service,
        function_name,
        lambda *args, **kwargs: None,
    )

    with pytest.raises(CreationConflictError):

        create()

    assert counts() == (0, 0)


@pytest.mark.parametrize(
    "function_name,field,value",
    [
        ("get_request", "status", "created"),
        ("get_request", "status", "expired"),
        ("get_challenge", "state", "used"),
        ("get_challenge", "state", "expired"),
    ],
)
def test_unexpected_final_state(
    create,
    counts,
    monkeypatch,
    function_name,
    field,
    value,
):

    original = getattr(
        service,
        function_name,
    )

    def incorrect(*args, **kwargs):

        record = original(*args, **kwargs)

        record[field] = value

        return record

    monkeypatch.setattr(
        service,
        function_name,
        incorrect,
    )

    with pytest.raises(CreationConflictError):

        create()

    assert counts() == (0, 0)


def test_failure_preserves_existing_records(
    create,
    counts,
    monkeypatch,
):

    create()

    assert counts() == (1, 1)

    def fail(*args, **kwargs):

        raise sqlite3.OperationalError(
            "Challenge insertion failure."
        )

    monkeypatch.setattr(
        service,
        "insert_challenge",
        fail,
    )

    with pytest.raises(sqlite3.OperationalError):

        create()

    assert counts() == (1, 1)


def test_successful_retry_after_rollback(
    create,
    counts,
    monkeypatch,
):

    with monkeypatch.context() as patch:

        patch.setattr(
            service,
            "update_request_status",
            lambda **kwargs: False,
        )

        with pytest.raises(CreationConflictError):

            create()

    assert counts() == (0, 0)

    result = create()

    assert result["request"]["status"] == (
        "delivered"
    )

    assert counts() == (1, 1)


# --------------------------------------------------
# 8. Transaction adapter
# --------------------------------------------------

def test_transaction_active(connection_factory):

    with creation_transaction(
        connection_factory
    ) as conn:

        assert conn.in_transaction

        assert conn.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0] == 1


def test_transaction_commits(connection_factory):

    with creation_transaction(
        connection_factory
    ) as conn:

        conn.execute(
            "CREATE TABLE transaction_test (id INTEGER)"
        )

        conn.execute(
            "INSERT INTO transaction_test VALUES (1)"
        )

    with closing(connection_factory()) as conn:

        assert conn.execute(
            "SELECT id FROM transaction_test"
        ).fetchone()[0] == 1


def test_transaction_rolls_back(connection_factory):

    with pytest.raises(ValueError):

        with creation_transaction(
            connection_factory
        ) as conn:

            conn.execute(
                "CREATE TABLE transaction_test (id INTEGER)"
            )

            raise ValueError("Simulated failure.")

    with closing(connection_factory()) as conn:

        row = conn.execute(
            """
            SELECT name FROM sqlite_master
            WHERE name = 'transaction_test'
            """
        ).fetchone()

        assert row is None


@pytest.mark.parametrize(
    "fail",
    [False, True],
)
def test_transaction_closes_connection(
    connection_factory,
    fail,
):

    captured = []

    def factory():

        conn = connection_factory()

        captured.append(conn)

        return conn

    if fail:

        with pytest.raises(ValueError):

            with creation_transaction(factory):

                raise ValueError("Failure.")

    else:

        with creation_transaction(factory):

            pass

    with pytest.raises(sqlite3.ProgrammingError):

        captured[0].execute("SELECT 1")


def test_active_connection_refused(
    connection_factory,
):

    conn = connection_factory()

    conn.execute("BEGIN IMMEDIATE")

    with pytest.raises(CreationDependencyError):

        with creation_transaction(lambda: conn):

            pytest.fail(
                "Active connection must be refused."
            )

    with pytest.raises(sqlite3.ProgrammingError):

        conn.execute("SELECT 1")


def test_connection_factory_failure():

    def factory():

        raise sqlite3.OperationalError(
            "Database unavailable."
        )

    with pytest.raises(sqlite3.OperationalError):

        with creation_transaction(factory):

            pytest.fail(
                "Transaction must not begin."
            )


def test_commit_failure_rolls_back(tmp_path):

    database = tmp_path / "commit_failure.db"

    class FailingCommitConnection(
        sqlite3.Connection
    ):

        def commit(self):

            raise sqlite3.OperationalError(
                "Simulated commit failure."
            )

    def factory():

        return sqlite3.connect(
            database,
            factory=FailingCommitConnection,
        )

    with pytest.raises(sqlite3.OperationalError):

        with creation_transaction(factory) as conn:

            conn.execute(
                "CREATE TABLE transaction_test (id INTEGER)"
            )

    with closing(sqlite3.connect(database)) as conn:

        assert conn.execute(
            """
            SELECT name FROM sqlite_master
            WHERE name = 'transaction_test'
            """
        ).fetchone() is None


def test_creation_returns_only_after_commit(
    create,
    dependencies,
    counts,
):

    original_factory = dependencies.connection_factory

    opened = []

    def factory():

        conn = original_factory()

        opened.append(conn)

        return conn

    result = create(
        deps=replace(
            dependencies,
            connection_factory=factory,
        )
    )

    assert result["request"]["status"] == "delivered"

    assert counts() == (1, 1)

    assert len(opened) == 1

    with pytest.raises(sqlite3.ProgrammingError):

        opened[0].execute("SELECT 1")

# --------------------------------------------------
# 9. Shared infrastructure and policy compatibility
# --------------------------------------------------

@pytest.mark.parametrize("version", [None, 1, 2])
def test_explicit_policy_version_conflict(
    create,
    dependencies,
    counts,
    version,
):

    def lookup(**kwargs):

        if kwargs["connection"] is None:

            return CreationEligibility(
                True, "ELIGIBLE", 1
            )

        return CreationEligibility(
            False,
            "POLICY_VERSION_CHANGED",
            version,
        )

    with pytest.raises(CreationConflictError):

        create(
            deps=replace(
                dependencies,
                eligibility_lookup=lookup,
            )
        )

    assert counts() == (0, 0)


def test_denied_eligibility_without_policy_version(
    create,
    dependencies,
    counts,
):

    deps = replace(
        dependencies,
        eligibility_lookup=lambda **kwargs:
            CreationEligibility(
                False,
                "NOT_ELIGIBLE",
                None,
            ),
    )

    with pytest.raises(CreationForbiddenError):

        create(deps=deps)

    assert counts() == (0, 0)


@pytest.mark.parametrize("version", [None, 1, 2])
def test_contradictory_policy_conflict_response(
    create,
    dependencies,
    counts,
    version,
):

    deps = replace(
        dependencies,
        eligibility_lookup=lambda **kwargs:
            CreationEligibility(
                True,
                "POLICY_VERSION_CHANGED",
                version,
            ),
    )

    with pytest.raises(CreationDependencyError):

        create(deps=deps)

    assert counts() == (0, 0)


@pytest.mark.parametrize("reason", [
    "DEPENDENCY_UNAVAILABLE",
    "VERIFIER_UNAVAILABLE",
    "POLICY_NOT_FOUND",
])
@pytest.mark.parametrize("transactional", [False, True])
def test_policy_dependency_unavailable(
    create,
    dependencies,
    counts,
    reason,
    transactional,
):

    def lookup(**kwargs):

        inside_transaction = (
            kwargs["connection"] is not None
        )

        if inside_transaction == transactional:

            return CreationEligibility(
                False,
                reason,
                None,
            )

        return CreationEligibility(
            True, "ELIGIBLE", 1
        )

    with pytest.raises(CreationDependencyError):

        create(
            deps=replace(
                dependencies,
                eligibility_lookup=lookup,
            )
        )

    assert counts() == (0, 0)


def test_shared_transaction_connection_identity(
    create,
    dependencies,
):

    connections = []

    original_membership = (
        dependencies.membership_lookup
    )

    original_eligibility = (
        dependencies.eligibility_lookup
    )

    def membership_lookup(**kwargs):

        connection = kwargs["connection"]

        if connection is not None:

            assert connection.in_transaction

            connections.append(connection)

        return original_membership(**kwargs)

    def eligibility_lookup(**kwargs):

        connection = kwargs["connection"]

        if connection is not None:

            assert connection.in_transaction

            connections.append(connection)

        return original_eligibility(**kwargs)

    create(
        deps=replace(
            dependencies,
            membership_lookup=membership_lookup,
            eligibility_lookup=eligibility_lookup,
        )
    )

    assert len(connections) == 3

    assert all(
        conn is connections[0]
        for conn in connections
    )


def test_shared_database_configuration(
    connection_factory,
):

    with creation_transaction(
        connection_factory
    ) as connection:

        assert connection.row_factory is sqlite3.Row

        assert connection.execute(
            "PRAGMA busy_timeout"
        ).fetchone()[0] == 10000

        assert connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0] == 1

        assert connection.in_transaction


def test_authoritative_clock_utc_conversion(
    monkeypatch,
):

    from datetime import timedelta

    local_timezone = timezone(
        timedelta(hours=5, minutes=30)
    )

    monkeypatch.setattr(
        lifecycle_clock,
        "_clock",
        None,
    )

    lifecycle_clock.configure_lifecycle_clock(
        lambda: datetime(
            2026, 11, 26,
            17, 30, 0,
            tzinfo=local_timezone,
        )
    )

    assert lifecycle_clock.lifecycle_now() == (
        "2026-11-26T12:00:00Z"
    )


def test_authoritative_clock_second_precision(
    monkeypatch,
):

    monkeypatch.setattr(
        lifecycle_clock,
        "_clock",
        lambda: datetime(
            2026, 11, 26,
            12, 0, 0, 999999,
            tzinfo=timezone.utc,
        ),
    )

    assert lifecycle_clock.lifecycle_now() == (
        "2026-11-26T12:00:00Z"
    )
