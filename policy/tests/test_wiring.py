import dataclasses
from datetime import timedelta

import pytest

from policy.models.policy_models import Action, Reason
from policy.services import eligibility_service as eligibility
from policy.services import wiring
from policy.services.verifier import (
    MidnightProofVerifier, SimulatedProofVerifier, UnconfiguredVerifier,
    context_digest,
)

from .fakes import CIRCLE, T0, mid


def init(env, **kw):
    wiring.init_policy_service(
        memberships=env.members, devices=env.devices, requests=env.requests,
        finalisations=env.finalisations, now=env.clock,
        get_connection=env.get_connection, transaction=env.transaction, **kw)
    return eligibility.get_dependencies()


def corroborate(env, proof):
    env.clock.t = T0 + timedelta(minutes=6)
    return eligibility.check_eligibility(
        CIRCLE, mid("dilini"), Action.CORROBORATE, request_id="req_1",
        device_id="device_dilini", proof=proof, response="SUPPORTS_REQUEST",
        submission_id="sub_00000000-0000-4000-8000-0000000000c1",
        received_at=env.clock())


def test_default_is_real_midnight_and_fails_closed(env, monkeypatch):
    monkeypatch.delenv("POLICY_VERIFIER_MODE", raising=False)
    deps = init(env)
    assert deps.allowed_verification_modes == frozenset({"REAL_MIDNIGHT"})
    assert isinstance(deps.verifier, UnconfiguredVerifier)
    assert corroborate(env, env.proof).reason_code == Reason.VERIFIER_UNAVAILABLE


def test_no_fallback_to_simulation_when_real_is_selected(env, monkeypatch):
    monkeypatch.delenv("POLICY_VERIFIER_MODE", raising=False)
    init(env)
    simulated = dataclasses.replace(
        env.proof, proof=f"SIMULATED:{context_digest(env.proof)}")
    result = corroborate(env, simulated)
    assert not result.eligible


def test_simulated_mode_must_be_explicit_and_is_labelled(env):
    deps = init(env, verifier_mode="simulated")
    assert isinstance(deps.verifier, SimulatedProofVerifier)
    assert deps.allowed_verification_modes == frozenset({"SIMULATED"})
    proof = dataclasses.replace(env.proof, proof=f"SIMULATED:{context_digest(env.proof)}")
    result = corroborate(env, proof)
    assert result.eligible and result.verification_mode == "SIMULATED"


def test_env_variable_selects_mode(env, monkeypatch):
    monkeypatch.setenv("POLICY_VERIFIER_MODE", "simulated")
    assert isinstance(init(env).verifier, SimulatedProofVerifier)


def test_unknown_mode_is_rejected(env):
    with pytest.raises(RuntimeError):
        init(env, verifier_mode="mock")


def test_local_prototype_mode_is_distinct_from_real(env):
    deps = init(env, verifier_mode="local", midnight_client=object(),
                credential_lookup=lambda m: "cc" * 32)
    assert isinstance(deps.verifier, MidnightProofVerifier)
    assert deps.allowed_verification_modes == frozenset({"LOCAL_MIDNIGHT_PROTOTYPE"})


def test_policy_tables_are_created(env):
    init(env, verifier_mode="simulated")
    c = env.get_connection()
    try:
        names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        c.close()
    assert {"policy_snapshots", "policy_decisions", "stored_proofs"} <= names


def test_request_facade_forwards_the_callers_connection():
    seen = {}

    def spy(name):
        def fn(*args, **kw):
            seen[name] = kw.get("connection")
            return name
        return fn

    facade = wiring.RequestSourceFacade(
        get_request=spy("a"), get_challenge=spy("b"), get_timing=spy("c"),
        get_accepted_ids=spy("d"), has_sender_decision=spy("e"))
    marker = object()
    facade.get_request("r", connection=marker)
    facade.get_challenge_for_request("r", connection=marker)
    facade.get_waiting_timing_status(request_id="r", connection=marker)
    facade.get_accepted_corroborator_ids("r", connection=marker)
    facade.has_accepted_sender_decision("r", connection=marker)
    assert all(seen[k] is marker for k in "abcde")
    wiring.FinalisationFacade(spy("f")).get_finalisation_record("r", connection=marker)
    assert seen["f"] is marker