
"""Database-backed integration tests for DeepProof corroboration.

Real dependencies:
- SQLite database and transactions
- Device registry and persistent signing keys
- Circle membership and membership history
- Corroboration service and storage

Controlled dependencies:
- Person 2 authoritative request lifecycle
- Person 5 Midnight policy verification
"""

from datetime import datetime, timedelta, timezone

import pytest

from app import database, clock, seed
from app import device_registry
from app import membership_service
from app import corroboration_service
from decisions.decision_store import initialise_store

from app.corroboration_store import (
    initialize_corroboration_storage,
    get_verified_corroborations,
)


# ---------------------------------------------------------
# Integration test constants
# ---------------------------------------------------------

BASE_TIME = datetime(
    2026, 11, 26, 12, 0, 0,
    tzinfo=timezone.utc,
)

REQUEST_ID = "req_550e8400-e29b-41d4-a716-446655440000"

CHALLENGE_ID = "ch_550e8400-e29b-41d4-a716-446655440002"

CIRCLE_ID = "circle_perera"

REQUESTER_ID = "alex"
EXPECTED_SENDER_ID = "mum"

CORROBORATOR_ID = "dilini"
CORROBORATOR_MEMBER_ID = "member_perera_dilini"
CORROBORATOR_DEVICE_ID = "device_dilini_01"

SECOND_CORROBORATOR_ID = "kamal"
SECOND_CORROBORATOR_MEMBER_ID = "member_perera_kamal"
SECOND_CORROBORATOR_DEVICE_ID = "device_kamal_01"

POLICY_VERSION = 1


# ---------------------------------------------------------
# Isolated integration database
# ---------------------------------------------------------

@pytest.fixture
def integration_db(tmp_path, monkeypatch):
    """Provision real services in an isolated SQLite database."""

    test_db = tmp_path / "corroboration-integration.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        test_db,
    )

    # Deterministic clock shared by the real services.
    current_time = {"value": BASE_TIME}

    def controlled_now():
        return current_time["value"]

    monkeypatch.setattr(clock, "now", controlled_now)
    monkeypatch.setattr(seed, "now", controlled_now)

    monkeypatch.setattr(
        corroboration_service,
        "now",
        controlled_now,
    )

    # Provision real users, devices and persistent keys.
    device_registry.provision_demo_devices()

    # Provision real circle memberships and history.
    membership_service.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True,
    )

    # Minimal Person 2 request dependency.
    # This is test-only and does not replace P2's schema.
    with database.transaction() as connection:
        connection.execute("""
            CREATE TABLE requests (
                requestId TEXT PRIMARY KEY NOT NULL
            )
        """)

        connection.execute(
            "INSERT INTO requests (requestId) VALUES (?)",
            (REQUEST_ID,),
        )

    # Initialize the real Person 3 decision store
    # in the same isolated integration database.
    initialise_store(str(test_db))

    # Initialize real corroboration persistence.
    initialize_corroboration_storage()

    # Move beyond initial provisioning time.
    current_time["value"] = (
        BASE_TIME + timedelta(minutes=5)
    )

    return {
        "database_path": test_db,
        "current_time": current_time,
    }


# ---------------------------------------------------------
# Integration environment validation
# ---------------------------------------------------------

def test_integration_database_isolated(integration_db):
    assert database.DATABASE_PATH == (
        integration_db["database_path"]
    )

    assert database.DATABASE_PATH.exists()

    assert database.DATABASE_PATH.name == (
        "corroboration-integration.db"
    )


def test_integration_membership_provisioned(integration_db):
    member = membership_service.get_circle_member(
        circle_id=CIRCLE_ID,
        user_id=CORROBORATOR_ID,
    )

    assert member is not None

    assert member["memberId"] == CORROBORATOR_MEMBER_ID
    assert member["status"] == "ACTIVE"

    assert "CORROBORATOR" in member["roles"]

    assert (
        "CORROBORATE_REQUEST"
        in member["permissions"]
    )


def test_integration_device_provisioned(integration_db):
    with database.transaction() as connection:

        assert device_registry.device_belongs_to_user(
            device_id=CORROBORATOR_DEVICE_ID,
            user_id=CORROBORATOR_ID,
            connection=connection,
        )

        assert device_registry.is_device_trusted_now(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        )

        public_key = device_registry.get_device_public_key(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        )

        assert public_key is not None


def test_integration_history_provisioned(integration_db):
    checked_at = integration_db["current_time"]["value"]

    with database.transaction() as connection:

        assert device_registry.is_device_trusted_at(
            device_id=CORROBORATOR_DEVICE_ID,
            checked_at=checked_at,
            connection=connection,
        )

        member = membership_service.get_membership_at(
            circle_id=CIRCLE_ID,
            user_id=CORROBORATOR_ID,
            checked_at=checked_at,
            connection=connection,
        )

        assert member["memberId"] == CORROBORATOR_MEMBER_ID
        assert member["status"] == "ACTIVE"
        assert "CORROBORATOR" in member["roles"]

        assert (
            "CORROBORATE_REQUEST"
            in member["permissions"]
        )


def test_integration_storage_initialized(integration_db):
    assert get_verified_corroborations(REQUEST_ID) == []


# ---------------------------------------------------------
# Corroborator eligibility and exclusion integration tests
# ---------------------------------------------------------

