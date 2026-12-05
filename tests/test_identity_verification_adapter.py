"""DeepProof - Authoritative Identity Verification Adapter Tests.

Owner: Person 2
Reference: Integration Specification v5.4
"""

import sqlite3
from unittest.mock import Mock

import pytest

from request_management.app.models.receipt_verification import (
    SignedEvidence,
)

from request_management.app.services.identity_verification_adapter import (
    SigningActorResolver,
    IdentitySignatureVerifier,
    IdentityDeviceTrustVerifier,
)


# --------------------------------------------------
# 1. Shared test constants
# --------------------------------------------------

CIRCLE_ID = "circle_perera"
REQUESTER_ID = "nethara"
EXPECTED_SENDER_ID = "mum"
CORROBORATOR_ID = "member_perera_dilini"
CORROBORATOR_USER_ID = "dilini"

REQUEST_ID = "req_12345678-1234-4234-8234-123456789abc"
CHALLENGE_ID = "ch_87654321-4321-4321-8321-abcdef123456"

REQUEST_HASH = "a" * 64
CHALLENGE_COMMITMENT = "b" * 64

SIGNED_AT = "2026-11-27T10:01:00Z"
RECEIVED_AT = "2026-11-27T10:01:01Z"
ACCEPTED_AT = "2026-11-27T10:01:02Z"
EXPIRES_AT = "2026-11-27T10:10:00Z"


# --------------------------------------------------
# 2. Shared fixtures
# --------------------------------------------------

@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")
    conn.execute("BEGIN")

    try:
        yield conn

    finally:
        if conn.in_transaction:
            conn.rollback()

        conn.close()


@pytest.fixture
def member_record():

    return {
        "memberId": CORROBORATOR_ID,
        "userId": CORROBORATOR_USER_ID,
        "circleId": CIRCLE_ID,
        "status": "ACTIVE",
    }


@pytest.fixture
def member_lookup(member_record):

    return Mock(return_value=member_record)


@pytest.fixture
def actor_resolver(connection, member_lookup):

    return SigningActorResolver(
        connection=connection,
        member_lookup=member_lookup,
    )


# --------------------------------------------------
# 3. Evidence factory
# --------------------------------------------------

def make_evidence(
    decision="CONFIRMED",
    **payload_overrides,
):

    payload = {
        "version": 1,
        "requestId": REQUEST_ID,
        "requestHash": REQUEST_HASH,
        "requesterId": REQUESTER_ID,
        "expectedSenderId": EXPECTED_SENDER_ID,
        "deviceId": "device_mum_01",
        "decision": decision,
        "challengeId": CHALLENGE_ID,
        "challengeCommitment": CHALLENGE_COMMITMENT,
        "policyVersion": 1,
        "expiresAt": EXPIRES_AT,
        "signedAt": SIGNED_AT,
    }

    if decision == "CORROBORATED":

        payload.update({
            "corroboratorId": CORROBORATOR_ID,
            "deviceId": "device_dilini_01",
            "response": "SUPPORTS_REQUEST",
        })

    payload.update(payload_overrides)

    return SignedEvidence(
        signedPayload=payload,
        signature="a" * 128,
        receivedAt=RECEIVED_AT,
        acceptedAt=ACCEPTED_AT,
        policyDecisionId="policy_decision_test_01",
    )


def resolve_actor(
    resolver,
    evidence,
    circle_id=CIRCLE_ID,
    expected_sender_id=EXPECTED_SENDER_ID,
):

    return resolver.resolve(
        evidence=evidence,
        circle_id=circle_id,
        expected_sender_id=expected_sender_id,
    )


# --------------------------------------------------
# 4. Direct sender resolution
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision",
    [
        "CONFIRMED",
        "REJECTED",
    ],
)
def test_direct_sender_resolved(
    actor_resolver,
    member_lookup,
    decision,
):

    evidence = make_evidence(decision)

    result = resolve_actor(
        actor_resolver,
        evidence,
    )

    assert result == EXPECTED_SENDER_ID

    member_lookup.assert_not_called()


