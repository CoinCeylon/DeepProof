import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, ContextManager, Iterator

import pytest

from policy.services import eligibility_service as eligibility
from policy.services.eligibility_service import PolicyDependencies
from policy.services.policy_config_service import default_policy
from policy.models.proof import MidnightProofSubmission
from policy.repositories.policy_repository import (
    init_policy_tables,
    save_policy_snapshot,
)

from .fakes import (
    CIRCLE,
    COMMIT,
    HASH,
    T0,
    Clock,
    FakeDevices,
    FakeMemberships,
    FakeRequests,
    FakeVerifier,
    make_request,
    seeded_members,
)


class FakeFinalisations:
    """Fake finalisation source for eligibility tests."""

    def __init__(self):
        self.records: dict[str, dict] = {}

    def get_finalisation_record(
        self,
        request_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> dict | None:
        return self.records.get(request_id)


# ---------------------------------------------------------
# Environment type
# ---------------------------------------------------------

@dataclass
class Env:
    """Typed container for the shared test environment."""

    clock: Clock
    members: FakeMemberships
    devices: FakeDevices
    requests: FakeRequests
    verifier: FakeVerifier
    finalisations: FakeFinalisations

    get_connection: Callable[[], sqlite3.Connection]
    transaction: Callable[[], ContextManager[sqlite3.Connection]]

    deps: PolicyDependencies
    proof: MidnightProofSubmission


# ---------------------------------------------------------
# Test environment fixture
# ---------------------------------------------------------

@pytest.fixture
def env(tmp_path) -> Iterator[Env]:
    """Create an isolated database and configured test service."""

    db_path = str(tmp_path / "test.db")

    def get_connection() -> sqlite3.Connection:
        connection = sqlite3.connect(
            db_path,
            timeout=10.0,
        )

        connection.execute("PRAGMA foreign_keys = ON")

        return connection

    @contextmanager
    def transaction() -> Iterator[sqlite3.Connection]:
        connection = get_connection()

        try:
            connection.execute("BEGIN IMMEDIATE")

            yield connection

            connection.commit()

        except BaseException:
            connection.rollback()
            raise

        finally:
            connection.close()

    # -----------------------------------------------------
    # Initialise the isolated database
    # -----------------------------------------------------

    with transaction() as connection:
        init_policy_tables(connection)

        save_policy_snapshot(
            connection,
            default_policy(CIRCLE, 1),
            T0,
        )

    # -----------------------------------------------------
    # Create fake dependencies
    # -----------------------------------------------------

    clock = Clock(T0)

    members = FakeMemberships(seeded_members())

    devices = FakeDevices()

    requests = FakeRequests(clock)

    finalisations = FakeFinalisations()

    requests.contexts["req_1"] = make_request()

    verifier = FakeVerifier(clock)

    # -----------------------------------------------------
    # Create the proof submission
    # -----------------------------------------------------

    proof = MidnightProofSubmission(
    proof="proof-bytes",
    circle_id=CIRCLE,
    action="CORROBORATE",
    request_id="req_1",
    request_hash=HASH,
    challenge_id="ch_1",
    challenge_commitment=COMMIT,
    policy_version=1,
    response="SUPPORTS_REQUEST",
)

    # -----------------------------------------------------
    # Configure dependencies
    # -----------------------------------------------------

    deps = PolicyDependencies(
        memberships=members,
        devices=devices,
        requests=requests,
        finalisations=finalisations,
        verifier=verifier,
        now=clock,
        get_connection=get_connection,
        transaction=transaction,
        allowed_verification_modes=frozenset({
            "REAL_MIDNIGHT",
            "TEST_FAKE",
        }),
        verifier_timeout_seconds=1.0,
        max_concurrent_verifications=4,
        max_proof_age_seconds=120,
    )

    test_env = Env(
        clock=clock,
        members=members,
        devices=devices,
        requests=requests,
        finalisations=finalisations,
        verifier=verifier,
        get_connection=get_connection,
        transaction=transaction,
        deps=deps,
        proof=proof,
    )

    # -----------------------------------------------------
    # Configure the eligibility service
    # -----------------------------------------------------

    eligibility.configure(deps)

    try:
        yield test_env

    finally:
        # -------------------------------------------------
        # Clean up the global eligibility state
        # -------------------------------------------------

        executor = getattr(
            eligibility,
            "_executor",
            None,
        )

        if executor is not None:
            executor.shutdown(
                wait=False,
                cancel_futures=True,
            )

        eligibility._executor = None
        eligibility._deps = None
        eligibility._slots = None