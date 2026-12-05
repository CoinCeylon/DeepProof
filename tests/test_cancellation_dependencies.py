"""
DeepProof - Cancellation Dependency Tests

Owner: Person 2
"""

import sqlite3

from dataclasses import FrozenInstanceError

import pytest

from request_management.app.services.cancellation_dependencies import (
    CancellationDependencies,
    CancellationEligibility,
    CancellationTransactionError,
    cancellation_transaction,
)

from request_management.app.services.request_creation_dependencies import (
    CreationMembership,
)



from datetime import datetime, timezone
from request_management.app.services.submission_service import SubmissionContext

SUBMISSION = SubmissionContext(
    submission_id="sub_550e8400-e29b-41d4-a716-446655440000",
    received_at=datetime(2026, 11, 23, 12, 1, tzinfo=timezone.utc),
)
ACCEPTED_AT = datetime(2026, 11, 23, 12, 3, tzinfo=timezone.utc)


def make_eligibility(eligible, reason_code, policy_version, evaluation_id):
    return CancellationEligibility(
        eligible=eligible,
        reason_code=reason_code,
        policy_version=policy_version,
        evaluation_id=evaluation_id,
        submission_id=SUBMISSION.submission_id,
        received_at=SUBMISSION.received_at,
        action="CANCEL_REQUEST",
        request_id="req_550e8400-e29b-41d4-a716-446655440000",
        circle_id="circle_perera",
        member_id="member_alex",
        requester_id="alex",
        expected_sender_id="mum",
        device_id="device_alex",
        stage="TRANSACTIONAL" if eligible else "PRELIMINARY",
        authoritative_result=object(),
    )


def unexpected_policy_call(**kwargs):
    pytest.fail("Unexpected policy dependency invocation")

# --------------------------------------------------
# 1. Fixtures
# --------------------------------------------------

@pytest.fixture
def eligibility():

    return make_eligibility(
        eligible=True,
        reason_code="ELIGIBLE_CANCELLATION",
        policy_version=1,
        evaluation_id="evaluation_001",
    )


@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("BEGIN IMMEDIATE")

    try:

        yield conn

    finally:

        conn.rollback()

        conn.close()


@pytest.fixture
def dependencies(eligibility):

    def connection_factory():

        return sqlite3.connect(":memory:")

    def membership_lookup(**kwargs):

        return CreationMembership(
            member_id="member_alex",
            user_id=kwargs["user_id"],
            circle_id=kwargs["circle_id"],
            active=True,
        )

    def eligibility_lookup(**kwargs):

        return eligibility

    def policy_acceptance(**kwargs):

        return "policy_decision_001"

    def finalisation_lookup(**kwargs):

        return None

    return CancellationDependencies(
        connection_factory=connection_factory,
        membership_lookup=membership_lookup,
        eligibility_lookup=eligibility_lookup,
        policy_acceptance=policy_acceptance,
        finalisation_lookup=finalisation_lookup,
        refusal_audit=unexpected_policy_call,
        idempotency_check=unexpected_policy_call,
    )


# --------------------------------------------------
# 2. Cancellation eligibility contract
# --------------------------------------------------

def test_cancellation_eligible_result(eligibility):

    assert eligibility.eligible is True

    assert eligibility.reason_code == "ELIGIBLE_CANCELLATION"

    assert eligibility.policy_version == 1

    assert eligibility.evaluation_id == "evaluation_001"


def test_cancellation_refused_result():

    result = make_eligibility(
        eligible=False,
        reason_code="POLICY_DENIED",
        policy_version=1,
        evaluation_id="evaluation_002",
    )

    assert result.eligible is False

    assert result.reason_code == "POLICY_DENIED"

    assert result.policy_version == 1

    assert result.evaluation_id == "evaluation_002"


@pytest.mark.parametrize(
    "field,value",
    [
        ("eligible", False),
        ("reason_code", "CHANGED"),
        ("policy_version", 2),
        ("evaluation_id", "evaluation_002"),
    ],
)
def test_cancellation_eligibility_immutable(
    eligibility,
    field,
    value,
):

    with pytest.raises(FrozenInstanceError):

        setattr(
            eligibility,
            field,
            value,
        )


