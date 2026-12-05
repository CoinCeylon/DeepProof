"""Person 1 credential registry regression tests.

All commitments used here are simulated test values.
No real credential secrets or Midnight proofs are used.
"""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from app import database, clock
from app import membership_service
from app import device_registry
from app import credential_registry as registry

from app.integrated_database import (
    initialize_integrated_database,
)


MEMBER = "member_perera_dilini"
OTHER_MEMBER = "member_perera_kamal"


@pytest.fixture
def environment(tmp_path, monkeypatch):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "credential-test.db",
    )

    clock.reset_time()

    initialize_integrated_database()

    device_registry.provision_demo_devices()

    membership_service.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )

    state = {
        "now": clock.now().replace(microsecond=0)
            + timedelta(seconds=10)
    }

    monkeypatch.setattr(
        clock,
        "now",
        lambda: state["now"],
    )

    yield state

    clock.reset_time()


def advance(environment, seconds=1):

    environment["now"] += timedelta(
        seconds=seconds
    )

    return environment["now"]


def issue(environment, **overrides):

    arguments = {
        "member_id": MEMBER,
        "credential_commitment": "TEST_COMMITMENT_1",
        "commitment_version": 1,
        "expires_at": (
            environment["now"]
            + timedelta(hours=1)
        ),
    }

    arguments.update(overrides)

    return registry.issue_credential(**arguments)


def replace(environment, previous, **overrides):

    arguments = {
        "member_id": MEMBER,
        "expected_credential_id": previous[
            "credentialId"
        ],
        "credential_commitment": "TEST_COMMITMENT_2",
        "commitment_version": 1,
        "expires_at": (
            environment["now"]
            + timedelta(hours=1)
        ),
    }

    arguments.update(overrides)

    return registry.replace_credential(**arguments)


def test_initial_lookup(environment):

    assert registry.get_member_credential(
        MEMBER
    ) is None

    assert registry.get_member_credential_history(
        MEMBER
    ) == []


def test_unknown_credential(environment):

    assert registry.get_credential_by_id(
        "cred_missing"
    ) is None

    assert not registry.is_credential_valid_at(
        "cred_missing",
        environment["now"],
    )


def test_issuance_return_model(environment):

    record = issue(environment)

    assert set(record) == {
        "credentialId",
        "memberId",
        "credentialCommitment",
        "commitmentVersion",
        "credentialVersion",
        "status",
        "createdAt",
        "expiresAt",
        "revokedAt",
    }

    assert record["credentialId"].startswith(
        "cred_"
    )

    assert record["memberId"] == MEMBER
    assert record["credentialVersion"] == 1
    assert record["commitmentVersion"] == 1
    assert record["status"] == "ACTIVE"
    assert record["revokedAt"] is None


def test_latest_and_exact_lookup(environment):

    record = issue(environment)

    assert registry.get_member_credential(
        MEMBER
    ) == record

    assert registry.get_credential_by_id(
        record["credentialId"]
    ) == record


def test_before_issuance_invalid(environment):

    record = issue(environment)

    assert not registry.is_credential_valid_at(
        record["credentialId"],
        environment["now"] - timedelta(seconds=1),
    )


def test_exact_issuance_valid(environment):

    record = issue(environment)

    assert registry.is_credential_valid_at(
        record["credentialId"],
        environment["now"],
    )


def test_just_before_expiry_valid(environment):

    expiry = (
        environment["now"]
        + timedelta(seconds=10)
    )

    record = issue(
        environment,
        expires_at=expiry,
    )

    assert registry.is_credential_valid_at(
        record["credentialId"],
        expiry - timedelta(seconds=1),
    )


def test_exact_expiry_invalid(environment):

    expiry = (
        environment["now"]
        + timedelta(seconds=10)
    )

    record = issue(
        environment,
        expires_at=expiry,
    )

    assert not registry.is_credential_valid_at(
        record["credentialId"],
        expiry,
    )


def test_after_expiry_invalid(environment):

    expiry = (
        environment["now"]
        + timedelta(seconds=10)
    )

    record = issue(
        environment,
        expires_at=expiry,
    )

    assert not registry.is_credential_valid_at(
        record["credentialId"],
        expiry + timedelta(seconds=1),
    )


def test_expired_record_remains_retrievable(
    environment,
):

    record = issue(
        environment,
        expires_at=(
            environment["now"]
            + timedelta(seconds=5)
        ),
    )

    advance(environment, 6)

    assert registry.get_member_credential(
        MEMBER
    ) == record

    assert registry.get_member_credential_at(
        MEMBER,
        environment["now"],
    ) is None


def test_replace_preserves_original(
    environment,
):

    first = issue(environment)

    advance(environment)

    second = replace(environment, first)

    original = registry.get_credential_by_id(
        first["credentialId"]
    )

    assert original["status"] == "REVOKED"

    assert original["credentialCommitment"] == (
        first["credentialCommitment"]
    )

    assert original["createdAt"] == (
        first["createdAt"]
    )

    assert second["credentialVersion"] == 2

    assert second["credentialId"] != (
        first["credentialId"]
    )


def test_replacement_boundary(environment):

    first = issue(environment)

    original_time = environment["now"]

    advance(environment)

    second = replace(environment, first)

    assert registry.is_credential_valid_at(
        first["credentialId"],
        original_time,
    )

    assert not registry.is_credential_valid_at(
        first["credentialId"],
        environment["now"],
    )

    assert registry.is_credential_valid_at(
        second["credentialId"],
        environment["now"],
    )


def test_historical_member_lookup(environment):

    first = issue(environment)

    original_time = environment["now"]

    advance(environment)

    second = replace(environment, first)

    old = registry.get_member_credential_at(
        MEMBER,
        original_time,
    )

    current = registry.get_member_credential_at(
        MEMBER,
        environment["now"],
    )

    assert old["credentialId"] == (
        first["credentialId"]
    )

    assert current["credentialId"] == (
        second["credentialId"]
    )


def test_commitment_and_credential_versions(
    environment,
):

    first = issue(environment)

    advance(environment)

    second = replace(environment, first)

    advance(environment)

    third = replace(
        environment,
        second,
        credential_commitment="TEST_COMMITMENT_3",
        commitment_version=2,
    )

    assert third["credentialVersion"] == 3
    assert third["commitmentVersion"] == 2


def test_versions_are_per_member(environment):

    first = issue(environment)

    second = issue(
        environment,
        member_id=OTHER_MEMBER,
        credential_commitment="OTHER_TEST_COMMITMENT",
    )

    assert first["credentialVersion"] == 1
    assert second["credentialVersion"] == 1


def test_duplicate_active_issuance_rejected(
    environment,
):

    issue(environment)

    advance(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):
        issue(
            environment,
            credential_commitment="TEST_OTHER",
        )