def make_request_context():
    """Construct controlled authoritative request context."""

    return {
        "requestId": REQUEST_ID,
        "requestHash": "a" * 64,
        "circleId": CIRCLE_ID,
        "requesterId": REQUESTER_ID,
        "expectedSenderId": EXPECTED_SENDER_ID,
        "policyVersion": POLICY_VERSION,
    }


def check_eligibility(
    connection,
    user_id=CORROBORATOR_ID,
    device_id=CORROBORATOR_DEVICE_ID,
    request_context=None,
):
    """Call the real eligibility service."""

    if request_context is None:
        request_context = make_request_context()

    return corroboration_service.require_eligible_corroborator(
        request_context=request_context,
        authenticated_user_id=user_id,
        authenticated_device_id=device_id,
        connection=connection,
    )


@pytest.mark.parametrize(
    "user_id,device_id,member_id",
    [
        (
            CORROBORATOR_ID,
            CORROBORATOR_DEVICE_ID,
            CORROBORATOR_MEMBER_ID,
        ),
        (
            SECOND_CORROBORATOR_ID,
            SECOND_CORROBORATOR_DEVICE_ID,
            SECOND_CORROBORATOR_MEMBER_ID,
        ),
    ],
)
def test_real_eligible_corroborators(
    integration_db,
    user_id,
    device_id,
    member_id,
):
    with database.transaction() as connection:

        member = check_eligibility(
            connection,
            user_id=user_id,
            device_id=device_id,
        )

        assert member["memberId"] == member_id
        assert member["userId"] == user_id
        assert member["status"] == "ACTIVE"

        assert "CORROBORATOR" in member["roles"]

        assert (
            "CORROBORATE_REQUEST"
            in member["permissions"]
        )


@pytest.mark.parametrize(
    "user_id,device_id",
    [
        ("alex", "device_alex_01"),
        ("mum", "device_mum_01"),
    ],
)
def test_real_request_participants_excluded(
    integration_db,
    user_id,
    device_id,
):
    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            check_eligibility(
                connection,
                user_id=user_id,
                device_id=device_id,
            )

        assert exc.value.code == "ACCESS_DENIED"


def test_real_non_member_rejected(integration_db):
    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            check_eligibility(
                connection,
                user_id="unknown_user",
                device_id="unknown_device",
            )

        assert exc.value.code == "NOT_A_MEMBER"


def test_real_suspended_member_rejected(integration_db):

    membership_service.update_demo_membership(
        CORROBORATOR_MEMBER_ID,
        status="SUSPENDED",
        roles=["MEMBER", "CORROBORATOR"],
        permissions=["CORROBORATE_REQUEST"],
        reason="Integration test suspension",
    )

    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            check_eligibility(connection)

        assert exc.value.code == "MEMBER_NOT_ACTIVE"


def test_real_missing_corroborator_role_rejected(
    integration_db,
):
    membership_service.update_demo_membership(
        CORROBORATOR_MEMBER_ID,
        status="ACTIVE",
        roles=["MEMBER"],
        permissions=[],
        reason="Integration test role removal",
    )

    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            check_eligibility(connection)

        assert exc.value.code == "ACCESS_DENIED"


def test_real_missing_permission_rejected(integration_db):

    membership_service.update_demo_membership(
        CORROBORATOR_MEMBER_ID,
        status="ACTIVE",
        roles=["MEMBER", "CORROBORATOR"],
        permissions=[],
        reason="Integration test permission removal",
    )

    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            check_eligibility(connection)

        assert exc.value.code == (
            "ACCESS_DENIED"
        )


# ---------------------------------------------------------
# Device ownership and current trust integration tests
# ---------------------------------------------------------

def test_real_owned_trusted_device_allowed(integration_db):
    with database.transaction() as connection:

        member = check_eligibility(
            connection,
            user_id=CORROBORATOR_ID,
            device_id=CORROBORATOR_DEVICE_ID,
        )

        assert member["memberId"] == CORROBORATOR_MEMBER_ID

        assert device_registry.device_belongs_to_user(
            device_id=CORROBORATOR_DEVICE_ID,
            user_id=CORROBORATOR_ID,
            connection=connection,
        )

        assert device_registry.is_device_trusted_now(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        )


@pytest.mark.parametrize(
    "user_id,device_id",
    [
        (
            CORROBORATOR_ID,
            SECOND_CORROBORATOR_DEVICE_ID,
        ),
        (
            SECOND_CORROBORATOR_ID,
            CORROBORATOR_DEVICE_ID,
        ),
        (
            CORROBORATOR_ID,
            "unknown_device",
        ),
    ],
)
def test_real_device_ownership_mismatch(
    integration_db,
    user_id,
    device_id,
):
    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            check_eligibility(
                connection,
                user_id=user_id,
                device_id=device_id,
            )

        assert exc.value.code == (
            "ACCESS_DENIED"
        )


def test_real_compromised_device_rejected(integration_db):

    # Compromise the device through the real registry.
    device_registry.mark_device_compromised(
        CORROBORATOR_DEVICE_ID,
        CORROBORATOR_ID,
    )

    with database.transaction() as connection:

        # Ownership remains valid.
        assert device_registry.device_belongs_to_user(
            device_id=CORROBORATOR_DEVICE_ID,
            user_id=CORROBORATOR_ID,
            connection=connection,
        )

        # Current trust must no longer be valid.
        assert not device_registry.is_device_trusted_now(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        )

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            check_eligibility(connection)

        assert exc.value.code == "DEVICE_NOT_TRUSTED"