# --------------------------------------------------
# 3. Cancellation dependency container
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "connection_factory",
        "membership_lookup",
        "eligibility_lookup",
        "policy_acceptance",
        "finalisation_lookup",
        "refusal_audit",
        "idempotency_check",
    ],
)
def test_cancellation_dependency_callable(
    dependencies,
    field,
):

    assert callable(
        getattr(dependencies, field)
    )


@pytest.mark.parametrize(
    "field",
    [
        "connection_factory",
        "membership_lookup",
        "eligibility_lookup",
        "policy_acceptance",
        "finalisation_lookup",
        "refusal_audit",
        "idempotency_check",
    ],
)
def test_cancellation_dependencies_immutable(
    dependencies,
    field,
):

    with pytest.raises(FrozenInstanceError):

        setattr(
            dependencies,
            field,
            None,
        )


# --------------------------------------------------
# 4. Dependency invocation examples
# --------------------------------------------------

def test_cancellation_connection_factory(
    dependencies,
):

    conn = dependencies.connection_factory()

    try:

        assert isinstance(
            conn,
            sqlite3.Connection,
        )

        assert conn.in_transaction is False

    finally:

        conn.close()


def test_cancellation_membership_lookup(
    dependencies,
    connection,
):

    result = dependencies.membership_lookup(
        circle_id="circle_perera",
        user_id="alex",
        connection=connection,
    )

    assert isinstance(
        result,
        CreationMembership,
    )

    assert result.member_id == "member_alex"

    assert result.user_id == "alex"

    assert result.circle_id == "circle_perera"

    assert result.active is True

    assert connection.in_transaction is True