@pytest.mark.parametrize(
    "decision",
    [
        "CONFIRMED",
        "REJECTED",
        "CORROBORATED",
    ],
)
def test_expected_sender_mismatch_rejected(
    actor_resolver,
    member_lookup,
    decision,
):

    evidence = make_evidence(
        decision,
        expectedSenderId="another_user",
    )

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None

    member_lookup.assert_not_called()


@pytest.mark.parametrize(
    "decision",
    [
        "UNKNOWN",
        "confirmed",
        "rejected",
        "",
        None,
        123,
    ],
)
def test_unsupported_decision_rejected(
    actor_resolver,
    member_lookup,
    decision,
):

    evidence = make_evidence(decision)

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None

    member_lookup.assert_not_called()


# --------------------------------------------------
# 5. Corroborator resolution
# --------------------------------------------------

def test_corroborator_resolves_to_user_id(
    actor_resolver,
    member_lookup,
    connection,
):

    evidence = make_evidence("CORROBORATED")

    result = resolve_actor(
        actor_resolver,
        evidence,
    )

    assert result == CORROBORATOR_USER_ID
    assert result != CORROBORATOR_ID

    member_lookup.assert_called_once_with(
        CORROBORATOR_ID,
        connection=connection,
    )


@pytest.mark.parametrize(
    "member_id",
    [
        "",
        " ",
        "\t",
        "\n",
        None,
        123,
        True,
        [],
        {},
    ],
)
def test_invalid_corroborator_id_rejected(
    actor_resolver,
    member_lookup,
    member_id,
):

    evidence = make_evidence(
        "CORROBORATED",
        corroboratorId=member_id,
    )

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None

    member_lookup.assert_not_called()


def test_missing_corroborator_id_rejected(
    actor_resolver,
    member_lookup,
):

    evidence = make_evidence("CORROBORATED")

    evidence.signedPayload.pop("corroboratorId")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None

    member_lookup.assert_not_called()


@pytest.mark.parametrize(
    "record",
    [
        None,
        False,
        True,
        123,
        "dilini",
        [],
        {},
    ],
)
def test_invalid_membership_record_rejected(
    actor_resolver,
    member_lookup,
    record,
):

    member_lookup.return_value = record

    evidence = make_evidence("CORROBORATED")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None


def test_membership_id_mismatch_rejected(
    actor_resolver,
    member_record,
):

    member_record["memberId"] = "different_member"

    evidence = make_evidence("CORROBORATED")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None


def test_cross_circle_membership_rejected(
    actor_resolver,
    member_record,
):

    member_record["circleId"] = "another_circle"

    evidence = make_evidence("CORROBORATED")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None


@pytest.mark.parametrize(
    "user_id",
    [
        "",
        " ",
        "\t",
        "\n",
        None,
        123,
        True,
        [],
        {},
    ],
)
def test_invalid_membership_user_id_rejected(
    actor_resolver,
    member_record,
    user_id,
):

    member_record["userId"] = user_id

    evidence = make_evidence("CORROBORATED")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None


def test_expected_sender_cannot_be_corroborator(
    actor_resolver,
    member_record,
):

    member_record["userId"] = EXPECTED_SENDER_ID

    evidence = make_evidence("CORROBORATED")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None


def test_requester_cannot_be_corroborator(
    actor_resolver,
    member_record,
):

    member_record["userId"] = REQUESTER_ID

    evidence = make_evidence("CORROBORATED")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) is None


# --------------------------------------------------
# 6. Historical identity preservation
# --------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [
        "ACTIVE",
        "SUSPENDED",
        "REMOVED",
        "INACTIVE",
    ],
)
def test_current_membership_status_does_not_change_identity(
    actor_resolver,
    member_record,
    status,
):

    member_record["status"] = status

    evidence = make_evidence("CORROBORATED")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) == CORROBORATOR_USER_ID