@pytest.mark.parametrize(
    "user_id,device_id",
    [
        ("", CORROBORATOR_DEVICE_ID),
        (CORROBORATOR_ID, ""),
    ],
)
def test_real_missing_authentication_rejected(
    integration_db,
    user_id,
    device_id,
):
    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            check_eligibility(
                connection,
                user_id=user_id,
                device_id=device_id,
            )

        assert exc.value.code == (
            "UNAUTHENTICATED"
        )


# ---------------------------------------------------------
# Persistent signing and cryptographic verification
# ---------------------------------------------------------

def make_challenge_context():
    """Construct controlled authoritative challenge context."""

    return {
        "requestId": REQUEST_ID,
        "requestHash": "a" * 64,
        "requesterId": REQUESTER_ID,
        "expectedSenderId": EXPECTED_SENDER_ID,
        "challengeId": CHALLENGE_ID,
        "challengeCommitment": "b" * 64,
        "expiresAt": clock.format_timestamp(
            BASE_TIME + timedelta(minutes=10)
        ),
    }


def make_lifecycle_provider(integration_db):
    """Controlled Person 2 lifecycle dependency."""

    def lifecycle_provider(*, request_id, connection):

        assert connection.in_transaction
        assert request_id == REQUEST_ID

        current_time = integration_db["current_time"]["value"]

        unlock_time = BASE_TIME + timedelta(minutes=4)
        expiry_time = BASE_TIME + timedelta(minutes=10)

        return {
            "requestId": request_id,
            "requestStatus": "delivered",
            "challengeState": "issued",
            "serverTime": clock.format_timestamp(current_time),
            "expiresAt": clock.format_timestamp(expiry_time),
            "corroborationAvailableAt":
                clock.format_timestamp(unlock_time),
            "corroborationAvailable":
                unlock_time <= current_time < expiry_time,
            "earlyCorroborationRequestedAt": None,
            "policyVersion": POLICY_VERSION,
        }

    return lifecycle_provider


def sign_real_corroboration(
    integration_db,
    connection,
    response="SUPPORTS_REQUEST",
    user_id=CORROBORATOR_ID,
    device_id=CORROBORATOR_DEVICE_ID,
):
    """Sign using the real corroboration and device services."""

    return corroboration_service.sign_validated_corroboration(
        request_context=make_request_context(),
        challenge_context=make_challenge_context(),
        authenticated_user_id=user_id,
        authenticated_device_id=device_id,
        response=response,
        lifecycle_provider=make_lifecycle_provider(
            integration_db
        ),
        connection=connection,
    )


def verify_real_corroboration(
    integration_db,
    connection,
    evidence,
    user_id=CORROBORATOR_ID,
    device_id=CORROBORATOR_DEVICE_ID,
    received_at=None,
):
    """Verify using real registered identity and public keys."""

    if received_at is None:
        received_at = clock.format_timestamp(
            integration_db["current_time"]["value"]
        )

    return corroboration_service.verify_corroboration_submission(
        signed_payload=evidence["signedPayload"],
        signature=evidence["signature"],
        request_context=make_request_context(),
        challenge_context=make_challenge_context(),
        authenticated_user_id=user_id,
        authenticated_device_id=device_id,
        received_at=received_at,
        lifecycle_provider=make_lifecycle_provider(
            integration_db
        ),
        connection=connection,
    )


@pytest.mark.parametrize(
    "response",
    [
        "SUPPORTS_REQUEST",
        "RAISES_CONCERN",
    ],
)
def test_real_corroboration_sign_and_verify(
    integration_db,
    response,
):
    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
            response=response,
        )

        payload = evidence["signedPayload"]

        assert payload["requestId"] == REQUEST_ID
        assert payload["challengeId"] == CHALLENGE_ID
        assert payload["corroboratorId"] == (
            CORROBORATOR_MEMBER_ID
        )
        assert payload["deviceId"] == (
            CORROBORATOR_DEVICE_ID
        )
        assert payload["decision"] == "CORROBORATED"
        assert payload["response"] == response

        result = verify_real_corroboration(
            integration_db,
            connection,
            evidence,
        )

        assert result["verified"] is True

        assert result["corroboratorMemberId"] == (
            CORROBORATOR_MEMBER_ID
        )

        assert result["signedPayload"] == payload

        assert result["signature"] == evidence["signature"]


def test_real_registered_public_key_verifies(integration_db):
    from shared.signatures import verify_signature

    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

        public_key = device_registry.get_device_public_key(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        )

        assert public_key is not None

        assert verify_signature(
            payload=evidence["signedPayload"],
            signature_b64=evidence["signature"],
            public_key=public_key,
        )


def test_real_wrong_public_key_rejected(integration_db):
    from shared.signatures import verify_signature

    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

        wrong_key = device_registry.get_device_public_key(
            device_id=SECOND_CORROBORATOR_DEVICE_ID,
            connection=connection,
        )

        assert wrong_key is not None

        assert not verify_signature(
            payload=evidence["signedPayload"],
            signature_b64=evidence["signature"],
            public_key=wrong_key,
        )