def test_stale_replacement_rejected(environment):

    first = issue(environment)

    advance(environment)

    second = replace(environment, first)

    advance(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):
        replace(
            environment,
            first,
            credential_commitment="TEST_STALE",
        )

    assert registry.get_member_credential(
        MEMBER
    ) == second


def test_same_second_replacement_rejected(
    environment,
):

    first = issue(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):
        replace(environment, first)


def test_same_second_revocation_rejected(
    environment,
):

    first = issue(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):
        registry.revoke_credential(
            credential_id=first["credentialId"],
        )


def test_revocation_preserves_historical_validity(
    environment,
):

    record = issue(environment)

    original_time = environment["now"]

    advance(environment)

    revoked = registry.revoke_credential(
        credential_id=record["credentialId"],
    )

    assert revoked["status"] == "REVOKED"

    assert registry.is_credential_valid_at(
        record["credentialId"],
        original_time,
    )

    assert not registry.is_credential_valid_at(
        record["credentialId"],
        environment["now"],
    )


def test_revocation_idempotent(environment):

    record = issue(environment)

    advance(environment)

    first = registry.revoke_credential(
        credential_id=record["credentialId"],
    )

    advance(environment)

    second = registry.revoke_credential(
        credential_id=record["credentialId"],
    )

    assert first == second


def test_unknown_revocation_rejected(environment):

    with pytest.raises(
        registry.UnknownCredentialError
    ):
        registry.revoke_credential(
            credential_id="cred_missing",
        )


def test_issue_after_revocation(environment):

    first = issue(environment)

    advance(environment)

    registry.revoke_credential(
        credential_id=first["credentialId"],
    )

    advance(environment)

    second = issue(
        environment,
        credential_commitment="TEST_COMMITMENT_2",
    )

    assert second["credentialVersion"] == 2

    assert len(
        registry.get_member_credential_history(
            MEMBER
        )
    ) == 2


def test_commitment_reuse_rejected(environment):

    first = issue(environment)

    advance(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):
        replace(
            environment,
            first,
            credential_commitment=(
                first["credentialCommitment"]
            ),
        )


def test_unknown_member_rejected(environment):

    with pytest.raises(
        registry.CredentialRegistryError
    ):
        issue(
            environment,
            member_id="member_missing",
        )


@pytest.mark.parametrize(
    "invalid_version",
    [0, -1, True, False, 1.5, "1", None],
)
def test_invalid_commitment_version(
    environment,
    invalid_version,
):

    with pytest.raises(ValueError):
        issue(
            environment,
            commitment_version=invalid_version,
        )


@pytest.mark.parametrize(
    "invalid_commitment",
    ["", " ", " padded ", None, 123],
)
def test_invalid_commitment_input(
    environment,
    invalid_commitment,
):

    with pytest.raises(ValueError):
        issue(
            environment,
            credential_commitment=invalid_commitment,
        )


def test_expiry_at_issuance_rejected(environment):

    with pytest.raises(ValueError):
        issue(
            environment,
            expires_at=environment["now"],
        )


def test_expiry_before_issuance_rejected(
    environment,
):

    with pytest.raises(ValueError):
        issue(
            environment,
            expires_at=(
                environment["now"]
                - timedelta(seconds=1)
            ),
        )


def test_naive_expiry_rejected(environment):

    with pytest.raises(ValueError):
        issue(
            environment,
            expires_at=datetime(2030, 1, 1),
        )


def test_naive_validity_timestamp_rejected(
    environment,
):

    record = issue(environment)

    with pytest.raises(ValueError):
        registry.is_credential_valid_at(
            record["credentialId"],
            datetime(2030, 1, 1),
        )


def test_non_utc_timestamp_normalized(environment):

    record = issue(environment)

    offset = timezone(
        timedelta(hours=5, minutes=30)
    )

    local_time = environment["now"].astimezone(
        offset
    )

    assert registry.is_credential_valid_at(
        record["credentialId"],
        local_time,
    )


def test_caller_owned_issuance_rollback(
    environment,
):

    with pytest.raises(
        RuntimeError,
        match="rollback test",
    ):

        with database.transaction() as conn:

            record = issue(
                environment,
                connection=conn,
            )

            assert conn.in_transaction

            assert registry.get_credential_by_id(
                record["credentialId"],
                connection=conn,
            ) == record

            raise RuntimeError("rollback test")

    assert registry.get_member_credential(
        MEMBER
    ) is None


def test_caller_owned_commit(environment):

    with database.transaction() as conn:

        record = issue(
            environment,
            connection=conn,
        )

        assert conn.in_transaction

    assert registry.get_member_credential(
        MEMBER
    ) == record


def test_inactive_transaction_rejected(
    environment,
):

    with closing(
        database.get_connection()
    ) as conn:

        assert not conn.in_transaction

        with pytest.raises(
            registry.CredentialRegistryError
        ):
            issue(
                environment,
                connection=conn,
            )


def test_replacement_rollback_on_insert_failure(
    environment,
    monkeypatch,
):

    first = issue(environment)

    advance(environment)

    def fail_insert(**kwargs):
        raise RuntimeError("injected failure")

    monkeypatch.setattr(
        registry,
        "_insert_credential",
        fail_insert,
    )

    with database.transaction() as conn:

        with pytest.raises(
            RuntimeError,
            match="injected failure",
        ):
            replace(
                environment,
                first,
                connection=conn,
            )

        assert conn.in_transaction

        assert registry.get_credential_by_id(
            first["credentialId"],
            connection=conn,
        ) == first

    assert registry.get_member_credential(
        MEMBER
    ) == first


def test_immutable_commitment(environment):

    record = issue(environment)

    with pytest.raises(sqlite3.IntegrityError):

        with database.transaction() as conn:

            conn.execute(
                """
                UPDATE member_credentials
                SET credential_commitment = ?
                WHERE credential_id = ?
                """,
                (
                    "MODIFIED_TEST_COMMITMENT",
                    record["credentialId"],
                ),
            )


def test_credential_deletion_rejected(environment):

    record = issue(environment)

    with pytest.raises(sqlite3.IntegrityError):

        with database.transaction() as conn:

            conn.execute(
                """
                DELETE FROM member_credentials
                WHERE credential_id = ?
                """,
                (record["credentialId"],),
            )


def test_revoked_record_immutable(environment):

    record = issue(environment)

    advance(environment)

    registry.revoke_credential(
        credential_id=record["credentialId"],
    )

    with pytest.raises(sqlite3.IntegrityError):

        with database.transaction() as conn:

            conn.execute(
                """
                UPDATE member_credentials
                SET status = 'ACTIVE',
                    revoked_at = NULL
                WHERE credential_id = ?
                """,
                (record["credentialId"],),
            )


def test_insert_or_replace_cannot_overwrite(
    environment,
):

    record = issue(environment)

    with pytest.raises(sqlite3.IntegrityError):

        with database.transaction() as conn:

            conn.execute(
                """
                INSERT OR REPLACE INTO member_credentials
                SELECT *
                FROM member_credentials
                WHERE credential_id = ?
                """,
                (record["credentialId"],),
            )