# --------------------------------------------------
# 7. Transaction ownership
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision",
    [
        "CONFIRMED",
        "REJECTED",
        "CORROBORATED",
    ],
)
def test_active_snapshot_required(
    connection,
    actor_resolver,
    member_lookup,
    decision,
):

    connection.rollback()

    evidence = make_evidence(decision)

    with pytest.raises(
        RuntimeError,
        match="Active verification snapshot required",
    ):

        resolve_actor(
            actor_resolver,
            evidence,
        )

    member_lookup.assert_not_called()


def test_resolver_preserves_caller_transaction(
    connection,
    actor_resolver,
):

    connection.execute(
        "CREATE TABLE transaction_probe (value TEXT)"
    )

    connection.execute(
        "INSERT INTO transaction_probe VALUES (?)",
        ("pending",),
    )

    evidence = make_evidence("CORROBORATED")

    assert resolve_actor(
        actor_resolver,
        evidence,
    ) == CORROBORATOR_USER_ID

    assert connection.in_transaction is True

    result = connection.execute(
        "SELECT value FROM transaction_probe"
    ).fetchone()

    assert result == ("pending",)

    connection.rollback()

    table = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name = 'transaction_probe'
        """
    ).fetchone()

    assert table is None


def test_membership_lookup_failure_propagates(
    connection,
    actor_resolver,
    member_lookup,
):

    member_lookup.side_effect = sqlite3.OperationalError(
        "Membership lookup unavailable"
    )

    evidence = make_evidence("CORROBORATED")

    with pytest.raises(
        sqlite3.OperationalError,
        match="Membership lookup unavailable",
    ):

        resolve_actor(
            actor_resolver,
            evidence,
        )

    assert connection.in_transaction is True


# --------------------------------------------------
# 8. Signature verification fixtures
# --------------------------------------------------

@pytest.fixture
def device_ownership_check():
    return Mock(return_value=True)


@pytest.fixture
def public_key_lookup():
    return Mock(return_value="test_public_key")


@pytest.fixture
def signature_check():
    return Mock(return_value=True)


@pytest.fixture
def signature_adapter(
    connection,
    actor_resolver,
    device_ownership_check,
    public_key_lookup,
    signature_check,
):
    return IdentitySignatureVerifier(
        connection=connection,
        actor_resolver=actor_resolver,
        device_ownership_check=device_ownership_check,
        public_key_lookup=public_key_lookup,
        signature_verifier=signature_check,
    )


def verify_signature(
    adapter,
    evidence,
    circle_id=CIRCLE_ID,
    expected_sender_id=EXPECTED_SENDER_ID,
):
    return adapter.verify(
        evidence=evidence,
        circle_id=circle_id,
        expected_sender_id=expected_sender_id,
    )


# --------------------------------------------------
# 9. Valid signed payload contracts
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision",
    ["CONFIRMED", "REJECTED", "CORROBORATED"],
)
def test_evidence_factory_matches_payload_contract(decision):

    from request_management.app.services.receipt_consistency_service import (
        validate_signed_payload_contract,
    )

    assert validate_signed_payload_contract(
        make_evidence(decision)
    ) is True


# --------------------------------------------------
# 10. Successful signature verification
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision,actor_id,device_id",
    [
        (
            "CONFIRMED",
            EXPECTED_SENDER_ID,
            "device_mum_01",
        ),
        (
            "REJECTED",
            EXPECTED_SENDER_ID,
            "device_mum_01",
        ),
        (
            "CORROBORATED",
            CORROBORATOR_USER_ID,
            "device_dilini_01",
        ),
    ],
)
def test_valid_signature_verification(
    signature_adapter,
    connection,
    device_ownership_check,
    public_key_lookup,
    signature_check,
    decision,
    actor_id,
    device_id,
):
    evidence = make_evidence(decision)

    assert verify_signature(
        signature_adapter,
        evidence,
    ) is True

    device_ownership_check.assert_called_once_with(
        device_id,
        actor_id,
        connection=connection,
    )

    public_key_lookup.assert_called_once_with(
        device_id,
        connection=connection,
    )

    signature_check.assert_called_once_with(
        evidence.signedPayload,
        evidence.signature,
        "test_public_key",
    )


# --------------------------------------------------
# 11. Malformed signed payload rejection
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("version", "1"),
        ("version", True),
        ("version", 1.0),
        ("version", 2),
        ("requestId", "invalid"),
        ("requestHash", "A" * 64),
        ("requestHash", "a" * 63),
        ("requesterId", ""),
        ("requesterId", EXPECTED_SENDER_ID),
        ("expectedSenderId", ""),
        ("deviceId", ""),
        ("deviceId", " "),
        ("deviceId", None),
        ("decision", "APPROVED"),
        ("challengeId", "invalid"),
        ("challengeCommitment", "invalid"),
        ("policyVersion", True),
        ("policyVersion", 0),
        ("policyVersion", -1),
        ("signedAt", "invalid"),
        ("expiresAt", None),
    ],
)
def test_malformed_payload_rejected_before_dependencies(
    signature_adapter,
    member_lookup,
    device_ownership_check,
    public_key_lookup,
    signature_check,
    field,
    value,
):
    evidence = make_evidence(
        **{field: value}
    )

    assert verify_signature(
        signature_adapter,
        evidence,
    ) is False

    member_lookup.assert_not_called()
    device_ownership_check.assert_not_called()
    public_key_lookup.assert_not_called()
    signature_check.assert_not_called()


@pytest.mark.parametrize(
    "field",
    [
        "version",
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "deviceId",
        "decision",
        "challengeId",
        "challengeCommitment",
        "policyVersion",
        "expiresAt",
        "signedAt",
    ],
)
def test_missing_payload_field_rejected(
    signature_adapter,
    device_ownership_check,
    public_key_lookup,
    signature_check,
    field,
):
    evidence = make_evidence()

    evidence.signedPayload.pop(field)

    assert verify_signature(
        signature_adapter,
        evidence,
    ) is False

    device_ownership_check.assert_not_called()
    public_key_lookup.assert_not_called()
    signature_check.assert_not_called()


@pytest.mark.parametrize(
    "field",
    [
        "unexpectedField",
        "submittedAt",
        "response",
        "corroboratorId",
    ],
)
def test_unexpected_payload_field_rejected(
    signature_adapter,
    device_ownership_check,
    field,
):
    evidence = make_evidence(
        **{field: "unexpected"}
    )

    assert verify_signature(
        signature_adapter,
        evidence,
    ) is False

    device_ownership_check.assert_not_called()


# --------------------------------------------------
# 12. Authoritative actor binding
# --------------------------------------------------

def test_signature_expected_sender_mismatch(
    signature_adapter,
    device_ownership_check,
    public_key_lookup,
    signature_check,
):
    evidence = make_evidence(
        expectedSenderId="another_sender"
    )

    assert verify_signature(
        signature_adapter,
        evidence,
    ) is False

    device_ownership_check.assert_not_called()
    public_key_lookup.assert_not_called()
    signature_check.assert_not_called()


def test_signature_cross_circle_corroborator_rejected(
    signature_adapter,
    member_record,
    device_ownership_check,
    public_key_lookup,
    signature_check,
):
    member_record["circleId"] = "another_circle"

    evidence = make_evidence("CORROBORATED")

    assert verify_signature(
        signature_adapter,
        evidence,
    ) is False

    device_ownership_check.assert_not_called()
    public_key_lookup.assert_not_called()
    signature_check.assert_not_called()


def test_signature_unknown_corroborator_rejected(
    signature_adapter,
    member_lookup,
    device_ownership_check,
    public_key_lookup,
    signature_check,
):
    member_lookup.return_value = None

    evidence = make_evidence("CORROBORATED")

    assert verify_signature(
        signature_adapter,
        evidence,
    ) is False

    device_ownership_check.assert_not_called()
    public_key_lookup.assert_not_called()
    signature_check.assert_not_called()


# --------------------------------------------------
# 13. Device ownership verification
# --------------------------------------------------

@pytest.mark.parametrize(
    "ownership_result,expected",
    [
        (False, False),
        (None, None),
        (1, None),
        (0, None),
        ("true", None),
        ("false", None),
        ([], None),
        ({}, None),
    ],
)
def test_device_ownership_failure_stops_verification(
    signature_adapter,
    device_ownership_check,
    public_key_lookup,
    signature_check,
    ownership_result,
    expected,
):
    device_ownership_check.return_value = ownership_result

    assert verify_signature(
        signature_adapter,
        make_evidence(),
    ) is expected

    device_ownership_check.assert_called_once()
    public_key_lookup.assert_not_called()
    signature_check.assert_not_called()


# --------------------------------------------------
# 14. Public key availability
# --------------------------------------------------

def test_missing_public_key_returns_unavailable(
    signature_adapter,
    public_key_lookup,
    signature_check,
):
    public_key_lookup.return_value = None

    assert verify_signature(
        signature_adapter,
        make_evidence(),
    ) is None

    public_key_lookup.assert_called_once()
    signature_check.assert_not_called()


# --------------------------------------------------
# 15. Signature verification result normalisation
# --------------------------------------------------

@pytest.mark.parametrize(
    "signature_result,expected",
    [
        (True, True),
        (False, False),
        (None, None),
        (1, None),
        (0, None),
        ("true", None),
        ("false", None),
        ([], None),
        ({}, None),
    ],
)
def test_signature_result_normalisation(
    signature_adapter,
    signature_check,
    signature_result,
    expected,
):
    signature_check.return_value = signature_result

    assert verify_signature(
        signature_adapter,
        make_evidence(),
    ) is expected

    signature_check.assert_called_once()


# --------------------------------------------------
# 16. Verification order
# --------------------------------------------------

def test_signature_dependencies_called_in_correct_order(
    signature_adapter,
    device_ownership_check,
    public_key_lookup,
    signature_check,
):
    parent = Mock()

    parent.attach_mock(
        device_ownership_check,
        "ownership",
    )

    parent.attach_mock(
        public_key_lookup,
        "public_key",
    )

    parent.attach_mock(
        signature_check,
        "signature",
    )

    assert verify_signature(
        signature_adapter,
        make_evidence(),
    ) is True

    assert [
        item[0]
        for item in parent.mock_calls
    ] == [
        "ownership",
        "public_key",
        "signature",
    ]


# --------------------------------------------------
# 17. Evidence preservation
# --------------------------------------------------

def test_signature_verification_preserves_evidence(
    signature_adapter,
):
    evidence = make_evidence("CORROBORATED")

    original = evidence.model_copy(deep=True)

    assert verify_signature(
        signature_adapter,
        evidence,
    ) is True

    assert evidence.model_dump() == original.model_dump()


# --------------------------------------------------
# 18. Transaction ownership
# --------------------------------------------------

def test_signature_requires_active_snapshot(
    connection,
    signature_adapter,
    device_ownership_check,
    public_key_lookup,
    signature_check,
):
    connection.rollback()

    with pytest.raises(
        RuntimeError,
        match="Active verification snapshot required",
    ):
        verify_signature(
            signature_adapter,
            make_evidence(),
        )

    device_ownership_check.assert_not_called()
    public_key_lookup.assert_not_called()
    signature_check.assert_not_called()


def test_signature_preserves_caller_transaction(
    connection,
    signature_adapter,
):
    connection.execute(
        "CREATE TABLE signature_probe (value TEXT)"
    )

    connection.execute(
        "INSERT INTO signature_probe VALUES (?)",
        ("pending",),
    )

    assert verify_signature(
        signature_adapter,
        make_evidence(),
    ) is True

    assert connection.in_transaction is True

    assert connection.execute(
        "SELECT value FROM signature_probe"
    ).fetchone() == ("pending",)

    connection.rollback()

    assert connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name = 'signature_probe'
        """
    ).fetchone() is None