def test_real_tampered_response_rejected(integration_db):
    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

        evidence["signedPayload"]["response"] = (
            "RAISES_CONCERN"
        )

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            verify_real_corroboration(
                integration_db,
                connection,
                evidence,
            )

        assert exc.value.code == "INVALID_SIGNATURE"


def test_real_missing_public_key_rejected(integration_db):
    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

        # Simulate missing registered key in the test database.
        connection.execute(
            """
            UPDATE devices
            SET public_key = NULL
            WHERE id = ?
            """,
            (CORROBORATOR_DEVICE_ID,),
        )

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            verify_real_corroboration(
                integration_db,
                connection,
                evidence,
            )

        assert exc.value.code == (
            "DEVICE_PUBLIC_KEY_UNAVAILABLE"
        )


def test_real_persistent_signing_across_connections(
    integration_db,
):
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        PublicFormat,
    )

    with database.transaction() as connection:

        first = sign_real_corroboration(
            integration_db,
            connection,
        )

        first_key = device_registry.get_device_public_key(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        ).public_bytes(
            Encoding.Raw,
            PublicFormat.Raw,
        )

    # Open a separate database transaction.
    with database.transaction() as connection:

        second = sign_real_corroboration(
            integration_db,
            connection,
        )

        second_key = device_registry.get_device_public_key(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        ).public_bytes(
            Encoding.Raw,
            PublicFormat.Raw,
        )

        assert first_key == second_key

        assert first["signedPayload"] == second["signedPayload"]

        assert first["signature"] == second["signature"]

        result = verify_real_corroboration(
            integration_db,
            connection,
            first,
        )

        assert result["verified"] is True


def test_real_verification_does_not_accept_evidence(
    integration_db,
):
    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

        result = verify_real_corroboration(
            integration_db,
            connection,
            evidence,
        )

        assert result["verified"] is True

        assert get_verified_corroborations(
            REQUEST_ID,
            connection=connection,
        ) == []

    # Verification alone must not persist accepted evidence.
    assert get_verified_corroborations(REQUEST_ID) == []



# ---------------------------------------------------------
# Malformed registered public-key integration tests
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "invalid_public_key",
    [
        pytest.param(
            "!!!invalid-base64!!!",
            id="invalid-base64",
        ),
        pytest.param(
            "YWJj",
            id="invalid-ed25519-key-length",
        ),
        pytest.param(
            "",
            id="empty-public-key",
        ),
    ],
)
def test_real_malformed_public_key_rejected(
    integration_db,
    invalid_public_key,
):
    with database.transaction() as connection:

        # Generate valid evidence using the real signing service.
        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

        # Confirm that the original evidence is valid.
        result = verify_real_corroboration(
            integration_db,
            connection,
            evidence,
        )

        assert result["verified"] is True

        # Simulate a corrupted registered public key.
        # Only the isolated test database is modified.
        connection.execute(
            """
            UPDATE devices
            SET public_key = ?
            WHERE id = ?
            """,
            (
                invalid_public_key,
                CORROBORATOR_DEVICE_ID,
            ),
        )

        # Confirm that the corrupted key is rejected
        # through the corroboration error contract.
        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            verify_real_corroboration(
                integration_db,
                connection,
                evidence,
            )

        assert exc.value.code == (
            "DEVICE_PUBLIC_KEY_UNAVAILABLE"
        )

        # Invalid verification must not persist evidence.
        assert get_verified_corroborations(
            REQUEST_ID,
            connection=connection,
        ) == []

    assert get_verified_corroborations(REQUEST_ID) == []


# ---------------------------------------------------------
# Historical trust and membership integration tests
# ---------------------------------------------------------

def advance_integration_clock(integration_db, seconds=1):
    """Advance the controlled clock without rewinding history."""

    integration_db["current_time"]["value"] += timedelta(
        seconds=seconds
    )

    return integration_db["current_time"]["value"]


def test_real_historical_eligibility_valid(integration_db):

    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

    signed_at = integration_db["current_time"]["value"]

    advance_integration_clock(integration_db, seconds=2)

    with database.transaction() as connection:

        assert device_registry.is_device_trusted_at(
            device_id=CORROBORATOR_DEVICE_ID,
            checked_at=signed_at,
            connection=connection,
        )

        historical_member = (
            membership_service.get_membership_at(
                circle_id=CIRCLE_ID,
                user_id=CORROBORATOR_ID,
                checked_at=signed_at,
                connection=connection,
            )
        )

        assert historical_member["status"] == "ACTIVE"

        assert (
            "CORROBORATOR"
            in historical_member["roles"]
        )

        assert (
            "CORROBORATE_REQUEST"
            in historical_member["permissions"]
        )

        result = verify_real_corroboration(
            integration_db,
            connection,
            evidence,
        )

        assert result["verified"] is True