def test_cancellation_eligibility_lookup(
    dependencies,
    connection,
    eligibility,
):

    result = dependencies.eligibility_lookup(
        submission_id=SUBMISSION.submission_id,
        received_at=SUBMISSION.received_at,
        expected_sender_id="mum",
        request_id=(
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        request_hash="a" * 64,
        circle_id="circle_perera",
        member_id="member_alex",
        requester_id="alex",
        authenticated_device_id="device_alex",
        policy_version=1,
        connection=connection,
    )

    assert result == eligibility

    assert connection.in_transaction is True


def test_cancellation_policy_acceptance(
    dependencies,
    connection,
    eligibility,
):

    result = dependencies.policy_acceptance(
        eligibility=eligibility,
        request_id=(
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        submission_id=SUBMISSION.submission_id,
        received_at=SUBMISSION.received_at,
        accepted_at=ACCEPTED_AT,
        connection=connection,
    )

    assert result == "policy_decision_001"

    assert connection.in_transaction is True


def test_cancellation_finalisation_absent(
    dependencies,
    connection,
):

    result = dependencies.finalisation_lookup(
        request_id=(
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        connection=connection,
    )

    assert result is None

    assert connection.in_transaction is True


# --------------------------------------------------
# 5. Cancellation transaction management
# --------------------------------------------------

@pytest.fixture
def transaction_database(tmp_path):

    database = tmp_path / "cancellation.sqlite3"

    conn = sqlite3.connect(database)

    try:

        conn.execute(
            "CREATE TABLE policy_records "
            "(decision_id TEXT PRIMARY KEY)"
        )

        conn.execute(
            "CREATE TABLE cancellation_records "
            "(request_id TEXT PRIMARY KEY)"
        )

        conn.commit()

    finally:

        conn.close()

    return database


def read_transaction_records(database):

    conn = sqlite3.connect(database)

    try:

        return (
            conn.execute(
                "SELECT * FROM policy_records"
            ).fetchall(),
            conn.execute(
                "SELECT * FROM cancellation_records"
            ).fetchall(),
        )

    finally:

        conn.close()


def test_cancellation_transaction_active():

    conn = sqlite3.connect(":memory:")

    with cancellation_transaction(
        lambda: conn
    ) as active:

        assert active is conn

        assert active.in_transaction is True


def test_cancellation_transaction_foreign_keys():

    with cancellation_transaction(
        lambda: sqlite3.connect(":memory:")
    ) as conn:

        assert conn.execute(
            "PRAGMA foreign_keys"
        ).fetchone() == (1,)


def test_cancellation_transaction_begin_immediate():

    conn = sqlite3.connect(":memory:")

    statements = []

    conn.set_trace_callback(statements.append)

    with cancellation_transaction(lambda: conn):

        assert "BEGIN IMMEDIATE" in statements


@pytest.mark.parametrize(
    "invalid_connection",
    [None, True, 123, "", [], {}],
)
def test_invalid_cancellation_connection(
    invalid_connection,
):

    with pytest.raises(
        CancellationTransactionError,
        match="a SQLite connection",
    ):

        with cancellation_transaction(
            lambda: invalid_connection
        ):

            pytest.fail(
                "Invalid connection must not be yielded."
            )


def test_existing_transaction_preserved():

    conn = sqlite3.connect(":memory:")

    try:

        conn.execute(
            "CREATE TABLE records (value TEXT)"
        )

        conn.execute("BEGIN IMMEDIATE")

        conn.execute(
            "INSERT INTO records VALUES ('original')"
        )

        with pytest.raises(
            CancellationTransactionError,
            match="a fresh connection",
        ):

            with cancellation_transaction(
                lambda: conn
            ):

                pytest.fail(
                    "Existing transaction must not be yielded."
                )

        assert conn.in_transaction is True

        assert conn.execute(
            "SELECT * FROM records"
        ).fetchall() == [("original",)]

    finally:

        conn.rollback()

        conn.close()


def test_cancellation_transaction_commits(
    transaction_database,
):

    with cancellation_transaction(
        lambda: sqlite3.connect(transaction_database)
    ) as conn:

        conn.execute(
            "INSERT INTO policy_records VALUES (?)",
            ("policy_001",),
        )

        conn.execute(
            "INSERT INTO cancellation_records VALUES (?)",
            ("request_001",),
        )

    assert read_transaction_records(
        transaction_database
    ) == (
        [("policy_001",)],
        [("request_001",)],
    )


@pytest.mark.parametrize(
    "error_type",
    [
        RuntimeError,
        ValueError,
        PermissionError,
        sqlite3.OperationalError,
        KeyboardInterrupt,
    ],
)
def test_cancellation_transaction_rolls_back(
    transaction_database,
    error_type,
):

    original_error = error_type(
        "Simulated transaction failure"
    )

    with pytest.raises(error_type) as captured:

        with cancellation_transaction(
            lambda: sqlite3.connect(
                transaction_database
            )
        ) as conn:

            conn.execute(
                "INSERT INTO policy_records VALUES (?)",
                ("policy_001",),
            )

            conn.execute(
                "INSERT INTO cancellation_records VALUES (?)",
                ("request_001",),
            )

            raise original_error

    assert captured.value is original_error

    assert read_transaction_records(
        transaction_database
    ) == ([], [])


def test_policy_write_rolled_back_on_cancellation_failure(
    transaction_database,
):

    with pytest.raises(
        RuntimeError,
        match="Cancellation persistence failed",
    ):

        with cancellation_transaction(
            lambda: sqlite3.connect(
                transaction_database
            )
        ) as conn:

            conn.execute(
                "INSERT INTO policy_records VALUES (?)",
                ("policy_001",),
            )

            raise RuntimeError(
                "Cancellation persistence failed"
            )

    assert read_transaction_records(
        transaction_database
    ) == ([], [])


# --------------------------------------------------
# 6. Transaction failure and connection cleanup
# --------------------------------------------------

def test_connection_closed_after_success():

    conn = sqlite3.connect(":memory:")

    with cancellation_transaction(lambda: conn):

        pass

    with pytest.raises(sqlite3.ProgrammingError):

        conn.execute("SELECT 1")


def test_connection_closed_after_failure():

    conn = sqlite3.connect(":memory:")

    with pytest.raises(
        RuntimeError,
        match="Processing failed",
    ):

        with cancellation_transaction(lambda: conn):

            raise RuntimeError("Processing failed")

    with pytest.raises(sqlite3.ProgrammingError):

        conn.execute("SELECT 1")


def test_connection_factory_failure_propagates():

    original_error = sqlite3.OperationalError(
        "Database unavailable"
    )

    def unavailable_factory():

        raise original_error

    with pytest.raises(
        sqlite3.OperationalError
    ) as captured:

        with cancellation_transaction(
            unavailable_factory
        ):

            pytest.fail(
                "Unavailable connection must not be yielded."
            )

    assert captured.value is original_error


@pytest.mark.parametrize(
    "termination",
    ["commit", "rollback"],
)
def test_unexpected_transaction_termination(
    termination,
):

    conn = sqlite3.connect(":memory:")

    with pytest.raises(
        CancellationTransactionError,
        match="terminated unexpectedly",
    ):

        with cancellation_transaction(
            lambda: conn
        ) as active:

            getattr(active, termination)()

    with pytest.raises(sqlite3.ProgrammingError):

        conn.execute("SELECT 1")


def test_commit_failure_rolls_back(
    transaction_database,
):

    class CommitFailureConnection(
        sqlite3.Connection
    ):

        def commit(self):

            raise sqlite3.OperationalError(
                "Simulated commit failure"
            )

    conn = sqlite3.connect(
        transaction_database,
        factory=CommitFailureConnection,
    )

    with pytest.raises(
        sqlite3.OperationalError,
        match="Simulated commit failure",
    ):

        with cancellation_transaction(
            lambda: conn
        ) as active:

            active.execute(
                "INSERT INTO policy_records VALUES (?)",
                ("policy_001",),
            )

            active.execute(
                "INSERT INTO cancellation_records VALUES (?)",
                ("request_001",),
            )

    assert read_transaction_records(
        transaction_database
    ) == ([], [])

    with pytest.raises(sqlite3.ProgrammingError):

        conn.execute("SELECT 1")


def test_transaction_setup_failure_closes_connection():

    class BeginFailureConnection(
        sqlite3.Connection
    ):

        def execute(self, sql, *args, **kwargs):

            if sql == "BEGIN IMMEDIATE":

                raise sqlite3.OperationalError(
                    "Simulated transaction setup failure"
                )

            return super().execute(
                sql, *args, **kwargs
            )

    conn = sqlite3.connect(
        ":memory:",
        factory=BeginFailureConnection,
    )

    with pytest.raises(
        sqlite3.OperationalError,
        match="Simulated transaction setup failure",
    ):

        with cancellation_transaction(lambda: conn):

            pytest.fail(
                "Failed transaction must not be yielded."
            )

    with pytest.raises(sqlite3.ProgrammingError):

        conn.execute("SELECT 1")


def test_foreign_key_violation_rolls_back(
    tmp_path,
):

    database = tmp_path / "foreign_keys.sqlite3"

    conn = sqlite3.connect(database)

    try:

        conn.execute(
            "CREATE TABLE parent "
            "(id INTEGER PRIMARY KEY)"
        )

        conn.execute(
            "CREATE TABLE child "
            "(parent_id INTEGER REFERENCES parent(id))"
        )

        conn.commit()

    finally:

        conn.close()

    with pytest.raises(sqlite3.IntegrityError):

        with cancellation_transaction(
            lambda: sqlite3.connect(database)
        ) as active:

            active.execute(
                "INSERT INTO parent VALUES (1)"
            )

            active.execute(
                "INSERT INTO child VALUES (999)"
            )

    conn = sqlite3.connect(database)

    try:

        assert conn.execute(
            "SELECT * FROM parent"
        ).fetchall() == []

        assert conn.execute(
            "SELECT * FROM child"
        ).fetchall() == []

    finally:

        conn.close()


@pytest.mark.parametrize("field", ["submission_id", "received_at", "action", "request_id", "circle_id", "member_id", "requester_id", "expected_sender_id", "device_id", "stage", "authoritative_result"])
def test_extended_eligibility_immutable(eligibility, field):
    with pytest.raises(FrozenInstanceError):
        setattr(eligibility, field, None)