# --------------------------------------------------
# 19. Dependency failure propagation
# --------------------------------------------------

@pytest.mark.parametrize(
    "dependency_name",
    [
        "ownership",
        "public_key",
        "signature",
    ],
)
def test_signature_dependency_failure_propagates(
    connection,
    signature_adapter,
    device_ownership_check,
    public_key_lookup,
    signature_check,
    dependency_name,
):
    dependencies = {
        "ownership": device_ownership_check,
        "public_key": public_key_lookup,
        "signature": signature_check,
    }

    dependencies[dependency_name].side_effect = (
        RuntimeError("Dependency unavailable")
    )

    with pytest.raises(
        RuntimeError,
        match="Dependency unavailable",
    ):
        verify_signature(
            signature_adapter,
            make_evidence(),
        )

    assert connection.in_transaction is True

    if dependency_name == "ownership":
        public_key_lookup.assert_not_called()
        signature_check.assert_not_called()

    elif dependency_name == "public_key":
        signature_check.assert_not_called()

# --------------------------------------------------
# 20. Device trust verification fixtures
# --------------------------------------------------

@pytest.fixture
def historical_trust_check():
    return Mock(return_value=True)


@pytest.fixture
def current_trust_check():
    return Mock(return_value=True)


@pytest.fixture
def trust_adapter(
    connection,
    historical_trust_check,
    current_trust_check,
):
    return IdentityDeviceTrustVerifier(
        connection=connection,
        historical_trust_check=historical_trust_check,
        current_trust_check=current_trust_check,
    )


