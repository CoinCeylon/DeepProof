# app/policy_service/wiring.py
import os

from . import eligibility_service as svc
from ..repositories.policy_repository import init_policy_tables
from .verifier import MidnightProofVerifier, SimulatedProofVerifier, UnconfiguredVerifier

_MODES = {
    "real": "REAL_MIDNIGHT",
    "local": "LOCAL_MIDNIGHT_PROTOTYPE",
    "simulated": "SIMULATED",
}


class RequestSourceFacade:
    # Composes the request-side lookups from their owners. Pass each owner's real function.
    #   Nethara:   get_request, get_challenge_for_request, get_waiting_timing_status
    #   Person 4:  get_accepted_corroborator_ids
    #   Chenuli:   has_accepted_sender_decision
    # Every function MUST accept the caller's connection and must not open another one.
    def __init__(self, *, get_request, get_challenge, get_timing,
                 get_accepted_ids, has_sender_decision):
        self._get_request = get_request
        self._get_challenge = get_challenge
        self._get_timing = get_timing
        self._get_accepted_ids = get_accepted_ids
        self._has_sender_decision = has_sender_decision

    def get_request(self, request_id, connection=None):
        return self._get_request(request_id, connection=connection)

    def get_challenge_for_request(self, request_id, connection=None):
        return self._get_challenge(request_id, connection=connection)

    def get_waiting_timing_status(self, *, request_id, connection):
        return self._get_timing(request_id=request_id, connection=connection)

    def get_accepted_corroborator_ids(self, request_id, connection=None):
        return self._get_accepted_ids(request_id, connection=connection)

    def has_accepted_sender_decision(self, request_id, connection=None):
        return self._has_sender_decision(request_id, connection=connection)


class FinalisationFacade:
    def __init__(self, get_finalisation_record):
        self._get = get_finalisation_record

    def get_finalisation_record(self, request_id, connection=None):
        return self._get(request_id, connection=connection)


def _with_read_transaction(get_connection):
    # Deferred BEGIN: satisfies require_transaction() but takes no write lock.
    def factory():
        conn = get_connection()
        if not conn.in_transaction:
            conn.execute("BEGIN")
        return conn
    return factory


def init_policy_service(*, memberships, devices, requests, finalisations, now,
                        get_connection, transaction, verifier_mode=None,
                        midnight_client=None, credential_lookup=None,
                        native_verifier=None):
    key = (verifier_mode or os.environ.get("POLICY_VERIFIER_MODE", "real")).lower()
    if key not in _MODES:
        raise RuntimeError(f"POLICY_VERIFIER_MODE must be one of {sorted(_MODES)}")
    mode = _MODES[key]

    if native_verifier is not None:
        from ..midnight.policy_verifier import NativePolicyVerifier

        if key != "real":
            raise RuntimeError(
                "Native verifier requires real mode"
            )

        if not isinstance(
            native_verifier, NativePolicyVerifier
        ):
            raise RuntimeError("Invalid native verifier")

        if native_verifier.credential_registry is None:
            raise RuntimeError("Credential registry required")

        if midnight_client is not None or credential_lookup is not None:
            raise RuntimeError(
                "Conflicting verifier configuration"
            )

        verifier = native_verifier

    elif key == "real":
        if midnight_client is not None or credential_lookup is not None:
            raise RuntimeError(
                "Real mode requires NativePolicyVerifier"
            )

        verifier = UnconfiguredVerifier(mode, now)

    elif key == "simulated":
        verifier = SimulatedProofVerifier(now)
    elif midnight_client is None or credential_lookup is None:
        verifier = UnconfiguredVerifier(mode, now)  # fails closed, never falls back
    else:
        verifier = MidnightProofVerifier(
            mode=mode, client=midnight_client,
            credential_lookup=credential_lookup, now=now,
        )

    svc.configure(svc.PolicyDependencies(
        memberships=memberships, devices=devices, requests=requests,
        finalisations=finalisations, verifier=verifier, now=now,
        get_connection=_with_read_transaction(get_connection), transaction=transaction,
        allowed_verification_modes=frozenset({mode}),  # exactly one mode, no mixing
    ))

    with transaction() as conn:
        init_policy_tables(conn)