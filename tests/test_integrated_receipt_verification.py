import asyncio
import sqlite3

from copy import deepcopy
from types import SimpleNamespace
from datetime import datetime

import pytest

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from fastapi.testclient import TestClient

from app import database

import app.integration_adapters as adapters

from app.integration_adapters import (
    AuthoritativeBaseVerificationDependencies,
    IntegratedReceiptVerificationDependencies,
    get_integrated_receipt_verification_service,
)

from request_management.app.routers.receipt_verification import (
    get_receipt_verification_service,
    RECEIPT_REQUEST_EXAMPLE,
)

from request_management.app.services.receipt_verification_service import (
    ReceiptVerificationService,
    create_unavailable_cardano_result,
)

from request_management.app.services.authoritative_verification_dependencies import (
    AuthoritativeVerificationDependencies,
)

from shared.signatures import sign_with_test_key

from request_management.app.models.receipt_verification import SignedEvidence

from main import create_integrated_app


# --------------------------------------------------
# 1. Database connection fixture
# --------------------------------------------------

@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    try:
        yield conn
    finally:
        conn.close()


# --------------------------------------------------
# 2. Verification snapshot and transaction ownership
# --------------------------------------------------

def test_base_dependencies_require_active_transaction(
    connection,
):

    dependencies = AuthoritativeBaseVerificationDependencies(
        connection=connection,
    )

    with pytest.raises(RuntimeError):
        dependencies._require_snapshot()


def test_base_dependencies_accept_active_transaction(
    connection,
):

    connection.execute("BEGIN")

    dependencies = AuthoritativeBaseVerificationDependencies(
        connection=connection,
    )

    dependencies._require_snapshot()

    assert connection.in_transaction


def test_base_dependencies_preserve_caller_transaction(
    connection,
):

    connection.execute(
        "CREATE TABLE sample (value TEXT)"
    )

    connection.execute("BEGIN")

    connection.execute(
        "INSERT INTO sample VALUES ('preserved')"
    )

    dependencies = AuthoritativeBaseVerificationDependencies(
        connection=connection,
    )

    dependencies._require_snapshot()

    assert connection.in_transaction

    assert connection.execute(
        "SELECT value FROM sample"
    ).fetchone()[0] == "preserved"

    connection.rollback()

    assert connection.execute(
        "SELECT COUNT(*) FROM sample"
    ).fetchone()[0] == 0


def test_integrated_service_uses_read_only_snapshot(
    monkeypatch,
):

    conn = sqlite3.connect(":memory:")

    monkeypatch.setattr(
        database,
        "get_connection",
        lambda: conn,
    )

    async def check():

        generator = (
            get_integrated_receipt_verification_service()
        )

        try:

            service = await anext(generator)

            assert isinstance(
                service,
                ReceiptVerificationService,
            )

            assert conn.in_transaction

            assert conn.execute(
                "PRAGMA query_only"
            ).fetchone()[0] == 1

            with pytest.raises(sqlite3.OperationalError):
                conn.execute(
                    "CREATE TABLE forbidden (id INTEGER)"
                )

        finally:
            await generator.aclose()

        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    asyncio.run(check())


def test_integrated_service_closes_connection_on_error(
    monkeypatch,
):

    conn = sqlite3.connect(":memory:")

    monkeypatch.setattr(
        database,
        "get_connection",
        lambda: conn,
    )

    async def check():

        generator = (
            get_integrated_receipt_verification_service()
        )

        await anext(generator)

        with pytest.raises(RuntimeError):
            await generator.athrow(
                RuntimeError("Simulated verification failure")
            )

        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    asyncio.run(check())


# --------------------------------------------------
# 3. Integrated application registration
# --------------------------------------------------