# --------------------------------------------------
# 21. Historical device trust
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision,device_id",
    [
        ("CONFIRMED", "device_mum_01"),
        ("REJECTED", "device_mum_01"),
        ("CORROBORATED", "device_dilini_01"),
    ],
)
def test_historical_trust_uses_signed_timestamp(
    connection,
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    decision,
    device_id,
):
    evidence = make_evidence(decision)

    assert trust_adapter.verify_historical(
        evidence=evidence,
    ) is True

    historical_trust_check.assert_called_once_with(
        device_id,
        SIGNED_AT,
        connection=connection,
    )

    current_trust_check.assert_not_called()


# --------------------------------------------------
# 22. Current device trust
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision,device_id",
    [
        ("CONFIRMED", "device_mum_01"),
        ("REJECTED", "device_mum_01"),
        ("CORROBORATED", "device_dilini_01"),
    ],
)
def test_current_trust_uses_authoritative_device(
    connection,
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    decision,
    device_id,
):
    evidence = make_evidence(decision)

    assert trust_adapter.verify_current(
        evidence=evidence,
    ) is True

    current_trust_check.assert_called_once_with(
        device_id,
        connection=connection,
    )

    historical_trust_check.assert_not_called()


# --------------------------------------------------
# 23. Independent historical and current trust
# --------------------------------------------------

