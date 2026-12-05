import os
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
LEGACY_DIR = ROOT / "tests" / "legacy"

TEST_SCRIPTS = [
    "test_canonical.py",
    "test_signatures.py",
    "test_shared_hash.py",
    "test_request_hash_vector.py",
    "test_validation.py",
    "test_integrity_v2.py",
    "test_challenge_commitment.py",
    "test_challenge_v2.py",
    "test_device_trust.py",
    "test_identity_verification.py",
    "test_decision_signing.py",
    "test_policy_validation.py",
    "test_policy_record_verification.py",
    "test_corroboration_schemas.py",
    "test_corroboration_validation.py",
    "test_corroboration_collection.py",
    "test_receipt_trigger.py",
    "test_receipt_recovery.py",
    "test_decision_payload.py",
    "test_acceptance_workflow.py",
    "test_finalisation_workflow.py",
    "test_review_service.py",
    "test_result_service.py",
    "test_integration.py",
    "test_security.py",
    "test_concurrency.py",
    "test_receipt_integration.py",
    "test_schemas_v2.py",
    "test_decision_pipeline_v2.py",
    "test_atomic_decisions.py",
    "test_finalisation_store.py",
    "test_atomic_finalisation.py",
    "test_status_v2.py",
    "test_outcome_engine_v2.py",
    "test_decision_api_v2.py",
    "test_outcome_api_v2.py",
    "test_review_api_v2.py",
    "test_v54_alignment.py",
    "test_direct_acceptance_v54.py",
    "test_expiration_v54.py",
]


@pytest.mark.parametrize("script", TEST_SCRIPTS)
def test_script(script):
    env = os.environ.copy()

    python_paths = [str(ROOT)]

    if env.get("PYTHONPATH"):
        python_paths.append(env["PYTHONPATH"])

    env["PYTHONPATH"] = os.pathsep.join(python_paths)

    result = subprocess.run(
        [sys.executable, str(LEGACY_DIR / script)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, (
        f"{script} failed:\n"
        f"{result.stdout}\n{result.stderr}"
    )