"""Trusted application startup for genuine Midnight services."""

from dataclasses import dataclass
from pathlib import Path

from app import credential_registry

from policy.midnight.key_manager import load_key
from policy.midnight.witness_store import (
    WitnessStore,
    initialize_witness_tables,
)
from policy.midnight.proof_engine import ProofEngine
from policy.midnight.policy_verifier import NativePolicyVerifier

from .credential_provisioning import CredentialProvisioning
from .credential_status import CredentialStatusService
from .proof_generation import ProofGenerationService
from .eligibility_service import authorize_proof_generation
from .wiring import init_policy_service
from .foundation_adapters import PolicyMembershipAdapter


@dataclass(frozen=True, slots=True)
class MidnightRuntime:
    provisioning: CredentialProvisioning
    credential_status: CredentialStatusService
    proof_generation: ProofGenerationService


def initialize_midnight_runtime(
    *,
    worker_path,
    verifier_path,
    witness_key_path,
    memberships,
    devices,
    requests,
    request_contexts,
    finalisations,
    now,
    get_connection,
    transaction,
):
    """Initialize native-only runtime using the shared application database.

    Caller must supply authoritative application adapters.
    Never generate or replace an existing witness key automatically.
    """

    if not callable(
        getattr(request_contexts, "get_request_context", None)
    ):
        raise RuntimeError(
            "Authoritative request context service required"
        )

    engine = ProofEngine(
        worker=worker_path,
        verifier=verifier_path,
    )

    store = WitnessStore(
        load_key(Path(witness_key_path))
    )

    verifier = NativePolicyVerifier(
        engine=engine,
        now=now,
        credential_registry=credential_registry,
    )

    with transaction() as conn:
        initialize_witness_tables(conn)

    init_policy_service(
        memberships=PolicyMembershipAdapter(memberships),
        devices=devices,
        requests=requests,
        finalisations=finalisations,
        now=now,
        get_connection=get_connection,
        transaction=transaction,
        verifier_mode="real",
        native_verifier=verifier,
    )

    return MidnightRuntime(
        provisioning=CredentialProvisioning(store),
        credential_status=CredentialStatusService(store),
        proof_generation=ProofGenerationService(
            engine=engine,
            store=store,
            memberships=memberships,
            devices=devices,
            requests=request_contexts,
            credential_registry=credential_registry,
            get_connection=get_connection,
            now=now,
            authorize=authorize_proof_generation,
        ),
    )