def test_reinitialization_preserves_credentials(
    environment,
):

    record = issue(environment)

    database.initialize_database()

    assert registry.get_member_credential(
        MEMBER
    ) == record


def test_database_integrity(environment):

    issue(environment)

    with closing(
        database.get_connection()
    ) as conn:

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


# --------------------------------------------------
# Additional integration and concurrency safeguards
# --------------------------------------------------

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


def test_concurrent_credential_issuance(environment):

    barrier = Barrier(2)

    def worker(number):

        barrier.wait(timeout=10)

        try:

            record = issue(
                environment,
                credential_commitment=(
                    f"TEST_CONCURRENT_{number}"
                ),
            )

            return ("accepted", record)

        except registry.CredentialConflictError:

            return ("conflict", None)

    with ThreadPoolExecutor(max_workers=2) as executor:

        results = list(
            executor.map(worker, [1, 2])
        )

    outcomes = sorted(
        result[0] for result in results
    )

    assert outcomes == [
        "accepted",
        "conflict",
    ]

    history = registry.get_member_credential_history(
        MEMBER
    )

    assert len(history) == 1
    assert history[0]["credentialVersion"] == 1
    assert history[0]["status"] == "ACTIVE"


def test_concurrent_credential_replacement(
    environment,
):

    first = issue(environment)

    advance(environment)

    barrier = Barrier(2)

    def worker(number):

        barrier.wait(timeout=10)

        try:

            record = replace(
                environment,
                first,
                credential_commitment=(
                    f"TEST_REPLACEMENT_{number}"
                ),
            )

            return ("accepted", record)

        except registry.CredentialConflictError:

            return ("conflict", None)

    with ThreadPoolExecutor(max_workers=2) as executor:

        results = list(
            executor.map(worker, [1, 2])
        )

    outcomes = sorted(
        result[0] for result in results
    )

    assert outcomes == [
        "accepted",
        "conflict",
    ]

    history = registry.get_member_credential_history(
        MEMBER
    )

    assert len(history) == 2
    assert history[0]["status"] == "REVOKED"
    assert history[1]["status"] == "ACTIVE"
    assert history[1]["credentialVersion"] == 2


@pytest.mark.parametrize(
    "status",
    ["SUSPENDED", "REMOVED"],
)
def test_inactive_member_cannot_receive_credential(
    environment,
    status,
):

    member = membership_service.get_member_by_id(
        MEMBER
    )

    membership_service.update_demo_membership(
        MEMBER,
        status=status,
        roles=member["roles"],
        permissions=member["permissions"],
        reason="Credential eligibility test",
    )

    with pytest.raises(
        registry.CredentialConflictError
    ):

        issue(environment)

    assert registry.get_member_credential(
        MEMBER
    ) is None


def test_suspended_member_cannot_replace_credential(
    environment,
):

    first = issue(environment)

    advance(environment)

    member = membership_service.get_member_by_id(
        MEMBER
    )

    membership_service.update_demo_membership(
        MEMBER,
        status="SUSPENDED",
        roles=member["roles"],
        permissions=member["permissions"],
        reason="Credential replacement test",
    )

    with pytest.raises(
        registry.CredentialConflictError
    ):

        replace(environment, first)

    assert registry.get_member_credential(
        MEMBER
    ) == first


def test_database_failure_propagates(
    environment,
    monkeypatch,
):

    def unavailable():

        raise sqlite3.OperationalError(
            "Test database unavailable"
        )

    monkeypatch.setattr(
        database,
        "get_connection",
        unavailable,
    )

    with pytest.raises(sqlite3.OperationalError):

        registry.get_member_credential(MEMBER)


def test_membership_dependency_failure_propagates(
    environment,
    monkeypatch,
):

    def unavailable(*args, **kwargs):

        raise RuntimeError(
            "Test membership dependency unavailable"
        )

    monkeypatch.setattr(
        membership_service,
        "get_member_by_id",
        unavailable,
    )

    with pytest.raises(
        RuntimeError,
        match="Test membership dependency unavailable",
    ):

        issue(environment)

    assert registry.get_member_credential(
        MEMBER
    ) is None


def test_incomplete_history_rejected(environment):

    created = clock.format_timestamp(
        environment["now"]
    )

    expires = clock.format_timestamp(
        environment["now"] + timedelta(hours=1)
    )

    with database.transaction() as conn:

        conn.execute(
            """
            INSERT INTO member_credentials (
                credential_id,
                member_id,
                credential_commitment,
                commitment_version,
                credential_version,
                status,
                created_at,
                expires_at,
                revoked_at
            )
            VALUES (?, ?, ?, 1, 3, 'ACTIVE', ?, ?, NULL)
            """,
            (
                "cred_incomplete_test",
                MEMBER,
                "TEST_INCOMPLETE_HISTORY",
                created,
                expires,
            ),
        )

    with pytest.raises(
        registry.CredentialHistoryUnavailable
    ):

        registry.get_member_credential_history(
            MEMBER
        )

    with pytest.raises(
        registry.CredentialHistoryUnavailable
    ):

        registry.get_member_credential_at(
            MEMBER,
            environment["now"],
        )


def test_expired_credential_can_be_replaced(
    environment,
):

    first = issue(
        environment,
        expires_at=(
            environment["now"]
            + timedelta(seconds=5)
        ),
    )

    advance(environment, 10)

    assert not registry.is_credential_valid_at(
        first["credentialId"],
        environment["now"],
    )

    second = replace(environment, first)

    assert second["credentialVersion"] == 2
    assert second["status"] == "ACTIVE"


def test_clock_reversal_blocks_replacement(
    environment,
):

    first = issue(environment)

    advance(environment, -1)

    with pytest.raises(
        registry.CredentialConflictError
    ):

        replace(environment, first)

    assert registry.get_member_credential(
        MEMBER
    ) == first


def test_member_validity_is_separate_from_credential(
    environment,
):

    record = issue(environment)

    advance(environment)

    member = membership_service.get_member_by_id(
        MEMBER
    )

    membership_service.update_demo_membership(
        MEMBER,
        status="SUSPENDED",
        roles=member["roles"],
        permissions=member["permissions"],
        reason="Separate eligibility test",
    )

    assert registry.is_credential_valid_at(
        record["credentialId"],
        environment["now"],
    )

    assert membership_service.get_member_by_id(
        MEMBER
    )["status"] == "SUSPENDED"


# --------------------------------------------------
# Authoritative retrieval history consistency
# --------------------------------------------------