def test_real_compromise_after_signing_rejected(
    integration_db,
):
    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

    signed_at = integration_db["current_time"]["value"]

    advance_integration_clock(integration_db, seconds=2)

    device_registry.mark_device_compromised(
        CORROBORATOR_DEVICE_ID,
        CORROBORATOR_ID,
    )

    with database.transaction() as connection:

        # Historical trust remains valid.
        assert device_registry.is_device_trusted_at(
            device_id=CORROBORATOR_DEVICE_ID,
            checked_at=signed_at,
            connection=connection,
        )

        # Current trust is no longer valid.
        assert not device_registry.is_device_trusted_now(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        )

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            verify_real_corroboration(
                integration_db,
                connection,
                evidence,
            )

        assert exc.value.code == "DEVICE_NOT_TRUSTED"


@pytest.mark.parametrize(
    "status,roles,permissions,expected_code",
    [
        pytest.param(
            "SUSPENDED",
            ["MEMBER", "CORROBORATOR"],
            ["CORROBORATE_REQUEST"],
            "MEMBER_NOT_ACTIVE",
            id="membership-suspended",
        ),
        pytest.param(
            "ACTIVE",
            ["MEMBER"],
            [],
            "ACCESS_DENIED",
            id="role-removed",
        ),
        pytest.param(
            "ACTIVE",
            ["MEMBER", "CORROBORATOR"],
            [],
            "ACCESS_DENIED",
            id="permission-removed",
        ),
    ],
)
def test_real_membership_changed_after_signing(
    integration_db,
    status,
    roles,
    permissions,
    expected_code,
):
    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

    signed_at = integration_db["current_time"]["value"]

    advance_integration_clock(integration_db, seconds=2)

    membership_service.update_demo_membership(
        CORROBORATOR_MEMBER_ID,
        status=status,
        roles=roles,
        permissions=permissions,
        reason="Integration test eligibility change",
    )

    with database.transaction() as connection:

        historical_member = (
            membership_service.get_membership_at(
                circle_id=CIRCLE_ID,
                user_id=CORROBORATOR_ID,
                checked_at=signed_at,
                connection=connection,
            )
        )

        # Historical eligibility must remain unchanged.
        assert historical_member["status"] == "ACTIVE"

        assert (
            "CORROBORATOR"
            in historical_member["roles"]
        )

        assert (
            "CORROBORATE_REQUEST"
            in historical_member["permissions"]
        )

        # Current eligibility must still be enforced.
        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            verify_real_corroboration(
                integration_db,
                connection,
                evidence,
            )

        assert exc.value.code == expected_code


@pytest.mark.parametrize(
    "status,roles,permissions",
    [
        pytest.param(
            "SUSPENDED",
            ["MEMBER", "CORROBORATOR"],
            ["CORROBORATE_REQUEST"],
            id="historically-suspended",
        ),
        pytest.param(
            "ACTIVE",
            ["MEMBER"],
            [],
            id="historically-missing-role",
        ),
        pytest.param(
            "ACTIVE",
            ["MEMBER", "CORROBORATOR"],
            [],
            id="historically-missing-permission",
        ),
    ],
)
def test_real_historical_membership_ineligible(
    integration_db,
    status,
    roles,
    permissions,
):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )
    import base64

    # Make the member historically ineligible.
    membership_service.update_demo_membership(
        CORROBORATOR_MEMBER_ID,
        status=status,
        roles=roles,
        permissions=permissions,
        reason="Integration test historical ineligibility",
    )

    signed_at = advance_integration_clock(
        integration_db,
        seconds=1,
    )

    # Construct evidence outside the normal signing service
    # to simulate a client possessing its own signing key.
    with database.transaction() as connection:

        payload = (
            corroboration_service.build_corroboration_payload(
                request_context=make_request_context(),
                challenge_context=make_challenge_context(),
                corroborator_member_id=CORROBORATOR_MEMBER_ID,
                device_id=CORROBORATOR_DEVICE_ID,
                response="SUPPORTS_REQUEST",
                signed_at=clock.format_timestamp(signed_at),
            )
        )

        row = connection.execute(
            """
            SELECT private_key
            FROM simulated_device_keys
            WHERE device_id = ?
            """,
            (CORROBORATOR_DEVICE_ID,),
        ).fetchone()

        assert row is not None

        from shared.canonical import canonical_serialize

        private_key = Ed25519PrivateKey.from_private_bytes(
            row["private_key"]
        )

        signature = base64.b64encode(
            private_key.sign(canonical_serialize(payload))
        ).decode("ascii")

        evidence = {
            "signedPayload": payload,
            "signature": signature,
        }

    # Restore eligibility before evidence submission.
    advance_integration_clock(integration_db, seconds=2)

    membership_service.update_demo_membership(
        CORROBORATOR_MEMBER_ID,
        status="ACTIVE",
        roles=["MEMBER", "CORROBORATOR"],
        permissions=["CORROBORATE_REQUEST"],
        reason="Integration test eligibility restoration",
    )

    with database.transaction() as connection:

        # Current eligibility must pass.
        member = check_eligibility(connection)

        assert member["status"] == "ACTIVE"

        # Confirm the signature itself is valid.
        from shared.signatures import verify_signature

        public_key = device_registry.get_device_public_key(
            device_id=CORROBORATOR_DEVICE_ID,
            connection=connection,
        )

        assert verify_signature(
            payload=evidence["signedPayload"],
            signature_b64=evidence["signature"],
            public_key=public_key,
        )

        # Historical ineligibility must still cause rejection.
        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            verify_real_corroboration(
                integration_db,
                connection,
                evidence,
            )

        assert exc.value.code == (
            "MEMBERSHIP_NOT_ELIGIBLE_WHEN_SIGNED"
        )

        assert get_verified_corroborations(
            REQUEST_ID,
            connection=connection,
        ) == []