def test_integrated_application_registers_verification(
    monkeypatch,
    tmp_path,
):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "integration.db",
    )

    application = create_integrated_app(
        policy_service=object(),
    )

    assert (
        application.dependency_overrides[
            get_receipt_verification_service
        ]
        is get_integrated_receipt_verification_service
    )

    paths = application.openapi()["paths"]

    assert "/api/receipts/verify" in paths

    assert "post" in paths["/api/receipts/verify"]

    with TestClient(application) as client:

        response = client.post(
            "/api/receipts/verify",
            json={},
        )

        assert response.status_code == 401

        assert (
            response.json()["detail"]["code"]
            == "AUTHENTICATION_REQUIRED"
        )


# --------------------------------------------------
# 4. Authoritative verification environment
# --------------------------------------------------

@pytest.fixture
def verification_environment(connection, monkeypatch):

    connection.execute("BEGIN")

    request_id = (
        "req_550e8400-e29b-41d4-a716-446655440000"
    )

    challenge_id = (
        "ch_550e8400-e29b-41d4-a716-446655440001"
    )

    request = {
        "requestId": request_id,
        "requestHash": "a" * 64,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "policyVersion": 1,
        "circleId": "circle_perera",
    }

    challenge = {
        "requestId": request_id,
        "requestHash": "a" * 64,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "challengeId": challenge_id,
        "challengeCommitment": "b" * 64,
        "issuedAt": "2026-11-26T12:00:00Z",
        "expiresAt": "2026-11-26T12:10:00Z",
    }

    payload = {
        "version": 1,
        "requestId": request_id,
        "requestHash": "a" * 64,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "deviceId": "device_mum_01",
        "decision": "CONFIRMED",
        "challengeId": challenge_id,
        "challengeCommitment": "b" * 64,
        "policyVersion": 1,
        "expiresAt": "2026-11-26T12:10:00Z",
        "signedAt": "2026-11-26T12:05:00Z",
    }

    private_key = Ed25519PrivateKey.generate()

    evidence = SignedEvidence(
        signedPayload=payload,
        signature=sign_with_test_key(
            payload,
            private_key,
        ),
        receivedAt="2026-11-26T12:05:01Z",
        acceptedAt="2026-11-26T12:05:02Z",
        policyDecisionId="test-policy-decision-001",
    )

    envelope = SimpleNamespace(
        receipt=SimpleNamespace(
            requestId=request_id,
            requestHash="a" * 64,
            policyVersion=1,
        )
    )

    state = {
        "request": request,
        "challenge": challenge,
        "public_key": private_key.public_key(),
        "historical_trust": True,
        "current_trust": True,
        "device": {
            "deviceId": "device_mum_01",
            "ownerId": "mum",
            "status": "ACTIVE",
        },
        "member": {
            "memberId": "member_perera_dilini",
            "circleId": "circle_perera",
            "userId": "dilini",
            "status": "ACTIVE",
        },
    }

    def request_lookup(request_id, *, connection):

        assert connection.in_transaction

        return deepcopy(state["request"])

    def challenge_lookup(request_id, *, connection):

        assert connection.in_transaction

        return deepcopy(state["challenge"])

    def public_key_lookup(device_id, *, connection):

        assert connection.in_transaction

        return state["public_key"]

    def historical_trust(
        device_id,
        checked_at,
        *,
        connection,
    ):

        assert connection.in_transaction
        assert isinstance(checked_at, datetime)
        assert checked_at.tzinfo is not None

        return state["historical_trust"]

    def current_trust(device_id, *, connection):

        assert connection.in_transaction

        return state["current_trust"]

    def device_lookup(device_id, *, connection):

        assert connection.in_transaction

        return deepcopy(state["device"])

    def member_lookup(member_id, *, connection):

        assert connection.in_transaction

        return deepcopy(state["member"])

    monkeypatch.setattr(
        adapters,
        "get_request",
        request_lookup,
    )

    monkeypatch.setattr(
        adapters,
        "get_challenge_for_request",
        challenge_lookup,
    )

    monkeypatch.setattr(
        adapters,
        "get_device_public_key",
        public_key_lookup,
    )

    monkeypatch.setattr(
        adapters,
        "is_device_trusted_at",
        historical_trust,
    )

    monkeypatch.setattr(
        adapters,
        "is_device_trusted_now",
        current_trust,
    )

    monkeypatch.setattr(
        adapters,
        "get_device_by_id",
        device_lookup,
    )

    monkeypatch.setattr(
        adapters,
        "get_member_by_id",
        member_lookup,
    )

    dependencies = (
        AuthoritativeBaseVerificationDependencies(
            connection=connection,
        )
    )

    return dependencies, envelope, evidence, state