@pytest.mark.parametrize(
    "lookup",
    [
        "latest",
        "exact",
        "validity",
        "historical",
    ],
)
def test_authoritative_lookup_rejects_incomplete_history(
    environment,
    lookup,
):

    created = clock.format_timestamp(
        environment["now"]
    )

    expires = clock.format_timestamp(
        environment["now"]
        + timedelta(hours=1)
    )

    credential_id = "cred_incomplete_lookup_test"

    with database.transaction() as conn:

        conn.execute(
            """
            INSERT INTO member_credentials (
                credential_id,
                member_id,
                credential_commitment,
                commitment_version,
                credential_version,
                status,
                created_at,
                expires_at,
                revoked_at
            )
            VALUES (?, ?, ?, 1, 3, 'ACTIVE', ?, ?, NULL)
            """,
            (
                credential_id,
                MEMBER,
                "TEST_INCOMPLETE_LOOKUP_HISTORY",
                created,
                expires,
            ),
        )

    with pytest.raises(
        registry.CredentialHistoryUnavailable
    ):

        if lookup == "latest":

            registry.get_member_credential(
                MEMBER
            )

        elif lookup == "exact":

            registry.get_credential_by_id(
                credential_id
            )

        elif lookup == "validity":

            registry.is_credential_valid_at(
                credential_id,
                environment["now"],
            )

        else:

            registry.get_member_credential_at(
                MEMBER,
                environment["now"],
            )


def test_exact_lookup_preserves_caller_snapshot(
    environment,
):

    with database.transaction() as conn:

        record = issue(
            environment,
            connection=conn,
        )

        assert registry.get_credential_by_id(
            record["credentialId"],
            connection=conn,
        ) == record

        assert registry.get_member_credential(
            MEMBER,
            connection=conn,
        ) == record

        assert conn.in_transaction


def test_historical_lookup_after_multiple_replacements(
    environment,
):

    first_time = environment["now"]

    first = issue(environment)

    advance(environment)

    second_time = environment["now"]

    second = replace(
        environment,
        first,
    )

    advance(environment)

    third_time = environment["now"]

    third = replace(
        environment,
        second,
        credential_commitment="TEST_THIRD_CREDENTIAL",
    )

    for record, instant in (
        (first, first_time),
        (second, second_time),
        (third, third_time),
    ):

        historical = registry.get_member_credential_at(
            MEMBER,
            instant,
        )

        assert historical["credentialId"] == (
            record["credentialId"]
        )

        assert registry.is_credential_valid_at(
            record["credentialId"],
            instant,
        )

    assert registry.get_member_credential(
        MEMBER
    ) == third



# --------------------------------------------------
# Midnight-compatible credential issuance v1
# --------------------------------------------------

from app.credential_commitment import (
    calculate_credential_commitment,
)


V1_TEST_SECRET = bytes(range(32))


def issue_v1(environment, **overrides):

    arguments = {
        "member_id": MEMBER,
        "secret": V1_TEST_SECRET,
        "expires_at": (
            environment["now"]
            + timedelta(hours=1)
        ),
    }

    arguments.update(overrides)

    return registry.issue_credential_v1(**arguments)


def test_v1_issuance_binds_persisted_credential_id(
    environment,
):

    record = issue_v1(environment)

    expected = calculate_credential_commitment(
        member_id=MEMBER,
        credential_id=record["credentialId"],
        secret=V1_TEST_SECRET,
    )

    assert record["credentialCommitment"] == expected

    assert record["commitmentVersion"] == 1

    assert record["credentialVersion"] == 1

    assert record["credentialId"].startswith("cred_")

    assert registry.get_credential_by_id(
        record["credentialId"]
    ) == record


def test_v1_issuance_preserves_public_record_model(
    environment,
):

    record = issue_v1(environment)

    assert set(record) == {
        "credentialId",
        "memberId",
        "credentialCommitment",
        "commitmentVersion",
        "credentialVersion",
        "status",
        "createdAt",
        "expiresAt",
        "revokedAt",
    }


def test_v1_credential_is_currently_valid(
    environment,
):

    record = issue_v1(environment)

    assert registry.is_credential_valid_at(
        record["credentialId"],
        environment["now"],
    )


def test_v1_duplicate_active_credential_refused(
    environment,
):

    original = issue_v1(environment)

    advance(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):
        issue_v1(environment)

    assert registry.get_member_credential(
        MEMBER
    ) == original

    assert registry.get_member_credential_history(
        MEMBER
    ) == [original]


def test_v1_cannot_bypass_legacy_active_credential(
    environment,
):

    original = issue(environment)

    advance(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):
        issue_v1(environment)

    assert registry.get_member_credential(
        MEMBER
    ) == original


def test_legacy_cannot_bypass_v1_active_credential(
    environment,
):

    original = issue_v1(environment)

    advance(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):
        issue(environment)

    assert registry.get_member_credential(
        MEMBER
    ) == original


@pytest.mark.parametrize(
    "secret",
    [
        b"",
        b"x" * 31,
        b"x" * 33,
        None,
        "invalid",
    ],
)
def test_v1_invalid_secret_creates_no_record(
    environment,
    secret,
):

    with pytest.raises(ValueError):

        issue_v1(
            environment,
            secret=secret,
        )

    assert registry.get_member_credential_history(
        MEMBER
    ) == []


def test_v1_expired_issuance_refused(
    environment,
):

    with pytest.raises(ValueError):

        issue_v1(
            environment,
            expires_at=environment["now"],
        )

    assert registry.get_member_credential_history(
        MEMBER
    ) == []


def test_v1_suspended_member_refused(
    environment,
):

    member = membership_service.get_member_by_id(
        MEMBER
    )

    membership_service.update_demo_membership(
        MEMBER,
        status="SUSPENDED",
        roles=member["roles"],
        permissions=member["permissions"],
        reason="V1 credential eligibility test",
    )

    with pytest.raises(
        registry.CredentialConflictError
    ):
        issue_v1(environment)

    assert registry.get_member_credential_history(
        MEMBER
    ) == []


def test_v1_caller_owned_transaction_rollback(
    environment,
):

    with pytest.raises(
        RuntimeError,
        match="v1 rollback test",
    ):

        with database.transaction() as conn:

            record = issue_v1(
                environment,
                connection=conn,
            )

            assert registry.get_credential_by_id(
                record["credentialId"],
                connection=conn,
            ) == record

            assert conn.in_transaction

            raise RuntimeError("v1 rollback test")

    assert registry.get_member_credential_history(
        MEMBER
    ) == []


def test_v1_caller_owned_transaction_commit(
    environment,
):

    with database.transaction() as conn:

        record = issue_v1(
            environment,
            connection=conn,
        )

        assert conn.in_transaction

    assert registry.get_member_credential(
        MEMBER
    ) == record