# ---------------------------------------------------------
# Duplicate corroboration prevention integration tests
# ---------------------------------------------------------

from app.corroboration_store import (
    DuplicateCorroborationError,
    save_accepted_corroboration,
    has_accepted_corroboration,
    get_accepted_corroborator_ids,
)


def save_real_verified_evidence(
    integration_db,
    connection,
    verified,
    policy_decision_id="policy_integration_01",
):
    """Simulate persistence following external policy approval."""

    save_accepted_corroboration(
        corroborator_member_id=verified[
            "corroboratorMemberId"
        ],
        signed_payload=verified["signedPayload"],
        signature=verified["signature"],
        received_at=verified["receivedAt"],
        accepted_at=clock.format_timestamp(
            integration_db["current_time"]["value"]
        ),
        policy_decision_id=policy_decision_id,
        connection=connection,
    )


def create_accepted_integration_evidence(
    integration_db,
    connection,
    user_id=CORROBORATOR_ID,
    device_id=CORROBORATOR_DEVICE_ID,
    response="SUPPORTS_REQUEST",
    policy_decision_id="policy_integration_01",
):
    """Sign, verify and persist using real backend services."""

    evidence = sign_real_corroboration(
        integration_db,
        connection,
        response=response,
        user_id=user_id,
        device_id=device_id,
    )

    verified = verify_real_corroboration(
        integration_db,
        connection,
        evidence,
        user_id=user_id,
        device_id=device_id,
    )

    assert verified["verified"] is True

    advance_integration_clock(
        integration_db,
        seconds=1,
    )

    save_real_verified_evidence(
        integration_db,
        connection,
        verified,
        policy_decision_id=policy_decision_id,
    )

    return evidence, verified


def test_real_accepted_evidence_persisted(integration_db):

    with database.transaction() as connection:

        evidence, verified = (
            create_accepted_integration_evidence(
                integration_db,
                connection,
            )
        )

        assert has_accepted_corroboration(
            request_id=REQUEST_ID,
            corroborator_member_id=CORROBORATOR_MEMBER_ID,
            connection=connection,
        )

    # Confirm persistence across database connections.
    stored = get_verified_corroborations(REQUEST_ID)

    assert len(stored) == 1

    assert stored[0]["signedPayload"] == (
        evidence["signedPayload"]
    )

    assert stored[0]["signature"] == evidence["signature"]

    assert stored[0]["verified"] is True
    assert stored[0]["eligible"] is True

    assert stored[0]["receivedAt"] == (
        verified["receivedAt"]
    )

    assert stored[0]["policyDecisionId"] == (
        "policy_integration_01"
    )

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset({CORROBORATOR_MEMBER_ID})


def test_real_duplicate_signing_rejected(integration_db):

    with database.transaction() as connection:

        create_accepted_integration_evidence(
            integration_db,
            connection,
        )

    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            sign_real_corroboration(
                integration_db,
                connection,
                response="RAISES_CONCERN",
            )

        assert exc.value.code == (
            "DUPLICATE_MEMBER"
        )

    assert len(
        get_verified_corroborations(REQUEST_ID)
    ) == 1


def test_real_duplicate_submission_rejected(integration_db):

    with database.transaction() as connection:

        evidence, verified = (
            create_accepted_integration_evidence(
                integration_db,
                connection,
            )
        )

    with database.transaction() as connection:

        with pytest.raises(
            corroboration_service.CorroborationError
        ) as exc:

            verify_real_corroboration(
                integration_db,
                connection,
                evidence,
            )

        assert exc.value.code == (
            "DUPLICATE_MEMBER"
        )

    stored = get_verified_corroborations(REQUEST_ID)

    assert len(stored) == 1

    assert stored[0]["signature"] == evidence["signature"]


def test_real_duplicate_storage_rejected(integration_db):

    with database.transaction() as connection:

        evidence, verified = (
            create_accepted_integration_evidence(
                integration_db,
                connection,
            )
        )

    # Bypass the service-level duplicate check.
    # Storage must independently enforce uniqueness.
    with pytest.raises(DuplicateCorroborationError):

        with database.transaction() as connection:

            advance_integration_clock(
                integration_db,
                seconds=1,
            )

            save_real_verified_evidence(
                integration_db,
                connection,
                verified,
                policy_decision_id="policy_integration_02",
            )

    stored = get_verified_corroborations(REQUEST_ID)

    assert len(stored) == 1

    assert stored[0]["policyDecisionId"] == (
        "policy_integration_01"
    )

    assert stored[0]["signature"] == evidence["signature"]