@pytest.mark.parametrize(
    "historical_result",
    [True, False, None],
)
@pytest.mark.parametrize(
    "current_result",
    [True, False, None],
)
def test_historical_and_current_trust_independent(
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    historical_result,
    current_result,
):
    historical_trust_check.return_value = (
        historical_result
    )

    current_trust_check.return_value = (
        current_result
    )

    evidence = make_evidence()

    assert trust_adapter.verify_historical(
        evidence=evidence,
    ) is historical_result

    assert trust_adapter.verify_current(
        evidence=evidence,
    ) is current_result

    historical_trust_check.assert_called_once()
    current_trust_check.assert_called_once()


def test_later_compromise_preserves_historical_trust(
    trust_adapter,
    historical_trust_check,
    current_trust_check,
):
    evidence = make_evidence()

    historical_trust_check.return_value = True
    current_trust_check.return_value = True

    assert trust_adapter.verify_historical(
        evidence=evidence,
    ) is True

    assert trust_adapter.verify_current(
        evidence=evidence,
    ) is True

    # Simulate a later device compromise.
    current_trust_check.return_value = False

    assert trust_adapter.verify_current(
        evidence=evidence,
    ) is False

    assert trust_adapter.verify_historical(
        evidence=evidence,
    ) is True


# --------------------------------------------------
# 24. Trust result normalisation
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "verify_historical",
        "verify_current",
    ],
)
@pytest.mark.parametrize(
    "dependency_result,expected",
    [
        (True, True),
        (False, False),
        (None, None),
        (1, None),
        (0, None),
        ("true", None),
        ("false", None),
        ("", None),
        ([], None),
        ({}, None),
    ],
)
def test_trust_result_normalisation(
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    method_name,
    dependency_result,
    expected,
):
    historical_trust_check.return_value = (
        dependency_result
    )

    current_trust_check.return_value = (
        dependency_result
    )

    method = getattr(
        trust_adapter,
        method_name,
    )

    assert method(
        evidence=make_evidence(),
    ) is expected

    if method_name == "verify_historical":
        historical_trust_check.assert_called_once()
        current_trust_check.assert_not_called()

    else:
        current_trust_check.assert_called_once()
        historical_trust_check.assert_not_called()