def test_v1_reissue_after_revocation(
    environment,
):

    original = issue_v1(environment)

    advance(environment)

    registry.revoke_credential(
        credential_id=original["credentialId"],
    )

    advance(environment)

    second = issue_v1(
        environment,
        secret=bytes([255]) * 32,
    )

    assert second["credentialVersion"] == 2

    assert second["credentialId"] != (
        original["credentialId"]
    )

    assert second["credentialCommitment"] != (
        original["credentialCommitment"]
    )

    history = registry.get_member_credential_history(
        MEMBER
    )

    assert len(history) == 2

    assert history[0]["status"] == "REVOKED"

    assert history[1]["status"] == "ACTIVE"


def test_v1_distinct_members_have_distinct_commitments(
    environment,
):

    first = issue_v1(environment)

    second = issue_v1(
        environment,
        member_id=OTHER_MEMBER,
    )

    assert first["credentialId"] != (
        second["credentialId"]
    )

    assert first["credentialCommitment"] != (
        second["credentialCommitment"]
    )



# --------------------------------------------------
# Midnight-compatible credential replacement v1
# --------------------------------------------------

V1_REPLACEMENT_SECRET = bytes([255]) * 32


def replace_v1(environment, previous, **overrides):

    arguments = {
        "member_id": MEMBER,
        "expected_credential_id": previous["credentialId"],
        "secret": V1_REPLACEMENT_SECRET,
        "expires_at": (
            environment["now"]
            + timedelta(hours=1)
        ),
    }

    arguments.update(overrides)

    return registry.replace_credential_v1(**arguments)


def test_v1_replacement_binds_new_identity(environment):

    original = issue_v1(environment)

    advance(environment)

    replacement = replace_v1(
        environment,
        original,
    )

    assert replacement["credentialId"] != (
        original["credentialId"]
    )

    expected = calculate_credential_commitment(
        member_id=MEMBER,
        credential_id=replacement["credentialId"],
        secret=V1_REPLACEMENT_SECRET,
    )

    assert replacement["credentialCommitment"] == expected

    assert replacement["commitmentVersion"] == 1

    assert replacement["credentialVersion"] == 2

    assert replacement["status"] == "ACTIVE"

    assert registry.get_member_credential(
        MEMBER
    ) == replacement


def test_v1_replacement_preserves_history(environment):

    original = issue_v1(environment)

    advance(environment)

    replacement = replace_v1(
        environment,
        original,
    )

    history = registry.get_member_credential_history(
        MEMBER
    )

    assert len(history) == 2

    assert history[0]["status"] == "REVOKED"

    assert history[0]["credentialId"] == (
        original["credentialId"]
    )

    assert history[0]["credentialCommitment"] == (
        original["credentialCommitment"]
    )

    assert history[0]["revokedAt"] == (
        replacement["createdAt"]
    )

    assert history[1] == replacement


def test_v1_replacement_historical_validity(environment):

    original = issue_v1(environment)

    original_time = environment["now"]

    advance(environment)

    replacement_time = environment["now"]

    replacement = replace_v1(
        environment,
        original,
    )

    assert registry.is_credential_valid_at(
        original["credentialId"],
        original_time,
    )

    assert not registry.is_credential_valid_at(
        original["credentialId"],
        replacement_time,
    )

    assert registry.is_credential_valid_at(
        replacement["credentialId"],
        replacement_time,
    )

    assert not registry.is_credential_valid_at(
        replacement["credentialId"],
        original_time,
    )


def test_v1_replacement_stale_identity_refused(environment):

    original = issue_v1(environment)

    advance(environment)

    replacement = replace_v1(
        environment,
        original,
    )

    advance(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):

        replace_v1(
            environment,
            original,
        )

    assert registry.get_member_credential(
        MEMBER
    ) == replacement

    assert len(
        registry.get_member_credential_history(MEMBER)
    ) == 2


def test_v1_replacement_same_second_refused(environment):

    original = issue_v1(environment)

    with pytest.raises(
        registry.CredentialConflictError
    ):

        replace_v1(
            environment,
            original,
        )

    assert registry.get_member_credential(
        MEMBER
    ) == original


@pytest.mark.parametrize(
    "secret",
    [
        b"",
        b"x" * 31,
        b"x" * 33,
        None,
        "invalid",
    ],
)
def test_v1_replacement_invalid_secret_preserves_original(
    environment,
    secret,
):

    original = issue_v1(environment)

    advance(environment)

    with pytest.raises(ValueError):

        replace_v1(
            environment,
            original,
            secret=secret,
        )

    assert registry.get_member_credential(
        MEMBER
    ) == original

    assert registry.get_member_credential_history(
        MEMBER
    ) == [original]


def test_v1_replacement_expired_input_refused(environment):

    original = issue_v1(environment)

    advance(environment)

    with pytest.raises(ValueError):

        replace_v1(
            environment,
            original,
            expires_at=environment["now"],
        )

    assert registry.get_member_credential(
        MEMBER
    ) == original


def test_v1_replacement_from_legacy_credential(environment):

    original = issue(environment)

    advance(environment)

    replacement = replace_v1(
        environment,
        original,
    )

    assert replacement["credentialVersion"] == 2

    assert replacement["commitmentVersion"] == 1

    assert replacement["credentialCommitment"] == (
        calculate_credential_commitment(
            member_id=MEMBER,
            credential_id=replacement["credentialId"],
            secret=V1_REPLACEMENT_SECRET,
        )
    )


def test_legacy_replacement_from_v1_credential(environment):

    original = issue_v1(environment)

    advance(environment)

    replacement = replace(
        environment,
        original,
    )

    assert replacement["credentialVersion"] == 2

    assert replacement["credentialCommitment"] == (
        "TEST_COMMITMENT_2"
    )


def test_v1_replacement_caller_transaction_rollback(
    environment,
):

    original = issue_v1(environment)

    advance(environment)

    with pytest.raises(
        RuntimeError,
        match="replacement rollback test",
    ):

        with database.transaction() as conn:

            replacement = replace_v1(
                environment,
                original,
                connection=conn,
            )

            assert conn.in_transaction

            assert registry.get_member_credential(
                MEMBER,
                connection=conn,
            ) == replacement

            raise RuntimeError(
                "replacement rollback test"
            )

    assert registry.get_member_credential(
        MEMBER
    ) == original

    assert registry.get_member_credential_history(
        MEMBER
    ) == [original]


def test_v1_replacement_caller_transaction_commit(
    environment,
):

    original = issue_v1(environment)

    advance(environment)

    with database.transaction() as conn:

        replacement = replace_v1(
            environment,
            original,
            connection=conn,
        )

        assert conn.in_transaction

    assert registry.get_member_credential(
        MEMBER
    ) == replacement


def test_v1_replacement_insert_failure_is_atomic(
    environment,
    monkeypatch,
):

    original = issue_v1(environment)

    advance(environment)

    def fail_insert(**kwargs):

        raise RuntimeError(
            "Simulated insertion failure"
        )

    monkeypatch.setattr(
        registry,
        "_insert_credential",
        fail_insert,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated insertion failure",
    ):

        replace_v1(
            environment,
            original,
        )

    assert registry.get_member_credential(
        MEMBER
    ) == original

    assert registry.get_member_credential_history(
        MEMBER
    ) == [original]


