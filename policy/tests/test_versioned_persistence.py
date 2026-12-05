import base64
import sqlite3
from dataclasses import replace
from datetime import timedelta

import pytest

from policy.models.proof import bound_proof_digest
from policy.midnight.context import context_digest
from policy.midnight.proof_engine import VERIFIER_KEY_SHA256
from policy.models.policy_models import StoredProofRecord
from policy.repositories import policy_repository as repo

from .fakes import T0
from .test_versioned_proof_binding import binding
from .test_proof_persistance import SUB, SUB2


@pytest.fixture
def native_record(binding):
    proof = base64.b64encode(
        b"synthetic-persistence-test"
    ).decode("ascii")

    return StoredProofRecord(
        submission_id=SUB,
        proof_ref="ab" * 32,
        received_at=T0,
        proof=proof,
        proof_digest=bound_proof_digest(proof, binding),
        verification_status="VERIFIED",
        verification_mode="REAL_MIDNIGHT",
        verified_at=T0 + timedelta(seconds=1),
        context_binding=binding,
        context_digest=context_digest(binding.as_context()),
        verifier_key_sha256=VERIFIER_KEY_SHA256,
    )


def test_versioned_roundtrip(env, native_record):
    conn = env.get_connection()

    try:
        conn.execute("BEGIN")
        saved = repo.save_stored_proof(conn, native_record)

        assert saved == native_record
        assert conn.in_transaction

        conn.commit()
    finally:
        conn.close()

    assert repo.get_proof_by_submission_id(SUB) == native_record
    assert repo.get_proof_by_ref(
        native_record.proof_ref
    ) == native_record


def test_versioned_idempotency(env, native_record):
    conn = env.get_connection()

    try:
        conn.execute("BEGIN")

        first = repo.save_stored_proof(conn, native_record)
        second = repo.save_stored_proof(conn, native_record)

        assert first == second

        assert conn.execute(
            "SELECT COUNT(*) FROM stored_proofs"
        ).fetchone()[0] == 1

        conn.commit()
    finally:
        conn.close()


def test_versioned_rollback(env, native_record):
    conn = env.get_connection()

    try:
        conn.execute("BEGIN")

        repo.save_stored_proof(conn, native_record)

        assert conn.in_transaction

        conn.rollback()
    finally:
        conn.close()

    assert repo.get_proof_by_submission_id(SUB) is None


def test_wrong_digest_rejected(native_record):
    with pytest.raises(ValueError):
        replace(native_record, proof_digest="ff" * 32)


@pytest.mark.parametrize(
    "field,value",
    [
        ("credential_id", "different_credential"),
        ("credential_commitment", "ff" * 32),
        ("credential_version", 2),
        ("requester_id", "different_requester"),
        ("expected_sender_id", "different_sender"),
        ("expires_at", "2026-12-03T13:00:00Z"),
        ("device_id", "different_device"),
        ("response", "RAISES_CONCERN"),
    ],
)
def test_changed_binding_conflict(
    env, native_record, field, value
):
    conn = env.get_connection()

    try:
        conn.execute("BEGIN")

        repo.save_stored_proof(conn, native_record)

        changed_binding = replace(
            native_record.context_binding,
            **{field: value},
        )

        changed = replace(
            native_record,
            context_binding=changed_binding,
            context_digest=context_digest(
                changed_binding.as_context()
            ),
        )

        with pytest.raises(sqlite3.IntegrityError):
            repo.save_stored_proof(conn, changed)

        assert repo.get_proof_by_submission_id(
            SUB, connection=conn
        ) == native_record

        conn.commit()
    finally:
        conn.close()


def test_duplicate_proof_reference(env, native_record):
    conn = env.get_connection()

    try:
        conn.execute("BEGIN")

        repo.save_stored_proof(conn, native_record)

        with pytest.raises(sqlite3.IntegrityError):
            repo.save_stored_proof(
                conn,
                replace(native_record, submission_id=SUB2),
            )

        conn.rollback()
    finally:
        conn.close()


def test_versioned_schema_columns(env):
    conn = env.get_connection()

    try:
        columns = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(stored_proofs)"
            )
        }

        assert {
            "context_version",
            "requester_id",
            "expected_sender_id",
            "expires_at",
            "credential_id",
            "credential_commitment",
            "commitment_version",
            "credential_version",
        } <= columns
    finally:
        conn.close()


@pytest.mark.parametrize(
    "field,value",
    [
        ("context_digest", None),
        ("context_digest", "ff" * 32),
        ("verifier_key_sha256", None),
        ("verifier_key_sha256", "ff" * 32),
        ("verification_mode", "SIMULATED"),
    ],
)
def test_invalid_native_metadata(native_record, field, value):
    with pytest.raises(ValueError):
        replace(native_record, **{field: value})


def test_verifier_metadata_columns(env):
    conn = env.get_connection()

    try:
        columns = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(stored_proofs)"
            )
        }

        assert {
            "context_digest",
            "verifier_key_sha256",
        } <= columns
    finally:
        conn.close()