# --------------------------------------------------
# 25. Malformed payload rejection
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "verify_historical",
        "verify_current",
    ],
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("version", "1"),
        ("version", True),
        ("version", 2),
        ("requestId", "invalid"),
        ("requestHash", "invalid"),
        ("requesterId", ""),
        ("expectedSenderId", ""),
        ("deviceId", ""),
        ("deviceId", " "),
        ("deviceId", None),
        ("deviceId", 123),
        ("deviceId", True),
        ("decision", "APPROVED"),
        ("challengeId", "invalid"),
        ("challengeCommitment", "invalid"),
        ("policyVersion", 0),
        ("signedAt", ""),
        ("signedAt", None),
        ("signedAt", "invalid"),
        ("signedAt", "2026-02-30T10:01:00Z"),
        ("signedAt", "2026-11-27T10:01:00+00:00"),
        ("expiresAt", None),
    ],
)
def test_trust_rejects_malformed_payload(
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    method_name,
    field,
    value,
):
    evidence = make_evidence(
        **{field: value}
    )

    method = getattr(
        trust_adapter,
        method_name,
    )

    assert method(
        evidence=evidence,
    ) is False

    historical_trust_check.assert_not_called()
    current_trust_check.assert_not_called()


# --------------------------------------------------
# 26. Missing payload fields
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "verify_historical",
        "verify_current",
    ],
)
@pytest.mark.parametrize(
    "field",
    [
        "version",
        "requestId",
        "requestHash",
        "requesterId",
        "expectedSenderId",
        "deviceId",
        "decision",
        "challengeId",
        "challengeCommitment",
        "policyVersion",
        "expiresAt",
        "signedAt",
    ],
)
def test_trust_rejects_missing_payload_field(
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    method_name,
    field,
):
    evidence = make_evidence()

    evidence.signedPayload.pop(field)

    method = getattr(
        trust_adapter,
        method_name,
    )

    assert method(
        evidence=evidence,
    ) is False

    historical_trust_check.assert_not_called()
    current_trust_check.assert_not_called()


# --------------------------------------------------
# 27. Corroboration payload validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "verify_historical",
        "verify_current",
    ],
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("corroboratorId", ""),
        ("corroboratorId", None),
        ("corroboratorId", 123),
        ("response", "APPROVED"),
        ("response", None),
    ],
)
def test_trust_rejects_malformed_corroboration(
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    method_name,
    field,
    value,
):
    evidence = make_evidence(
        "CORROBORATED",
        **{field: value},
    )

    method = getattr(
        trust_adapter,
        method_name,
    )

    assert method(
        evidence=evidence,
    ) is False

    historical_trust_check.assert_not_called()
    current_trust_check.assert_not_called()


# --------------------------------------------------
# 28. Historical timestamp integrity
# --------------------------------------------------

@pytest.mark.parametrize(
    "signed_at",
    [
        "2026-11-27T10:00:00Z",
        "2026-11-27T10:01:00Z",
        "2026-11-27T10:01:01Z",
    ],
)
def test_historical_trust_preserves_exact_signed_at(
    connection,
    trust_adapter,
    historical_trust_check,
    signed_at,
):
    evidence = make_evidence(
        signedAt=signed_at,
    )

    assert trust_adapter.verify_historical(
        evidence=evidence,
    ) is True

    historical_trust_check.assert_called_once_with(
        "device_mum_01",
        signed_at,
        connection=connection,
    )