def test_v1_replacement_suspended_member_refused(
    environment,
):

    original = issue_v1(environment)

    advance(environment)

    member = membership_service.get_member_by_id(
        MEMBER
    )

    membership_service.update_demo_membership(
        MEMBER,
        status="SUSPENDED",
        roles=member["roles"],
        permissions=member["permissions"],
        reason="V1 replacement eligibility test",
    )

    with pytest.raises(
        registry.CredentialConflictError
    ):

        replace_v1(
            environment,
            original,
        )

    assert registry.get_member_credential_history(
        MEMBER
    ) == [original]


# --------------------------------------------------
# Precise credential lifecycle compatibility
# --------------------------------------------------


def test_precise_lifecycle_same_second_replacement(
    environment,
):
    environment["now"] = environment["now"].replace(
        microsecond=100000
    )

    first = issue_v1(environment)

    assert first["createdAt"].endswith(".100000Z")

    before_replacement = environment["now"]

    environment["now"] += timedelta(
        microseconds=400000
    )

    replaced_at = environment["now"]

    second = replace_v1(
        environment,
        first,
    )

    assert second["credentialVersion"] == 2

    assert second["createdAt"].endswith(".500000Z")

    original = registry.get_credential_by_id(
        first["credentialId"]
    )

    assert original["revokedAt"] == second["createdAt"]

    assert registry.is_credential_valid_at(
        first["credentialId"],
        before_replacement,
    )

    assert registry.is_credential_valid_at(
        first["credentialId"],
        replaced_at - timedelta(microseconds=1),
    )

    assert not registry.is_credential_valid_at(
        first["credentialId"],
        replaced_at,
    )

    assert registry.is_credential_valid_at(
        second["credentialId"],
        replaced_at,
    )


def test_precise_lifecycle_same_second_revocation(
    environment,
):
    environment["now"] = environment["now"].replace(
        microsecond=100000
    )

    record = issue_v1(environment)

    environment["now"] += timedelta(
        microseconds=400000
    )

    revoked_at = environment["now"]

    revoked = registry.revoke_credential(
        credential_id=record["credentialId"],
    )

    assert revoked["status"] == "REVOKED"

    assert revoked["revokedAt"].endswith(".500000Z")

    assert registry.is_credential_valid_at(
        record["credentialId"],
        revoked_at - timedelta(microseconds=1),
    )

    assert not registry.is_credential_valid_at(
        record["credentialId"],
        revoked_at,
    )


def test_precise_lifecycle_subsecond_expiry(
    environment,
):
    environment["now"] = environment["now"].replace(
        microsecond=100000
    )

    expiry = environment["now"] + timedelta(
        microseconds=400000
    )

    record = registry.issue_credential_v1(
        member_id=MEMBER,
        secret=b"\x01" * 32,
        expires_at=expiry,
    )

    assert record["expiresAt"].endswith(".500000Z")

    assert registry.is_credential_valid_at(
        record["credentialId"],
        expiry - timedelta(microseconds=1),
    )

    assert not registry.is_credential_valid_at(
        record["credentialId"],
        expiry,
    )


@pytest.mark.parametrize(
    "operation",
    ["replace", "revoke"],
)
def test_precise_lifecycle_clock_rewind_refused(
    environment,
    operation,
):
    environment["now"] = environment["now"].replace(
        microsecond=500000
    )

    first = issue_v1(environment)

    environment["now"] -= timedelta(
        microseconds=1
    )

    with pytest.raises(
        registry.CredentialConflictError
    ):
        if operation == "replace":
            replace_v1(environment, first)

        else:
            registry.revoke_credential(
                credential_id=first["credentialId"],
            )

    assert registry.get_credential_by_id(
        first["credentialId"]
    ) == first


def _issue_legacy_precision_record(
    environment,
    monkeypatch,
):
    environment["now"] = environment["now"].replace(
        microsecond=0
    )

    with monkeypatch.context() as patch:
        patch.setattr(
            registry,
            "_timestamp",
            clock.format_timestamp,
        )

        return issue_v1(environment)


def test_precise_lifecycle_preserves_legacy_record(
    environment,
    monkeypatch,
):
    original = _issue_legacy_precision_record(
        environment,
        monkeypatch,
    )

    assert len(original["createdAt"]) == 20

    environment["now"] += timedelta(
        seconds=1,
        microseconds=500000,
    )

    replacement = replace_v1(
        environment,
        original,
    )

    history = registry.get_member_credential_history(
        MEMBER
    )

    assert len(history) == 2

    assert history[0]["createdAt"] == original["createdAt"]

    assert history[0]["expiresAt"] == original["expiresAt"]

    assert history[0]["credentialCommitment"] == (
        original["credentialCommitment"]
    )

    assert history[0]["revokedAt"] == (
        replacement["createdAt"]
    )

    assert history[1] == replacement


@pytest.mark.parametrize(
    "operation",
    ["replace", "revoke"],
)
def test_precise_lifecycle_legacy_same_second_refused(
    environment,
    monkeypatch,
    operation,
):
    original = _issue_legacy_precision_record(
        environment,
        monkeypatch,
    )

    environment["now"] += timedelta(
        microseconds=500000
    )

    with pytest.raises(
        registry.CredentialConflictError,
        match="Legacy credential timestamp boundary",
    ):
        if operation == "replace":
            replace_v1(
                environment,
                original,
            )

        else:
            registry.revoke_credential(
                credential_id=original["credentialId"],
            )

    assert registry.get_credential_by_id(
        original["credentialId"]
    ) == original


def test_precise_lifecycle_legacy_revocation(
    environment,
    monkeypatch,
):
    original = _issue_legacy_precision_record(
        environment,
        monkeypatch,
    )

    environment["now"] += timedelta(
        seconds=1,
        microseconds=500000,
    )

    revoked = registry.revoke_credential(
        credential_id=original["credentialId"],
    )

    assert revoked["createdAt"] == original["createdAt"]

    assert revoked["expiresAt"] == original["expiresAt"]

    assert revoked["revokedAt"].endswith(".500000Z")

    assert revoked["status"] == "REVOKED"


# --------------------------------------------------
# Historical credential reference contracts
# --------------------------------------------------

from app import historical_credential_service as credential_refs


def _capture_credential_reference(
    record,
    connection,
):
    return (
        credential_refs.capture_historical_credential_reference(
            member_id=record["memberId"],
            credential_id=record["credentialId"],
            connection=connection,
        )
    )


def _validate_credential_reference(
    reference,
    record,
    connection,
):
    return (
        credential_refs.validate_historical_credential_reference(
            reference=reference,
            member_id=record["memberId"],
            credential_id=record["credentialId"],
            connection=connection,
        )
    )


