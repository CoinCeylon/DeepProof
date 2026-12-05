
from datetime import datetime, timedelta, timezone

import base64
import pytest
import rfc8785

from app import database
from app import clock
from app import seed
from app import device_registry as d
from app import membership_service as m

from app.device_signing import (
    sign_as_device,
    SigningUnavailable
)

from app.integration_adapters import (
    IdentityServiceAdapter,
    MembershipServiceAdapter
)

from shared.canonical import (
    canonical_serialize,
    sha256_hash
)

from shared.signatures import verify_signature


# Isolated test database.

@pytest.fixture
def demo(tmp_path, monkeypatch):

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "signing.db"
    )

    instant = datetime(
        2026,
        11,
        26,
        12,
        tzinfo=timezone.utc
    )

    monkeypatch.setattr(
        clock,
        "now",
        lambda: instant
    )

    monkeypatch.setattr(
        seed,
        "now",
        clock.now
    )

    d.provision_demo_devices()

    m.provision_demo_memberships(
        admin_user_id="alex",
        grant_suspend=True
    )

    return instant


PAYLOAD = {
    "deviceId": "device_mum_01",
    "decision": "CONFIRMED",
    "amountMinor": 485000,
    "description": "Café"
}


# Updated signing helper.

def sign(
    payload=None,
    user="mum",
    device="device_mum_01",
    connection=None,
    circle_id="circle_perera"
):

    return sign_as_device(
        authenticated_user_id=user,
        device_id=device,
        circle_id=circle_id,
        payload=PAYLOAD if payload is None else payload,
        connection=connection
    )


# Existing signing regression tests.

def test_signature_verifies(demo):

    signature = sign()

    assert len(
        base64.b64decode(
            signature,
            validate=True
        )
    ) == 64

    assert verify_signature(
        PAYLOAD,
        signature,
        d.get_device_public_key("device_mum_01")
    )


def test_canonical_reordered(demo):

    reordered = dict(
        reversed(list(PAYLOAD.items()))
    )

    assert sign() == sign(reordered)


def test_tamper_refused(demo):

    modified = dict(
        PAYLOAD,
        amountMinor=1
    )

    assert not verify_signature(
        modified,
        sign(),
        d.get_device_public_key("device_mum_01")
    )


def test_wrong_key(demo):

    assert not verify_signature(
        PAYLOAD,
        sign(),
        d.get_device_public_key("device_mum_02")
    )


@pytest.mark.parametrize(
    "user",
    [
        "alex",
        "member_perera_mum",
        ""
    ]
)
def test_wrong_identity(demo, user):

    with pytest.raises(PermissionError):

        sign(user=user)


def test_device_binding(demo):

    with pytest.raises(ValueError):

        sign(device="device_mum_02")


def test_compromise(demo, monkeypatch):

    signature = sign()

    monkeypatch.setattr(
        clock,
        "now",
        lambda: demo + timedelta(seconds=2)
    )

    d.mark_device_compromised(
        "device_mum_01",
        "mum"
    )

    with pytest.raises(PermissionError):

        sign()

    assert verify_signature(
        PAYLOAD,
        signature,
        d.get_device_public_key("device_mum_01")
    )


def test_missing_key(demo):

    with database.transaction() as conn:

        conn.execute(
            """
            DELETE FROM simulated_device_keys
            WHERE device_id = 'device_mum_01'
            """
        )

    with pytest.raises(SigningUnavailable):

        sign()


def test_mismatched_key(demo):

    with database.transaction() as conn:

        conn.execute(
            """
            UPDATE simulated_device_keys
            SET private_key = (
                SELECT private_key
                FROM simulated_device_keys
                WHERE device_id = 'device_mum_02'
            )
            WHERE device_id = 'device_mum_01'
            """
        )

    with pytest.raises(SigningUnavailable):

        sign()


def test_transaction_ownership(demo):

    with pytest.raises(RuntimeError):

        with database.transaction() as conn:

            conn.execute(
                """
                UPDATE devices
                SET last_used = 'test'
                WHERE id = 'device_mum_01'
                """
            )

            assert sign(connection=conn)

            assert conn.in_transaction

            raise RuntimeError("rollback")

    assert (
        d.get_device_by_id(
            "device_mum_01"
        )["lastUsed"] != "test"
    )


def test_no_transaction(demo):

    conn = database.get_connection()

    try:

        with pytest.raises(ValueError):

            sign(connection=conn)

    finally:

        conn.close()


def test_suspended_membership(
    demo,
    monkeypatch
):

    monkeypatch.setattr(
        clock,
        "now",
        lambda: demo + timedelta(seconds=2)
    )

    m.update_demo_membership(
        "member_perera_mum",
        status="SUSPENDED",
        roles=["MEMBER"],
        permissions=[],
        reason="test"
    )

    with pytest.raises(PermissionError):

        sign()