def test_real_distinct_corroborators_accepted(integration_db):

    with database.transaction() as connection:

        first_evidence, first_verified = (
            create_accepted_integration_evidence(
                integration_db,
                connection,
                user_id=CORROBORATOR_ID,
                device_id=CORROBORATOR_DEVICE_ID,
                response="SUPPORTS_REQUEST",
                policy_decision_id="policy_integration_01",
            )
        )

        second_evidence, second_verified = (
            create_accepted_integration_evidence(
                integration_db,
                connection,
                user_id=SECOND_CORROBORATOR_ID,
                device_id=SECOND_CORROBORATOR_DEVICE_ID,
                response="RAISES_CONCERN",
                policy_decision_id="policy_integration_02",
            )
        )

    stored = get_verified_corroborations(REQUEST_ID)

    assert len(stored) == 2

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset({
        CORROBORATOR_MEMBER_ID,
        SECOND_CORROBORATOR_MEMBER_ID,
    })

    stored_by_member = {
        item["signedPayload"]["corroboratorId"]: item
        for item in stored
    }

    assert stored_by_member[
        CORROBORATOR_MEMBER_ID
    ]["signedPayload"]["response"] == "SUPPORTS_REQUEST"

    assert stored_by_member[
        SECOND_CORROBORATOR_MEMBER_ID
    ]["signedPayload"]["response"] == "RAISES_CONCERN"

    assert stored_by_member[
        CORROBORATOR_MEMBER_ID
    ]["signature"] == first_evidence["signature"]

    assert stored_by_member[
        SECOND_CORROBORATOR_MEMBER_ID
    ]["signature"] == second_evidence["signature"]


def test_real_repeated_verification_before_acceptance(
    integration_db,
):
    with database.transaction() as connection:

        evidence = sign_real_corroboration(
            integration_db,
            connection,
        )

        first = verify_real_corroboration(
            integration_db,
            connection,
            evidence,
        )

        second = verify_real_corroboration(
            integration_db,
            connection,
            evidence,
        )

        assert first["verified"] is True
        assert second["verified"] is True

        assert first["signedPayload"] == (
            second["signedPayload"]
        )

        assert not has_accepted_corroboration(
            request_id=REQUEST_ID,
            corroborator_member_id=CORROBORATOR_MEMBER_ID,
            connection=connection,
        )

        assert get_verified_corroborations(
            REQUEST_ID,
            connection=connection,
        ) == []

    assert get_verified_corroborations(REQUEST_ID) == []



# ---------------------------------------------------------
# Transaction rollback and atomicity integration tests
# ---------------------------------------------------------

class SimulatedIntegrationFailure(RuntimeError):
    """Controlled failure used to test transaction rollback."""


def test_real_accepted_evidence_rollback(integration_db):

    with pytest.raises(
        SimulatedIntegrationFailure,
        match="Simulated failure after evidence insertion",
    ):
        with database.transaction() as connection:

            create_accepted_integration_evidence(
                integration_db,
                connection,
            )

            # Evidence is visible inside the transaction.
            assert has_accepted_corroboration(
                request_id=REQUEST_ID,
                corroborator_member_id=CORROBORATOR_MEMBER_ID,
                connection=connection,
            )

            assert len(
                get_verified_corroborations(
                    REQUEST_ID,
                    connection=connection,
                )
            ) == 1

            # Force rollback before commit.
            raise SimulatedIntegrationFailure(
                "Simulated failure after evidence insertion"
            )

    # Evidence must not survive the rollback.
    assert get_verified_corroborations(REQUEST_ID) == []

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset()

    assert not has_accepted_corroboration(
        request_id=REQUEST_ID,
        corroborator_member_id=CORROBORATOR_MEMBER_ID,
    )


def test_real_multiple_corroborations_rollback(
    integration_db,
):
    with pytest.raises(SimulatedIntegrationFailure):

        with database.transaction() as connection:

            create_accepted_integration_evidence(
                integration_db,
                connection,
                user_id=CORROBORATOR_ID,
                device_id=CORROBORATOR_DEVICE_ID,
                policy_decision_id="policy_integration_01",
            )

            create_accepted_integration_evidence(
                integration_db,
                connection,
                user_id=SECOND_CORROBORATOR_ID,
                device_id=SECOND_CORROBORATOR_DEVICE_ID,
                policy_decision_id="policy_integration_02",
            )

            assert len(
                get_verified_corroborations(
                    REQUEST_ID,
                    connection=connection,
                )
            ) == 2

            raise SimulatedIntegrationFailure(
                "Simulated failure after multiple insertions"
            )

    assert get_verified_corroborations(REQUEST_ID) == []

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset()


def test_real_retry_after_rollback(integration_db):

    with pytest.raises(SimulatedIntegrationFailure):

        with database.transaction() as connection:

            create_accepted_integration_evidence(
                integration_db,
                connection,
            )

            raise SimulatedIntegrationFailure(
                "Simulated first attempt failure"
            )

    assert get_verified_corroborations(REQUEST_ID) == []

    # Retry with the same member and policy decision ID.
    with database.transaction() as connection:

        evidence, verified = (
            create_accepted_integration_evidence(
                integration_db,
                connection,
            )
        )

        assert verified["verified"] is True

    stored = get_verified_corroborations(REQUEST_ID)

    assert len(stored) == 1

    assert stored[0]["signature"] == evidence["signature"]

    assert stored[0]["policyDecisionId"] == (
        "policy_integration_01"
    )

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset({CORROBORATOR_MEMBER_ID})


