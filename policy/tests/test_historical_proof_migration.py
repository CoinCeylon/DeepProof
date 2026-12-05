import sqlite3

import pytest

from policy.repositories import policy_repository as repo

from .test_proof_persistance import (
    SUB,
    _stage1,
    _save,
)


def test_legacy_proof_migration(env):
    original = _save(env, _stage1(env))

    source = env.get_connection()
    legacy = sqlite3.connect(":memory:")
    legacy.row_factory = sqlite3.Row

    columns = (
        "submission_id, proof_ref, received_at, proof, "
        "proof_digest, verification_status, "
        "verification_mode, verified_at, circle_id, "
        "action, request_id, request_hash, member_id, "
        "device_id, challenge_id, challenge_commitment, "
        "policy_version, response"
    )

    try:
        row = source.execute(
            f"SELECT {columns} FROM stored_proofs "
            "WHERE submission_id = ?",
            (SUB,),
        ).fetchone()

        assert row is not None

        legacy.execute("""
            CREATE TABLE stored_proofs (
                submission_id TEXT PRIMARY KEY,
                proof_ref TEXT NOT NULL UNIQUE,
                received_at TEXT NOT NULL,
                proof TEXT NOT NULL,
                proof_digest TEXT NOT NULL,
                verification_status TEXT NOT NULL,
                verification_mode TEXT NOT NULL,
                verified_at TEXT NOT NULL,
                circle_id TEXT NOT NULL,
                action TEXT NOT NULL,
                request_id TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                member_id TEXT NOT NULL,
                device_id TEXT NOT NULL,
                challenge_id TEXT NOT NULL,
                challenge_commitment TEXT NOT NULL,
                policy_version INTEGER NOT NULL,
                response TEXT
            )
        """)

        placeholders = ", ".join(["?"] * 18)

        legacy.execute(
            f"INSERT INTO stored_proofs ({columns}) "
            f"VALUES ({placeholders})",
            tuple(row),
        )

        legacy.commit()
        legacy.execute("BEGIN IMMEDIATE")

        repo.init_policy_tables(legacy)

        assert legacy.in_transaction

        recovered = repo.get_proof_by_submission_id(
            SUB, connection=legacy
        )

        assert recovered == original
        assert recovered.context_binding.context_version == 0
        assert recovered.context_digest is None
        assert recovered.verifier_key_sha256 is None

        repo.init_policy_tables(legacy)

        assert repo.get_proof_by_submission_id(
            SUB, connection=legacy
        ) == original

        with pytest.raises(sqlite3.IntegrityError):
            legacy.execute(
                "UPDATE stored_proofs SET proof = ? "
                "WHERE submission_id = ?",
                ("modified", SUB),
            )

        with pytest.raises(sqlite3.IntegrityError):
            legacy.execute(
                "DELETE FROM stored_proofs "
                "WHERE submission_id = ?",
                (SUB,),
            )

        legacy.commit()

        assert legacy.execute(
            "SELECT COUNT(*) FROM stored_proofs"
        ).fetchone()[0] == 1

    finally:
        source.close()
        legacy.close()