# --------------------------------------------------
# 5. Authoritative receipt binding
# --------------------------------------------------

def test_authoritative_receipt_binding(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    assert asyncio.run(
        dependencies.verify_receipt_request_binding(
            envelope
        )
    ) is True


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "different-request"),
        ("requestHash", "c" * 64),
        ("policyVersion", 2),
    ],
)
def test_receipt_binding_rejects_mismatch(
    verification_environment,
    field,
    value,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    setattr(envelope.receipt, field, value)

    assert asyncio.run(
        dependencies.verify_receipt_request_binding(
            envelope
        )
    ) is False


def test_receipt_binding_rejects_missing_request(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    state["request"] = None

    assert asyncio.run(
        dependencies.verify_receipt_request_binding(
            envelope
        )
    ) is False


# --------------------------------------------------
# 6. Authoritative evidence binding
# --------------------------------------------------

def test_authoritative_evidence_binding(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is True


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", "different-request"),
        ("requestHash", "c" * 64),
        ("requesterId", "different-requester"),
        ("expectedSenderId", "different-sender"),
        ("policyVersion", 2),
        ("challengeId", "different-challenge"),
        ("challengeCommitment", "d" * 64),
        ("expiresAt", "2026-11-26T12:20:00Z"),
        ("signedAt", "2026-11-26T11:59:59Z"),
        ("signedAt", "2026-11-26T12:10:00Z"),
        ("signedAt", "2026-11-26T12:10:01Z"),
    ],
)
def test_evidence_binding_rejects_tampering(
    verification_environment,
    field,
    value,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    evidence.signedPayload[field] = value

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is False


@pytest.mark.parametrize(
    "missing_record",
    ["request", "challenge"],
)
def test_evidence_binding_rejects_missing_record(
    verification_environment,
    missing_record,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    state[missing_record] = None

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is False


# --------------------------------------------------
# 7. Cryptographic signature verification
# --------------------------------------------------

def test_authoritative_signature_valid(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    assert asyncio.run(
        dependencies.verify_signature(
            envelope,
            evidence,
        )
    ) is True


def test_authoritative_signature_rejects_tampering(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    evidence.signedPayload["decision"] = "REJECTED"

    assert asyncio.run(
        dependencies.verify_signature(
            envelope,
            evidence,
        )
    ) is False


def test_authoritative_signature_rejects_wrong_key(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    state["public_key"] = (
        Ed25519PrivateKey.generate().public_key()
    )

    assert asyncio.run(
        dependencies.verify_signature(
            envelope,
            evidence,
        )
    ) is False


def test_authoritative_signature_missing_key(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    state["public_key"] = None

    assert asyncio.run(
        dependencies.verify_signature(
            envelope,
            evidence,
        )
    ) is None


# --------------------------------------------------
# 8. Historical and current device trust
# --------------------------------------------------

@pytest.mark.parametrize(
    "historical,current",
    [
        (True, True),
        (True, False),
        (False, True),
        (False, False),
    ],
)
def test_historical_and_current_trust_independent(
    monkeypatch,
    verification_environment,
    historical,
    current,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    _configure_persisted_receipt_trust(
        monkeypatch, dependencies, evidence, state
    )

    state["historical_trust"] = historical
    state["current_trust"] = current

    assert asyncio.run(
        dependencies.verify_historical_device_trust(
            envelope,
            evidence,
        )
    ) is historical

    assert asyncio.run(
        dependencies.verify_current_device_trust(
            envelope,
            evidence,
        )
    ) is current



# --------------------------------------------------
# 9. Evidence immutability
# --------------------------------------------------

def test_verification_does_not_modify_evidence(
    monkeypatch,
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    _configure_persisted_receipt_trust(
        monkeypatch, dependencies, evidence, state
    )

    original_payload = deepcopy(
        evidence.signedPayload
    )

    original_signature = evidence.signature

    async def check():

        await dependencies.verify_signature(
            envelope,
            evidence,
        )

        await dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )

        await dependencies.verify_historical_device_trust(
            envelope,
            evidence,
        )

        await dependencies.verify_current_device_trust(
            envelope,
            evidence,
        )

    asyncio.run(check())

    assert evidence.signedPayload == original_payload
    assert evidence.signature == original_signature



# --------------------------------------------------
# 10. Authoritative direct signer binding
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision",
    ["CONFIRMED", "REJECTED"],
)
def test_direct_decision_correct_device_owner(
    verification_environment,
    decision,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    evidence.signedPayload["decision"] = decision

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is True


@pytest.mark.parametrize(
    "owner_id",
    ["alex", "dilini", "unrelated_user"],
)
def test_direct_decision_wrong_device_owner(
    verification_environment,
    owner_id,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    state["device"]["ownerId"] = owner_id

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is False


def test_valid_signature_does_not_override_wrong_owner(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    state["device"]["ownerId"] = "unrelated_user"

    async def check():

        assert await dependencies.verify_signature(
            envelope,
            evidence,
        ) is True

        assert await dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        ) is False

    asyncio.run(check())


def test_signer_binding_missing_device(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    state["device"] = None

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is None


def test_signer_binding_wrong_device_identifier(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    state["device"]["deviceId"] = "different_device"

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is False


def test_signer_binding_unsupported_decision(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    evidence.signedPayload["decision"] = "UNKNOWN"

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is False


# --------------------------------------------------
# 11. Corroboration verification environment
# --------------------------------------------------

@pytest.fixture
def corroboration_verification_environment(
    verification_environment,
):

    dependencies, envelope, evidence, state = (
        verification_environment
    )

    evidence.signedPayload.update({
        "decision": "CORROBORATED",
        "corroboratorId": "member_perera_dilini",
        "response": "SUPPORTS_REQUEST",
        "deviceId": "device_dilini_01",
    })

    state["device"] = {
        "deviceId": "device_dilini_01",
        "ownerId": "dilini",
        "status": "ACTIVE",
    }

    return dependencies, envelope, evidence, state


# --------------------------------------------------
# 12. Authoritative corroborator binding
# --------------------------------------------------

@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_corroboration_correct_membership_and_owner(
    corroboration_verification_environment,
    response,
):

    dependencies, envelope, evidence, state = (
        corroboration_verification_environment
    )

    evidence.signedPayload["response"] = response

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is True


@pytest.mark.parametrize(
    "field,value",
    [
        ("memberId", "different_member"),
        ("circleId", "different_circle"),
        ("userId", "alex"),
        ("userId", "mum"),
        ("userId", "unrelated_user"),
    ],
)
def test_corroboration_rejects_invalid_membership(
    corroboration_verification_environment,
    field,
    value,
):

    dependencies, envelope, evidence, state = (
        corroboration_verification_environment
    )

    state["member"][field] = value

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is False


def test_corroboration_missing_membership(
    corroboration_verification_environment,
):

    dependencies, envelope, evidence, state = (
        corroboration_verification_environment
    )

    state["member"] = None

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is None


def test_corroboration_wrong_device_owner(
    corroboration_verification_environment,
):

    dependencies, envelope, evidence, state = (
        corroboration_verification_environment
    )

    state["device"]["ownerId"] = "unrelated_user"

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is False


def test_corroboration_missing_device(
    corroboration_verification_environment,
):

    dependencies, envelope, evidence, state = (
        corroboration_verification_environment
    )

    state["device"] = None

    assert asyncio.run(
        dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        )
    ) is None


def test_later_suspension_does_not_change_actor_binding(
    monkeypatch,
    corroboration_verification_environment,
):

    dependencies, envelope, evidence, state = (
        corroboration_verification_environment
    )

    state["member"]["status"] = "SUSPENDED"
    state["device"]["status"] = "SUSPENDED"
    state["historical_trust"] = True
    state["current_trust"] = False

    from app import integration_adapters

    monkeypatch.setattr(
        integration_adapters.circle_trust_service,
        "is_device_trusted_now",
        lambda **kwargs: state["current_trust"],
    )

    async def check():

        assert await dependencies.verify_evidence_request_binding(
            envelope,
            evidence,
        ) is True

        # P4 references are not yet integrated.
        # Actor binding remains valid, but historical trust
        # must not be asserted without authoritative evidence.
        assert await dependencies.verify_historical_device_trust(
            envelope,
            evidence,
        ) is None

        assert await dependencies.verify_current_device_trust(
            envelope,
            evidence,
        ) is False

    asyncio.run(check())



# --------------------------------------------------
# 13. Integrated P2 and P4 verification environment
# --------------------------------------------------

@pytest.fixture
def integrated_verification_environment(
    verification_environment,
):

    base, envelope, evidence, state = (
        verification_environment
    )

    envelope.receipt.receiptId = (
        "rcpt_550e8400-e29b-41d4-a716-446655440002"
    )

    envelope.receipt.model_dump = lambda **kwargs: {
        "receiptId": envelope.receipt.receiptId,
        "requestId": envelope.receipt.requestId,
        "requestHash": envelope.receipt.requestHash,
        "policyVersion": envelope.receipt.policyVersion,
    }


    dependencies = IntegratedReceiptVerificationDependencies(
        connection=base._connection,
        finalisation=object(),
        base=base,
        finalisation_provider=lambda *args, **kwargs: None,
        sender_decision_provider=lambda *args, **kwargs: None,
        corroboration_provider=lambda *args, **kwargs: [],
        receipt_lookup_provider=lambda request_id: None,
        historical_check=None,
    )

    return dependencies, envelope, evidence, state


# --------------------------------------------------
# 14. Tri-state verification aggregation cases
# --------------------------------------------------

VERIFICATION_AGGREGATION_CASES = [
    (True, True, True),
    (True, False, False),
    (True, None, None),
    (False, True, False),
    (False, False, False),
    (False, None, False),
    (None, True, None),
    (None, False, False),
    (None, None, None),
]


# --------------------------------------------------
# 15. Persisted receipt identity aggregation
# --------------------------------------------------

@pytest.mark.parametrize(
    "base_result,identity_result,expected",
    VERIFICATION_AGGREGATION_CASES,
)
def test_integrated_receipt_identity_aggregation(
    integrated_verification_environment,
    monkeypatch,
    base_result,
    identity_result,
    expected,
):

    dependencies, envelope, evidence, state = (
        integrated_verification_environment
    )

    async def base_check(self, supplied_envelope):

        return base_result

    def identity_check(**kwargs):

        assert kwargs["request_id"] == (
            envelope.receipt.requestId
        )

        assert kwargs["receipt_id"] == (
            envelope.receipt.receiptId
        )

        assert callable(
            kwargs["receipt_lookup_provider"]
        )

        return identity_result

    monkeypatch.setattr(
        AuthoritativeVerificationDependencies,
        "verify_receipt_request_binding",
        base_check,
    )

    monkeypatch.setattr(
        adapters,
        "verify_persisted_receipt_identity",
        identity_check,
    )

    assert asyncio.run(
        dependencies.verify_receipt_request_binding(
            envelope
        )
    ) is expected

    assert dependencies._connection.in_transaction


# --------------------------------------------------
# 16. Authoritative outcome consistency aggregation
# --------------------------------------------------

@pytest.mark.parametrize(
    "compatibility_result,authoritative_result,expected",
    VERIFICATION_AGGREGATION_CASES,
)
def test_integrated_outcome_aggregation(
    integrated_verification_environment,
    monkeypatch,
    compatibility_result,
    authoritative_result,
    expected,
):

    dependencies, envelope, evidence, state = (
        integrated_verification_environment
    )

    async def compatibility_check(
        self,
        supplied_envelope,
    ):

        return compatibility_result

    def authoritative_check(**kwargs):

        assert kwargs["connection"] is (
            dependencies._connection
        )

        assert kwargs["connection"].in_transaction

        assert kwargs["receipt"]["requestId"] == (
            envelope.receipt.requestId
        )

        return authoritative_result

    monkeypatch.setattr(
        AuthoritativeVerificationDependencies,
        "verify_outcome_consistency",
        compatibility_check,
    )

    monkeypatch.setattr(
        adapters,
        "verify_finalised_receipt",
        authoritative_check,
    )

    assert asyncio.run(
        dependencies.verify_outcome_consistency(
            envelope
        )
    ) is expected

    assert dependencies._connection.in_transaction


# --------------------------------------------------
# 17. Historical corroboration acceptance aggregation
# --------------------------------------------------

@pytest.mark.parametrize(
    "historical_result,corroboration_result,expected",
    VERIFICATION_AGGREGATION_CASES,
)
def test_integrated_historical_acceptance_aggregation(
    integrated_verification_environment,
    monkeypatch,
    historical_result,
    corroboration_result,
    expected,
):

    dependencies, envelope, evidence, state = (
        integrated_verification_environment
    )

    evidence.signedPayload["decision"] = "CORROBORATED"

    async def historical_check(
        self,
        supplied_envelope,
        supplied_evidence,
    ):

        return historical_result

    def corroboration_check(**kwargs):

        assert kwargs["connection"] is (
            dependencies._connection
        )

        assert kwargs["connection"].in_transaction

        assert kwargs["request_id"] == (
            envelope.receipt.requestId
        )

        return corroboration_result

    monkeypatch.setattr(
        AuthoritativeVerificationDependencies,
        "verify_historical_acceptance",
        historical_check,
    )

    monkeypatch.setattr(
        adapters,
        "verify_corroboration_record",
        corroboration_check,
    )

    assert asyncio.run(
        dependencies.verify_historical_acceptance(
            envelope,
            evidence,
        )
    ) is expected

    assert dependencies._connection.in_transaction


# --------------------------------------------------
# 18. Direct historical acceptance preservation
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision",
    ["CONFIRMED", "REJECTED"],
)
@pytest.mark.parametrize(
    "historical_result",
    [True, False, None],
)
def test_direct_historical_acceptance_preserved(
    integrated_verification_environment,
    monkeypatch,
    decision,
    historical_result,
):

    dependencies, envelope, evidence, state = (
        integrated_verification_environment
    )

    evidence.signedPayload["decision"] = decision

    async def historical_check(
        self,
        supplied_envelope,
        supplied_evidence,
    ):

        return historical_result

    def unexpected_corroboration_check(**kwargs):

        pytest.fail(
            "Direct evidence must not invoke "
            "corroboration verification."
        )

    monkeypatch.setattr(
        AuthoritativeVerificationDependencies,
        "verify_historical_acceptance",
        historical_check,
    )

    monkeypatch.setattr(
        adapters,
        "verify_corroboration_record",
        unexpected_corroboration_check,
    )

    assert asyncio.run(
        dependencies.verify_historical_acceptance(
            envelope,
            evidence,
        )
    ) is historical_result


# --------------------------------------------------
# 19. Authenticated integrated verification endpoint
# --------------------------------------------------

def test_authenticated_integrated_verification_endpoint(
    monkeypatch,
    tmp_path,
):

    from app.device_registry import provision_demo_devices
    from app.membership_service import provision_demo_memberships

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "authenticated_verification.db",
    )

    application = create_integrated_app(
        policy_service=object(),
    )

    # Explicitly provision demo users and trusted devices.
    provision_demo_devices()

    # Explicitly provision active circle memberships.
    provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=False,
    )
    async def unavailable_cardano(
        self,
        envelope,
    ):

        return create_unavailable_cardano_result(
            envelope,
            "CARDANO_SERVICE_UNAVAILABLE",
        )

    monkeypatch.setattr(
        ReceiptVerificationService,
        "verify_cardano",
        unavailable_cardano,
    )

    envelope = deepcopy(RECEIPT_REQUEST_EXAMPLE)

    envelope["receipt"]["outcome"] = "UNVERIFIED"

    envelope["receipt"]["reasonCode"] = (
        "NO_CORROBORATION"
    )

    envelope["receipt"]["evidence"] = []

    monkeypatch.setattr(
        adapters,
        "verify_persisted_receipt_identity",
        lambda **kwargs: None,
    )

    with TestClient(application) as client:

        session = client.post(
            "/api/demo/session",
            json={
                "userId": "dilini",
                "deviceId": "device_dilini_01",
            },
        )

        assert session.status_code == 200, session.text

        token = session.json()["accessToken"]

        response = client.post(
            "/api/receipts/verify",
            headers={
                "Authorization": f"Bearer {token}",
            },
            json=envelope,
        )

        assert response.status_code == 200, response.text

        result = response.json()

        expected_fields = {
            "signatureValid",
            "requestBindingValid",
            "validWhenSigned",
            "historicalAcceptanceValid",
            "outcomeConsistencyValid",
            "trustedNow",
            "cardanoCommitmentValid",
            "cardanoVerification",
        }

        assert set(result) == expected_fields

        assert result["signatureValid"] is None

        assert result["validWhenSigned"] is None

        assert result["trustedNow"] is None

        assert (
            result["historicalAcceptanceValid"]
            is None
        )

        assert result["requestBindingValid"] is False

        assert result["outcomeConsistencyValid"] is False

        assert result["cardanoCommitmentValid"] is None

        assert (
            result["cardanoVerification"]["status"]
            == "UNAVAILABLE"
        )

def _configure_persisted_receipt_trust(
    monkeypatch, dependencies, evidence, state
):
    from app import integration_adapters
    from app import historical_trust_service
    from decisions import decision_store
    from decisions import historical_trust_store

    payload = evidence.signedPayload
    connection = dependencies._connection

    original = evidence.model_dump(mode="json")

    def lookup_decision(request_id, connection=None):
        assert connection is dependencies._connection
        assert connection.in_transaction

        if request_id != payload["requestId"]:
            return None

        return deepcopy(original)

    request = integration_adapters.get_request(
        payload["requestId"],
        connection=connection,
    )

    assert request is not None

    identity = {
        "schemaVersion": 1,
        "userId": request["expectedSenderId"],
        "memberId": "test-only-member",
        "circleId": request["circleId"],
        "deviceId": payload["deviceId"],
        "deviceTrustEventId": 1,
        "circleTrustEventId": 1,
        "membershipEventId": 1,
    }

    references = {
        "signingReference": {
            **identity,
            "observedAt": payload["signedAt"],
        },
        "acceptanceReference": {
            **identity,
            "observedAt": original["acceptedAt"],
        },
    }

    def lookup_references(*, request_id, connection):
        assert connection is dependencies._connection
        assert connection.in_transaction
        assert request_id == payload["requestId"]
        return deepcopy(references)

    def validate_reference(**kwargs):
        assert kwargs["connection"] is connection
        assert connection.in_transaction
        assert kwargs["circle_id"] == request["circleId"]
        assert kwargs["device_id"] == payload["deviceId"]
        assert kwargs["user_id"] == request["expectedSenderId"]
        assert kwargs["member_id"] == identity["memberId"]
        assert kwargs["reference"] in references.values()
        return state["historical_trust"]

    def current_trust(*, device_id, circle_id, connection):
        assert connection is dependencies._connection
        assert connection.in_transaction
        assert device_id == payload["deviceId"]
        assert circle_id == request["circleId"]
        return state["current_trust"]

    monkeypatch.setattr(
        decision_store,
        "get_accepted_sender_decision",
        lookup_decision,
    )

    monkeypatch.setattr(
        historical_trust_store,
        "get_decision_trust",
        lookup_references,
    )

    monkeypatch.setattr(
        historical_trust_service,
        "validate_historical_trust_reference",
        validate_reference,
    )

    monkeypatch.setattr(
        integration_adapters.circle_trust_service,
        "is_device_trusted_now",
        current_trust,
    )

    return references