def test_real_duplicate_failure_rolls_back_transaction(
    integration_db,
):
    with pytest.raises(DuplicateCorroborationError):

        with database.transaction() as connection:

            evidence, verified = (
                create_accepted_integration_evidence(
                    integration_db,
                    connection,
                )
            )

            assert len(
                get_verified_corroborations(
                    REQUEST_ID,
                    connection=connection,
                )
            ) == 1

            advance_integration_clock(
                integration_db,
                seconds=1,
            )

            # Force a duplicate insertion in the same
            # transaction, bypassing service validation.
            save_real_verified_evidence(
                integration_db,
                connection,
                verified,
                policy_decision_id="policy_integration_02",
            )

    # The first insertion must also be rolled back.
    assert get_verified_corroborations(REQUEST_ID) == []

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset()


def test_real_rollback_preserves_previous_commit(
    integration_db,
):
    # First transaction succeeds and commits.
    with database.transaction() as connection:

        first_evidence, first_verified = (
            create_accepted_integration_evidence(
                integration_db,
                connection,
                user_id=CORROBORATOR_ID,
                device_id=CORROBORATOR_DEVICE_ID,
                policy_decision_id="policy_integration_01",
            )
        )

    original_records = get_verified_corroborations(
        REQUEST_ID
    )

    assert len(original_records) == 1

    # Second transaction fails.
    with pytest.raises(SimulatedIntegrationFailure):

        with database.transaction() as connection:

            create_accepted_integration_evidence(
                integration_db,
                connection,
                user_id=SECOND_CORROBORATOR_ID,
                device_id=SECOND_CORROBORATOR_DEVICE_ID,
                policy_decision_id="policy_integration_02",
            )

            assert len(
                get_verified_corroborations(
                    REQUEST_ID,
                    connection=connection,
                )
            ) == 2

            raise SimulatedIntegrationFailure(
                "Simulated second transaction failure"
            )

    # Previously committed evidence must remain intact.
    assert get_verified_corroborations(
        REQUEST_ID
    ) == original_records

    assert get_accepted_corroborator_ids(
        REQUEST_ID
    ) == frozenset({CORROBORATOR_MEMBER_ID})


def test_real_device_and_evidence_atomic_rollback(
    integration_db,
):
    original_history = (
        device_registry.get_device_trust_history(
            CORROBORATOR_DEVICE_ID
        )
    )

    assert device_registry.is_device_trusted_now(
        CORROBORATOR_DEVICE_ID
    )

    with pytest.raises(SimulatedIntegrationFailure):

        with database.transaction() as connection:

            create_accepted_integration_evidence(
                integration_db,
                connection,
            )

            advance_integration_clock(
                integration_db,
                seconds=1,
            )

            device_registry.mark_device_compromised(
                CORROBORATOR_DEVICE_ID,
                CORROBORATOR_ID,
                connection=connection,
            )

            assert not device_registry.is_device_trusted_now(
                CORROBORATOR_DEVICE_ID,
                connection=connection,
            )

            assert has_accepted_corroboration(
                request_id=REQUEST_ID,
                corroborator_member_id=CORROBORATOR_MEMBER_ID,
                connection=connection,
            )

            raise SimulatedIntegrationFailure(
                "Simulated shared device transaction failure"
            )

    # Both evidence and device changes must roll back.
    assert get_verified_corroborations(REQUEST_ID) == []

    assert device_registry.is_device_trusted_now(
        CORROBORATOR_DEVICE_ID
    )

    assert device_registry.get_device_trust_history(
        CORROBORATOR_DEVICE_ID
    ) == original_history


def test_real_membership_and_evidence_atomic_rollback(
    integration_db,
):
    original_history = (
        membership_service.get_membership_history(
            CORROBORATOR_MEMBER_ID
        )
    )

    with pytest.raises(SimulatedIntegrationFailure):

        with database.transaction() as connection:

            create_accepted_integration_evidence(
                integration_db,
                connection,
            )

            advance_integration_clock(
                integration_db,
                seconds=1,
            )

            membership_service.update_demo_membership(
                CORROBORATOR_MEMBER_ID,
                status="SUSPENDED",
                roles=["MEMBER", "CORROBORATOR"],
                permissions=["CORROBORATE_REQUEST"],
                reason="Integration rollback test",
                connection=connection,
            )

            member = membership_service.get_membership(
                circle_id=CIRCLE_ID,
                user_id=CORROBORATOR_ID,
                connection=connection,
)

            assert member["status"] == "SUSPENDED"

            assert has_accepted_corroboration(
                request_id=REQUEST_ID,
                corroborator_member_id=CORROBORATOR_MEMBER_ID,
                connection=connection,
            )

            raise SimulatedIntegrationFailure(
                "Simulated shared membership transaction failure"
            )

    # Evidence must not survive the failed transaction.
    assert get_verified_corroborations(REQUEST_ID) == []

    # Membership status and history must be restored.
    member = membership_service.get_membership(
    circle_id=CIRCLE_ID,
    user_id=CORROBORATOR_ID,
)

    assert member["status"] == "ACTIVE"

    assert "CORROBORATOR" in member["roles"]

    assert (
        "CORROBORATE_REQUEST"
        in member["permissions"]
    )

    assert membership_service.get_membership_history(
        CORROBORATOR_MEMBER_ID
    ) == original_history

    # The member must remain eligible to corroborate.
    with database.transaction() as connection:

        eligible_member = check_eligibility(connection)

        assert eligible_member["memberId"] == (
            CORROBORATOR_MEMBER_ID
        )
