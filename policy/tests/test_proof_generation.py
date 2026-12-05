from datetime import timedelta
from types import SimpleNamespace

import pytest

from app import (
    database,
    clock,
    membership_service,
    device_registry,
    credential_registry,
)

from policy.services.proof_generation import (
    ProofGenerationService,
    ProofGenerationError,
)
from policy.models.proof import MidnightProofSubmission
from policy.adapters.foundation_adapter import FoundationPolicyAdapter
from app import circle_trust_service

from .test_genuine_witness_proof import environment


@pytest.fixture
def generation(environment):
    store, credential, context, engine = environment

    member = membership_service.get_member_by_id(
        credential["memberId"]
    )

    user_id = member["userId"]

    # Establish circle-specific trust in the isolated test database.
    # Global device registration alone does not grant circle access.
    circle_id = context["circleId"]
    device_id = "device_dilini_01"
    member_id = member["memberId"]

    assert member["circleId"] == circle_id
    assert member["status"] == "ACTIVE"

    with database.transaction() as conn:
        assert device_registry.device_belongs_to_user(
            device_id,
            user_id,
            connection=conn,
        ) is True

        assert device_registry.is_device_trusted_now(
            device_id,
            connection=conn,
        ) is True

        stamp = clock.format_internal_timestamp(clock.now())

        existing = conn.execute(
            """
            SELECT member_id, status
            FROM circle_device_trust
            WHERE circle_id = ? AND device_id = ?
            """,
            (circle_id, device_id),
        ).fetchone()

        if existing is None:
            conn.execute(
                """
                INSERT INTO circle_device_trust (
                    circle_id,
                    device_id,
                    member_id,
                    status,
                    requested_at,
                    updated_at
                )
                VALUES (?, ?, ?, 'TRUSTED', ?, ?)
                """,
                (
                    circle_id,
                    device_id,
                    member_id,
                    stamp,
                    stamp,
                ),
            )

            conn.execute(
                """
                INSERT INTO circle_device_trust_history (
                    circle_id,
                    device_id,
                    previous_status,
                    new_status,
                    effective_at,
                    reason
                )
                VALUES (?, ?, NULL, 'TRUSTED', ?, ?)
                """,
                (
                    circle_id,
                    device_id,
                    stamp,
                    "Isolated proof generation test fixture",
                ),
            )
        else:
            assert existing["member_id"] == member_id
            assert existing["status"] == "TRUSTED"

        assert circle_trust_service.is_device_trusted_now(
            circle_id=circle_id,
            device_id=device_id,
            connection=conn,
        ) is True

        assert FoundationPolicyAdapter().is_circle_device_trusted_now(
            circle_id=circle_id,
            device_id=device_id,
            connection=conn,
        ) is True

        assert not conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

    request = {
        "circleId": context["circleId"],
        "requestId": context["requestId"],
        "requestHash": context["requestHash"],
        "requesterId": context["requesterId"],
        "expectedSenderId": context["expectedSenderId"],
        "challengeId": context["challengeId"],
        "challengeCommitment": context["challengeCommitment"],
        "policyVersion": context["policyVersion"],
        "expiresAt": clock.format_timestamp(
            clock.now() + timedelta(minutes=10)
        ),
    }

    def get_request_context(request_id, connection=None):
        assert connection.in_transaction

        if request_id != request["requestId"]:
            return None

        return dict(request)

    requests = SimpleNamespace(
        get_request_context=get_request_context
    )

    service = ProofGenerationService(
        engine=engine,
        store=store,
        memberships=membership_service,
        devices=FoundationPolicyAdapter(),
        requests=requests,
        credential_registry=credential_registry,
        get_connection=database.get_connection,
        now=clock.now,
        authorize=lambda **kwargs: True,
    )

    args = {
        "authenticated_user_id": user_id,
        "authenticated_device_id": "device_dilini_01",
        "request_id": request["requestId"],
        "response": "SUPPORTS_REQUEST",
    }

    return service, args, request, engine


def test_genuine_generation(generation):
    service, args, request, _ = generation

    result = service.generate(**args)

    submission = MidnightProofSubmission(**result)

    assert submission.request_id == request["requestId"]
    assert submission.response == args["response"]
    assert submission.proof

    assert set(result) == {
        "proof",
        "circle_id",
        "action",
        "request_id",
        "request_hash",
        "challenge_id",
        "challenge_commitment",
        "policy_version",
        "response",
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("authenticated_user_id", "unknown_user"),
        ("authenticated_device_id", "device_mum_01"),
        ("request_id", "unknown_request"),
        ("response", "INVALID"),
    ],
)
def test_invalid_generation_request(
    generation, field, value
):
    service, args, _, _ = generation

    with pytest.raises(ProofGenerationError):
        service.generate(**{**args, field: value})


def test_policy_denial(generation):
    service, args, _, _ = generation

    service._authorize = lambda **kwargs: False

    with pytest.raises(
        ProofGenerationError,
        match="CORROBORATION_INELIGIBLE",
    ):
        service.generate(**args)


def test_expired_request(generation):
    service, args, request, _ = generation

    request["expiresAt"] = clock.format_timestamp(
        clock.now() - timedelta(seconds=1)
    )

    with pytest.raises(
        ProofGenerationError,
        match="REQUEST_EXPIRED",
    ):
        service.generate(**args)


def test_context_change_during_generation(
    generation, monkeypatch
):
    service, args, request, engine = generation

    original = engine.generate

    def generate_and_change(**kwargs):
        result = original(**kwargs)

        request["requestHash"] = "ff" * 32

        return result

    monkeypatch.setattr(
        engine, "generate", generate_and_change
    )

    with pytest.raises(
        ProofGenerationError,
        match="PROOF_CONTEXT_CHANGED",
    ):
        service.generate(**args)


def test_prover_capacity(generation):
    service, args, _, _ = generation

    assert service._slots.acquire(blocking=False)
    assert service._slots.acquire(blocking=False)

    try:
        with pytest.raises(
            ProofGenerationError,
            match="PROVER_BUSY",
        ):
            service.generate(**args)
    finally:
        service._slots.release()
        service._slots.release()