def test_credential_reference_capture_success(
    environment,
):
    record = issue_v1(environment)

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            record,
            conn,
        )

        assert reference == {
            "schemaVersion": 1,
            "memberId": record["memberId"],
            "credentialId": record["credentialId"],
            "credentialCommitment": (
                record["credentialCommitment"]
            ),
            "commitmentVersion": 1,
            "credentialVersion": (
                record["credentialVersion"]
            ),
            "observedAt": (
                clock.format_internal_timestamp(
                    environment["now"]
                )
            ),
        }

        assert _validate_credential_reference(
            reference,
            record,
            conn,
        )


@pytest.mark.parametrize(
    "field, replacement",
    [
        ("schemaVersion", True),
        ("schemaVersion", 2),
        ("memberId", "member_wrong"),
        ("credentialId", "cred_wrong"),
        ("credentialCommitment", "f" * 64),
        ("commitmentVersion", 2),
        ("commitmentVersion", True),
        ("credentialVersion", 99),
        ("credentialVersion", True),
        ("observedAt", "invalid"),
    ],
)
def test_credential_reference_modified_fields_refused(
    environment,
    field,
    replacement,
):
    record = issue_v1(environment)

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            record,
            conn,
        )

        modified = dict(reference)

        modified[field] = replacement

        assert not _validate_credential_reference(
            modified,
            record,
            conn,
        )


def test_credential_reference_extra_field_refused(
    environment,
):
    record = issue_v1(environment)

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            record,
            conn,
        )

        reference["extra"] = "synthetic"

        assert not _validate_credential_reference(
            reference,
            record,
            conn,
        )


def test_credential_reference_future_observation_refused(
    environment,
):
    record = issue_v1(environment)

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            record,
            conn,
        )

        reference["observedAt"] = (
            clock.format_internal_timestamp(
                environment["now"]
                + timedelta(seconds=1)
            )
        )

        assert not _validate_credential_reference(
            reference,
            record,
            conn,
        )


def test_credential_reference_survives_later_revocation(
    environment,
):
    record = issue_v1(environment)

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            record,
            conn,
        )

    environment["now"] += timedelta(
        microseconds=500000
    )

    registry.revoke_credential(
        credential_id=record["credentialId"],
    )

    with database.transaction() as conn:
        assert _validate_credential_reference(
            reference,
            record,
            conn,
        )

        with pytest.raises(
            credential_refs.HistoricalCredentialNotEligible
        ):
            _capture_credential_reference(
                record,
                conn,
            )


def test_credential_reference_survives_later_replacement(
    environment,
):
    original = issue_v1(environment)

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            original,
            conn,
        )

    environment["now"] += timedelta(
        microseconds=500000
    )

    replacement = replace_v1(
        environment,
        original,
    )

    with database.transaction() as conn:
        assert _validate_credential_reference(
            reference,
            original,
            conn,
        )

        assert not _validate_credential_reference(
            reference,
            replacement,
            conn,
        )

        new_reference = (
            _capture_credential_reference(
                replacement,
                conn,
            )
        )

        assert new_reference["credentialVersion"] == 2


def test_credential_reference_survives_later_suspension(
    environment,
):
    record = issue_v1(environment)

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            record,
            conn,
        )

    environment["now"] += timedelta(seconds=1)

    member = membership_service.get_member_by_id(
        record["memberId"]
    )

    membership_service.update_demo_membership(
        record["memberId"],
        status="SUSPENDED",
        roles=member["roles"],
        permissions=member["permissions"],
        reason="Synthetic suspension test",
    )

    with database.transaction() as conn:
        assert _validate_credential_reference(
            reference,
            record,
            conn,
        )

        with pytest.raises(
            credential_refs.HistoricalCredentialNotEligible
        ):
            _capture_credential_reference(
                record,
                conn,
            )


def test_credential_reference_survives_later_permission_removal(
    environment,
):
    record = issue_v1(environment)

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            record,
            conn,
        )

    environment["now"] += timedelta(seconds=1)

    member = membership_service.get_member_by_id(
        record["memberId"]
    )

    membership_service.update_demo_membership(
        record["memberId"],
        status="ACTIVE",
        roles=member["roles"],
        permissions=[],
        reason="Synthetic permission removal",
    )

    with database.transaction() as conn:
        assert _validate_credential_reference(
            reference,
            record,
            conn,
        )

        with pytest.raises(
            credential_refs.HistoricalCredentialNotEligible
        ):
            _capture_credential_reference(
                record,
                conn,
            )


def test_credential_reference_expired_capture_refused(
    environment,
):
    record = issue_v1(environment)

    environment["now"] = (
        clock.parse_internal_timestamp(
            record["expiresAt"]
        )
    )

    with database.transaction() as conn:
        with pytest.raises(
            credential_refs.HistoricalCredentialNotEligible
        ):
            _capture_credential_reference(
                record,
                conn,
            )


def test_credential_reference_missing_record_refused(
    environment,
):
    with database.transaction() as conn:
        with pytest.raises(
            credential_refs.HistoricalCredentialUnavailable
        ):
            credential_refs.capture_historical_credential_reference(
                member_id=MEMBER,
                credential_id="cred_missing_synthetic",
                connection=conn,
            )


def test_credential_reference_requires_transaction(
    environment,
):
    record = issue_v1(environment)

    from contextlib import closing

    with closing(database.get_connection()) as conn:
        assert not conn.in_transaction

        with pytest.raises(ValueError):
            _capture_credential_reference(
                record,
                conn,
            )


# --------------------------------------------------
# Membership and credential lifecycle integration
# --------------------------------------------------


def _change_credential_member_status(
    member_id,
    status,
    connection=None,
):
    member = membership_service.get_member_by_id(
        member_id,
        connection=connection,
    )

    return membership_service.update_demo_membership(
        member_id,
        status=status,
        roles=member["roles"],
        permissions=member["permissions"],
        reason="Synthetic credential lifecycle test",
        connection=connection,
    )


def test_member_removal_revokes_credential(
    environment,
):
    original = issue_v1(environment)

    environment["now"] += timedelta(seconds=1)

    result = _change_credential_member_status(
        original["memberId"],
        "REMOVED",
    )

    assert result["status"] == "REMOVED"

    revoked = registry.get_credential_by_id(
        original["credentialId"]
    )

    assert revoked["status"] == "REVOKED"

    assert revoked["credentialId"] == (
        original["credentialId"]
    )

    assert revoked["credentialCommitment"] == (
        original["credentialCommitment"]
    )

    assert revoked["createdAt"] == original["createdAt"]

    assert not registry.is_credential_valid_at(
        original["credentialId"],
        environment["now"],
    )


