import hashlib
import os
from pathlib import Path

import pytest

from policy.midnight.proof_engine import (
    ProofEngine,
    ProofEngineError,
    verify_artifact_integrity,
    NATIVE_EXECUTABLE_SHA256,
    GENERATION_WORKER_SHA256,
)


def test_matching_artifact(tmp_path):
    path = tmp_path / "artifact"
    path.write_bytes(b"trusted artifact")

    verify_artifact_integrity(
        path,
        hashlib.sha256(b"trusted artifact").hexdigest(),
    )


def test_modified_artifact(tmp_path):
    path = tmp_path / "artifact"
    path.write_bytes(b"modified artifact")

    with pytest.raises(
        ProofEngineError,
        match="integrity mismatch",
    ):
        verify_artifact_integrity(
            path,
            hashlib.sha256(b"trusted artifact").hexdigest(),
        )


def test_missing_artifact(tmp_path):
    with pytest.raises(
        ProofEngineError,
        match="unavailable",
    ):
        verify_artifact_integrity(
            tmp_path / "missing",
            "00" * 32,
        )


def test_actual_runtime_artifacts():
    root = Path(os.environ["DEEPPROOF_MIDNIGHT_ROOT"])

    worker = (
        root / "experiments/generate-corroboration-proof.mjs"
    )

    verifier = (
        root / "native-verifier/target/release/deepproof_verify"
    )

    engine = ProofEngine(
        worker=worker,
        verifier=verifier,
    )

    engine.validate_integrity()


def test_modified_worker_rejected(tmp_path):
    root = Path(os.environ["DEEPPROOF_MIDNIGHT_ROOT"])

    worker = tmp_path / "worker.mjs"
    worker.write_text("console.log('modified')")

    verifier = (
        root / "native-verifier/target/release/deepproof_verify"
    )

    with pytest.raises(
        ProofEngineError,
        match="integrity mismatch",
    ):
        ProofEngine(
            worker=worker,
            verifier=verifier,
        )


def test_modified_verifier_rejected(tmp_path):
    root = Path(os.environ["DEEPPROOF_MIDNIGHT_ROOT"])

    worker = (
        root / "experiments/generate-corroboration-proof.mjs"
    )

    verifier = tmp_path / "verifier"
    verifier.write_bytes(b"modified executable")

    with pytest.raises(
        ProofEngineError,
        match="integrity mismatch",
    ):
        ProofEngine(
            worker=worker,
            verifier=verifier,
        )
