from dataclasses import replace
from datetime import timedelta

import pytest

from policy.services import eligibility_service as el

from .fakes import T0, mid
from .test_proof_persistance import _count


def authorize(
    env,
    user="dilini",
    device=None,
    response="SUPPORTS_REQUEST",
    request_changes=None,
):
    with env.transaction() as conn:
        request = env.requests.get_request(
            "req_1", connection=conn
        )

        request.update(request_changes or {})

        result = el.authorize_proof_generation(
            connection=conn,
            request=request,
            member={"memberId": mid(user)},
            device_id=device or f"device_{user}",
            response=response,
            checked_at=env.clock(),
        )

        assert conn.in_transaction

    return result


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_authorized_generation(env, response):
    env.clock.t = T0 + timedelta(minutes=6)

    assert authorize(env, response=response) is True
    assert env.verifier.calls == 0
    assert _count(env, "stored_proofs") == 0
    assert _count(env, "policy_decisions") == 0


@pytest.mark.parametrize("user", ["alex", "mum"])
def test_excluded_participants(env, user):
    env.clock.t = T0 + timedelta(minutes=6)

    assert authorize(env, user=user) is False


def test_untrusted_device(env):
    env.clock.t = T0 + timedelta(minutes=6)
    env.devices.revoke_device("device_dilini")

    assert authorize(env) is False


def test_wrong_device_owner(env):
    env.clock.t = T0 + timedelta(minutes=6)

    assert authorize(
        env, device="device_mum"
    ) is False


def test_locked_request(env):
    env.clock.t = T0 + timedelta(minutes=1)

    assert authorize(env) is False


def test_expired_request(env):
    env.clock.t = T0 + timedelta(minutes=11)

    assert authorize(env) is False


def test_cancelled_request(env):
    env.clock.t = T0 + timedelta(minutes=6)

    env.requests.contexts["req_1"] = replace(
        env.requests.contexts["req_1"],
        request_status="cancelled",
        challenge_state="cancelled",
    )

    assert authorize(env) is False


def test_finalised_request(env, monkeypatch):
    env.clock.t = T0 + timedelta(minutes=6)

    monkeypatch.setattr(
        env.finalisations,
        "get_finalisation_record",
        lambda *args, **kwargs: {
            "requestId": "req_1"
        },
    )

    assert authorize(env) is False


def test_duplicate_corroborator(env):
    env.clock.t = T0 + timedelta(minutes=6)

    env.requests.contexts["req_1"] = replace(
        env.requests.contexts["req_1"],
        accepted_corroborator_ids=frozenset({
            mid("dilini")
        }),
    )

    assert authorize(env) is False


def test_dependency_failure(env):
    env.clock.t = T0 + timedelta(minutes=6)
    env.requests.timing_fail = True

    assert authorize(env) is False


def test_invalid_response(env):
    env.clock.t = T0 + timedelta(minutes=6)

    assert authorize(
        env, response="INVALID"
    ) is False


def test_request_hash_mismatch(env):
    env.clock.t = T0 + timedelta(minutes=6)

    assert authorize(
        env,
        request_changes={"requestHash": "ff" * 32},
    ) is False


def test_policy_version_mismatch(env):
    env.clock.t = T0 + timedelta(minutes=6)

    assert authorize(
        env,
        request_changes={"policyVersion": 999},
    ) is False


def test_active_transaction_required(env):
    conn = env.get_connection()

    try:
        with pytest.raises(
            RuntimeError,
            match="Active transaction required",
        ):
            el.authorize_proof_generation(
                connection=conn,
                request={},
                member={},
                device_id="device_dilini",
                response="SUPPORTS_REQUEST",
                checked_at=env.clock(),
            )
    finally:
        conn.close()