def test_member_removal_preserves_accepted_history(
    environment,
):
    original = issue_v1(environment)

    observed = environment["now"]

    with database.transaction() as conn:
        reference = _capture_credential_reference(
            original,
            conn,
        )

    environment["now"] += timedelta(seconds=1)

    _change_credential_member_status(
        original["memberId"],
        "REMOVED",
    )

    assert registry.is_credential_valid_at(
        original["credentialId"],
        observed,
    )

    with database.transaction() as conn:
        assert _validate_credential_reference(
            reference,
            original,
            conn,
        )


def test_member_removal_without_credential(
    environment,
):
    environment["now"] += timedelta(seconds=1)

    result = _change_credential_member_status(
        MEMBER,
        "REMOVED",
    )

    assert result["status"] == "REMOVED"

    assert registry.get_member_credential(
        MEMBER
    ) is None


def test_member_removal_already_revoked_credential(
    environment,
):
    original = issue_v1(environment)

    environment["now"] += timedelta(seconds=1)

    revoked = registry.revoke_credential(
        credential_id=original["credentialId"],
    )

    environment["now"] += timedelta(seconds=1)

    result = _change_credential_member_status(
        original["memberId"],
        "REMOVED",
    )

    assert result["status"] == "REMOVED"

    assert registry.get_credential_by_id(
        original["credentialId"]
    ) == revoked


def test_member_suspension_preserves_credential(
    environment,
):
    original = issue_v1(environment)

    environment["now"] += timedelta(seconds=1)

    result = _change_credential_member_status(
        original["memberId"],
        "SUSPENDED",
    )

    assert result["status"] == "SUSPENDED"

    assert registry.get_credential_by_id(
        original["credentialId"]
    ) == original

    with database.transaction() as conn:
        with pytest.raises(
            credential_refs.HistoricalCredentialNotEligible
        ):
            _capture_credential_reference(
                original,
                conn,
            )


def test_member_removal_credential_failure_rolls_back(
    environment,
    monkeypatch,
):
    original = issue_v1(environment)

    environment["now"] += timedelta(seconds=1)

    original_member = membership_service.get_member_by_id(
        original["memberId"]
    )

    def fail_revocation(**kwargs):
        raise registry.CredentialConflictError(
            "Synthetic revocation failure"
        )

    monkeypatch.setattr(
        registry,
        "revoke_credential",
        fail_revocation,
    )

    with pytest.raises(
        registry.CredentialConflictError,
        match="Synthetic revocation failure",
    ):
        _change_credential_member_status(
            original["memberId"],
            "REMOVED",
        )

    assert membership_service.get_member_by_id(
        original["memberId"]
    ) == original_member

    assert registry.get_credential_by_id(
        original["credentialId"]
    ) == original


def test_member_removal_outer_transaction_rollback(
    environment,
):
    original = issue_v1(environment)

    environment["now"] += timedelta(seconds=1)

    original_member = membership_service.get_member_by_id(
        original["memberId"]
    )

    with pytest.raises(
        RuntimeError,
        match="Synthetic outer rollback",
    ):
        with database.transaction() as conn:
            _change_credential_member_status(
                original["memberId"],
                "REMOVED",
                connection=conn,
            )

            revoked = registry.get_credential_by_id(
                original["credentialId"],
                connection=conn,
            )

            assert revoked["status"] == "REVOKED"

            raise RuntimeError(
                "Synthetic outer rollback"
            )

    assert membership_service.get_member_by_id(
        original["memberId"]
    ) == original_member

    assert registry.get_credential_by_id(
        original["credentialId"]
    ) == original


def test_member_removal_revocation_requires_removed_member(
    environment,
):
    original = issue_v1(environment)

    with database.transaction() as conn:
        with pytest.raises(
            registry.CredentialConflictError
        ):
            registry.revoke_member_credential(
                member_id=original["memberId"],
                connection=conn,
            )

    assert registry.get_credential_by_id(
        original["credentialId"]
    ) == original


def test_member_removal_revocation_requires_transaction(
    environment,
):
    from contextlib import closing

    with closing(database.get_connection()) as conn:
        with pytest.raises(
            registry.CredentialRegistryError
        ):
            registry.revoke_member_credential(
                member_id=MEMBER,
                connection=conn,
            )


# --------------------------------------------------
# Caller-owned membership transaction protection
# --------------------------------------------------


def test_member_removal_caught_failure_is_atomic(
    environment,
    monkeypatch,
):
    original = issue_v1(environment)

    environment["now"] += timedelta(seconds=1)

    member_id = original["memberId"]

    before_member = membership_service.get_member_by_id(
        member_id
    )

    before_history = membership_service.get_membership_history(
        member_id
    )

    def failed_revocation(**kwargs):
        raise registry.CredentialConflictError(
            "Synthetic caught revocation failure"
        )

    monkeypatch.setattr(
        registry,
        "revoke_credential",
        failed_revocation,
    )

    with database.transaction() as conn:
        conn.execute(
            """
            CREATE TABLE synthetic_outer_work (
                id TEXT PRIMARY KEY
            )
            """
        )

        conn.execute(
            """
            INSERT INTO synthetic_outer_work
            VALUES ('before')
            """
        )

        with pytest.raises(
            registry.CredentialConflictError,
            match="Synthetic caught revocation failure",
        ):
            _change_credential_member_status(
                member_id,
                "REMOVED",
                connection=conn,
            )

        assert conn.in_transaction

        assert membership_service.get_member_by_id(
            member_id,
            connection=conn,
        ) == before_member

        assert membership_service.get_membership_history(
            member_id,
            connection=conn,
        ) == before_history

        assert registry.get_credential_by_id(
            original["credentialId"],
            connection=conn,
        ) == original

        conn.execute(
            """
            INSERT INTO synthetic_outer_work
            VALUES ('after')
            """
        )

    assert membership_service.get_member_by_id(
        member_id
    ) == before_member

    assert membership_service.get_membership_history(
        member_id
    ) == before_history

    assert registry.get_credential_by_id(
        original["credentialId"]
    ) == original

    with database.transaction() as conn:
        rows = conn.execute(
            """
            SELECT id
            FROM synthetic_outer_work
            ORDER BY id
            """
        ).fetchall()

        assert {row[0] for row in rows} == {
            "before",
            "after",
        }


def test_member_removal_success_leaves_commit_to_caller(
    environment,
):
    original = issue_v1(environment)

    environment["now"] += timedelta(seconds=1)

    with database.transaction() as conn:
        result = _change_credential_member_status(
            original["memberId"],
            "REMOVED",
            connection=conn,
        )

        assert result["status"] == "REMOVED"

        assert conn.in_transaction

        revoked = registry.get_credential_by_id(
            original["credentialId"],
            connection=conn,
        )

        assert revoked["status"] == "REVOKED"

    assert membership_service.get_member_by_id(
        original["memberId"]
    )["status"] == "REMOVED"

    assert registry.get_credential_by_id(
        original["credentialId"]
    )["status"] == "REVOKED"
