import sqlite3

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from threading import Barrier
from uuid import uuid4

import pytest

from app.corroboration_idempotency import (
    SubmissionIdentity,
    IdempotencyConflict,
    resolve_submission_identity,
)

from app.corroboration_idempotency_migrations import (
    install_idempotency_storage,
)


REQUEST_ID = "req_550e8400-e29b-41d4-a716-446655440000"
KEY = "concurrent-controlled-key-0001"


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "durable-concurrency.sqlite3"

    conn = sqlite3.connect(path)

    try:
        conn.execute("BEGIN IMMEDIATE")
        install_idempotency_storage(conn)
        conn.commit()
    finally:
        conn.close()

    return path


def candidate(offset=0):
    return SubmissionIdentity(
        submission_id="sub_" + str(uuid4()),
        received_at=datetime(
            2026, 11, 26, 10, 6, tzinfo=timezone.utc
        ) + timedelta(seconds=offset),
    )


def reserve(
    path,
    identity,
    key=KEY,
    response="SUPPORTS_REQUEST",
    user="dilini",
    device="device_dilini_01",
    request_id=REQUEST_ID,
):
    conn = sqlite3.connect(path, timeout=30)

    proof = {
        "proof": "controlled-proof",
        "circle_id": "circle_test",
        "action": "CORROBORATE",
        "request_id": request_id,
        "request_hash": "a" * 64,
        "challenge_id": "ch_controlled",
        "challenge_commitment": "b" * 64,
        "policy_version": 1,
        "response": response,
    }

    try:
        conn.execute("BEGIN IMMEDIATE")

        result = resolve_submission_identity(
            connection=conn,
            authenticated_user_id=user,
            authenticated_device_id=device,
            request_id=request_id,
            idempotency_key=key,
            response=response,
            proof=proof,
            candidate_identity=identity,
        )

        conn.commit()
        return result

    except BaseException:
        conn.rollback()
        raise

    finally:
        conn.close()


def row_count(path):
    conn = sqlite3.connect(path)

    try:
        return conn.execute(
            "SELECT COUNT(*) FROM corroboration_submission_identities"
        ).fetchone()[0]
    finally:
        conn.close()


def test_concurrent_identical_keys_reserve_one_identity(db_path):
    workers = 8
    barrier = Barrier(workers)

    candidates = [
        candidate(index) for index in range(workers)
    ]

    def worker(identity):
        barrier.wait(timeout=30)
        return reserve(db_path, identity)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(worker, candidates))

    assert all(result == results[0] for result in results)
    assert results[0] in candidates
    assert row_count(db_path) == 1


def test_durable_identity_survives_connection_reopening(db_path):
    original = reserve(db_path, candidate())

    recovered = reserve(db_path, candidate(5))

    assert recovered == original
    assert row_count(db_path) == 1


def test_conflicting_content_preserves_original_identity(db_path):
    original = reserve(db_path, candidate())

    with pytest.raises(IdempotencyConflict):
        reserve(
            db_path,
            candidate(1),
            response="RAISES_CONCERN",
        )

    assert reserve(db_path, candidate(2)) == original
    assert row_count(db_path) == 1


@pytest.mark.parametrize(
    "scope",
    [
        {"user": "other-user"},
        {"device": "other-device"},
        {"request_id": "req_other"},
        {"key": "different-controlled-key-0002"},
    ],
)
def test_independent_identity_scopes(db_path, scope):
    original = reserve(db_path, candidate())

    second = reserve(db_path, candidate(1), **scope)

    assert second != original
    assert row_count(db_path) == 2


def test_concurrent_conflicting_content(db_path):
    barrier = Barrier(2)

    def worker(response):
        barrier.wait(timeout=30)

        try:
            return reserve(
                db_path,
                candidate(),
                response=response,
            )
        except IdempotencyConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            worker,
            ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
        ))

    assert results.count("conflict") == 1
    assert sum(
        isinstance(result, SubmissionIdentity)
        for result in results
    ) == 1

    assert row_count(db_path) == 1