# --------------------------------------------------
# 29. Evidence preservation
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "verify_historical",
        "verify_current",
    ],
)
def test_trust_verification_preserves_evidence(
    trust_adapter,
    method_name,
):
    evidence = make_evidence("CORROBORATED")

    original = evidence.model_copy(deep=True)

    method = getattr(
        trust_adapter,
        method_name,
    )

    assert method(
        evidence=evidence,
    ) is True

    assert (
        evidence.model_dump()
        == original.model_dump()
    )


# --------------------------------------------------
# 30. Active transaction requirement
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "verify_historical",
        "verify_current",
    ],
)
def test_trust_requires_active_snapshot(
    connection,
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    method_name,
):
    connection.rollback()

    method = getattr(
        trust_adapter,
        method_name,
    )

    with pytest.raises(
        RuntimeError,
        match="Active verification snapshot required",
    ):
        method(
            evidence=make_evidence(),
        )

    historical_trust_check.assert_not_called()
    current_trust_check.assert_not_called()


# --------------------------------------------------
# 31. Caller-owned transaction preservation
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "verify_historical",
        "verify_current",
    ],
)
def test_trust_preserves_caller_transaction(
    connection,
    trust_adapter,
    method_name,
):
    connection.execute(
        "CREATE TABLE trust_probe (value TEXT)"
    )

    connection.execute(
        "INSERT INTO trust_probe VALUES (?)",
        ("pending",),
    )

    method = getattr(
        trust_adapter,
        method_name,
    )

    assert method(
        evidence=make_evidence(),
    ) is True

    assert connection.in_transaction is True

    assert connection.execute(
        "SELECT value FROM trust_probe"
    ).fetchone() == ("pending",)

    connection.rollback()

    assert connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name = 'trust_probe'
        """
    ).fetchone() is None


# --------------------------------------------------
# 32. Dependency failure propagation
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "verify_historical",
        "verify_current",
    ],
)
@pytest.mark.parametrize(
    "error_type",
    [
        RuntimeError,
        sqlite3.OperationalError,
        OSError,
    ],
)
def test_trust_dependency_failure_propagates(
    connection,
    trust_adapter,
    historical_trust_check,
    current_trust_check,
    method_name,
    error_type,
):
    if method_name == "verify_historical":

        historical_trust_check.side_effect = (
            error_type("Trust dependency unavailable")
        )

    else:

        current_trust_check.side_effect = (
            error_type("Trust dependency unavailable")
        )

    method = getattr(
        trust_adapter,
        method_name,
    )

    with pytest.raises(
        error_type,
        match="Trust dependency unavailable",
    ):
        method(
            evidence=make_evidence(),
        )

    assert connection.in_transaction is True

    if method_name == "verify_historical":
        current_trust_check.assert_not_called()

    else:
        historical_trust_check.assert_not_called()


# --------------------------------------------------
# 33. Failure isolation between trust checks
# --------------------------------------------------

def test_historical_failure_does_not_prevent_current_check(
    trust_adapter,
    historical_trust_check,
    current_trust_check,
):
    historical_trust_check.side_effect = (
        RuntimeError("Historical trust unavailable")
    )

    current_trust_check.return_value = True

    evidence = make_evidence()

    with pytest.raises(
        RuntimeError,
        match="Historical trust unavailable",
    ):
        trust_adapter.verify_historical(
            evidence=evidence,
        )

    assert trust_adapter.verify_current(
        evidence=evidence,
    ) is True


def test_current_failure_does_not_prevent_historical_check(
    trust_adapter,
    historical_trust_check,
    current_trust_check,
):
    current_trust_check.side_effect = (
        RuntimeError("Current trust unavailable")
    )

    historical_trust_check.return_value = True

    evidence = make_evidence()

    with pytest.raises(
        RuntimeError,
        match="Current trust unavailable",
    ):
        trust_adapter.verify_current(
            evidence=evidence,
        )

    assert trust_adapter.verify_historical(
        evidence=evidence,
    ) is True