def test_adapters(demo):

    identity = IdentityServiceAdapter()
    membership = MembershipServiceAdapter()

    with database.transaction() as conn:

        record = membership.get_membership(
            circle_id="circle_perera",
            user_id="mum",
            connection=conn
        )

        assert record["userId"] == "mum"

        device = membership.get_device(
            "device_mum_01",
            connection=conn
        )

        assert device["ownerId"] == "mum"

        assert identity.is_device_trusted_now(
            "device_mum_01",
            connection=conn
        )

        signature = identity.sign_as_device(
            authenticated_user_id="mum",
            device_id="device_mum_01",
            circle_id="circle_perera",
            payload=PAYLOAD,
            connection=conn
        )

        public_key = identity.get_device_public_key(
            "device_mum_01",
            connection=conn
        )

        assert verify_signature(
            PAYLOAD,
            signature,
            public_key
        )


def test_reference_hash():

    payload = {
        "schemaVersion": "1.1",
        "requestId": (
            "req_550e8400-e29b-41d4-a716-446655440000"
        ),
        "circleId": "circle_perera",
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "channel": "email",
        "requestType": "money",
        "amountMinor": 485000,
        "currency": "USD",
        "recipientName": "Northbridge Supplies",
        "destinationAccount": "example-account",
        "description": (
            "Please confirm the request to transfer "
            "USD 4,850.00 to Northbridge Supplies "
            "for invoice NB-208."
        ),
        "policyVersion": 1,
        "createdAt": "2026-11-23T12:00:00Z"
    }

    expected = (
        "ab1d301ab1f6e503e9a2257a3895e689"
        "bc2bbb5556d61b21e1be287e1b4d07c7"
    )

    assert sha256_hash(payload) == expected


# Step 98A - New circle-specific signing tests.


def test_unknown_circle_refused(demo):

    with pytest.raises(PermissionError):

        sign(circle_id="circle_unknown")


def test_empty_circle_refused(demo):

    with pytest.raises(ValueError):

        sign(circle_id="")


def test_missing_circle_parameter(demo):

    with pytest.raises(TypeError):

        sign_as_device(
            authenticated_user_id="mum",
            device_id="device_mum_01",
            payload=PAYLOAD
        )


def test_payload_circle_mismatch(demo):

    modified_payload = dict(
        PAYLOAD,
        circleId="circle_other"
    )

    with pytest.raises(ValueError):

        sign(
            payload=modified_payload,
            circle_id="circle_perera"
        )


def test_other_circle_without_membership(demo):

    stamp = demo.strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    with database.transaction() as conn:

        conn.execute(
            """
            INSERT INTO circles
            (
                id,
                name,
                created_by_user_id,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "circle_other",
                "Other Test Circle",
                "alex",
                stamp
            )
        )

    with pytest.raises(PermissionError):

        sign(circle_id="circle_other")


def test_signing_uses_requested_circle_membership(demo):

    stamp = demo.strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    with database.transaction() as conn:

        # Create a synthetic second circle.

        conn.execute(
            """
            INSERT INTO circles
            (
                id,
                name,
                created_by_user_id,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "circle_other",
                "Other Test Circle",
                "alex",
                stamp
            )
        )

        # Create an active membership in that circle.

        conn.execute(
            """
            INSERT INTO circle_members
            (
                member_id,
                circle_id,
                user_id,
                status,
                joined_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "member_other_mum",
                "circle_other",
                "mum",
                "ACTIVE",
                stamp,
                stamp
            )
        )

        # Test fixture only:
        # Suspend the original circle membership.

        conn.execute(
            """
            UPDATE circle_members
            SET status = 'SUSPENDED'
            WHERE circle_id = 'circle_perera'
            AND user_id = 'mum'
            """
        )

        # Signing should succeed using the second circle.

        signature = sign(
            circle_id="circle_other",
            connection=conn
        )

        assert verify_signature(
            PAYLOAD,
            signature,
            d.get_device_public_key(
                "device_mum_01",
                connection=conn
            )
        )

        assert conn.in_transaction

        # The original circle must now be refused.

        with pytest.raises(PermissionError):

            sign(
                circle_id="circle_perera",
                connection=conn
            )

        # Suspend the second membership.

        conn.execute(
            """
            UPDATE circle_members
            SET status = 'SUSPENDED'
            WHERE member_id = 'member_other_mum'
            """
        )

        # Signing in that circle must also be refused.

        with pytest.raises(PermissionError):

            sign(
                circle_id="circle_other",
                connection=conn
            )

        assert conn.in_transaction
