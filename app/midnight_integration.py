"""Authoritative consolidated Midnight runtime integration."""

from pathlib import Path
from policy.adapters.foundation_adapter import FoundationPolicyAdapter

from app import database, clock, membership_service
from app.account_integration import (
    require_account_mode,
    build_onboarding_hooks,
)
from app.integrated_database import initialize_integrated_database

from request_management.app.repositories.request_repository import get_request
from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)
from request_management.app.services.request_lifecycle_service import (
    get_waiting_timing_status,
)
from request_management.app.services.request_context_service import (
    AuthoritativeRequestContextService,
)

from app.corroboration_store import get_accepted_corroborator_ids

from decisions.decision_store import has_accepted_sender_decision
from decisions.finalisation_store import get_finalisation_record

from policy.services.midnight_runtime import (
    initialize_midnight_runtime,
)
from policy.services.wiring import (
    RequestSourceFacade,
    FinalisationFacade,
)


def initialize_consolidated_midnight(
    *,
    runtime_root,
    witness_key_path,
):
    """Initialize genuine Midnight using authoritative shared services."""

    require_account_mode()

    root = Path(runtime_root).resolve(strict=True)
    key = Path(witness_key_path).absolute()

    worker = root / "experiments/generate-corroboration-proof.mjs"
    verifier = root / "native-verifier/target/release/deepproof_verify"

    if not worker.is_file() or not verifier.is_file():
        raise RuntimeError("Required Midnight runtime artifacts unavailable")

    initialize_integrated_database()

    requests = RequestSourceFacade(
        get_request=get_request,
        get_challenge=get_challenge_for_request,
        get_timing=get_waiting_timing_status,
        get_accepted_ids=get_accepted_corroborator_ids,
        has_sender_decision=has_accepted_sender_decision,
    )

    request_contexts = AuthoritativeRequestContextService(
        connection_factory=database.get_connection,
    )

    finalisations = FinalisationFacade(
        get_finalisation_record,
    )

    runtime = initialize_midnight_runtime(
        worker_path=worker,
        verifier_path=verifier,
        witness_key_path=key,
        memberships=membership_service,
        devices=FoundationPolicyAdapter(),
        requests=requests,
        request_contexts=request_contexts,
        finalisations=finalisations,
        now=clock.now,
        get_connection=database.get_connection,
        transaction=database.transaction,
    )

    hooks = build_onboarding_hooks(
        provision_credential=runtime.provisioning.provision,
    )

    return runtime, hooks
