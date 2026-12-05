import sqlite3

from unittest.mock import Mock

import pytest

from decisions.device_access import (
    verify_authenticated_device,
)


@pytest.fixture
def environment():

    conn = sqlite3.connect(":memory:")
    conn.execute("BEGIN IMMEDIATE")

    membership = Mock()
    identity = Mock()

    membership.get_device.return_value = {
        "deviceId": "device_mum_01",
        "ownerId": "mum",
        "status": "ACTIVE",
    }

    identity.is_circle_device_trusted_now.return_value = True

    try:

        yield membership, identity, conn

    finally:

        conn.rollback()
        conn.close()


def validate(environment):

    membership, identity, conn = environment

    return verify_authenticated_device(
        membership_service=membership,
        identity_service=identity,
        authenticated_user_id="mum",
        device_id="device_mum_01",
        circle_id="circle_test",
        connection=conn,
    )


def test_valid_device(environment):

    assert validate(environment) is True


def test_unknown_device(environment):

    membership, identity, conn = environment

    membership.get_device.return_value = None

    with pytest.raises(
        ValueError,
        match="DEVICE_NOT_FOUND",
    ):
        validate(environment)


def test_wrong_device_id(environment):

    membership, identity, conn = environment

    membership.get_device.return_value[
        "deviceId"
    ] = "different_device"

    with pytest.raises(
        ValueError,
        match="ACCESS_DENIED",
    ):
        validate(environment)


def test_wrong_device_owner(environment):

    membership, identity, conn = environment

    membership.get_device.return_value[
        "ownerId"
    ] = "alex"

    with pytest.raises(
        ValueError,
        match="ACCESS_DENIED",
    ):
        validate(environment)


@pytest.mark.parametrize(
    "status",
    ["SUSPENDED", "COMPROMISED", "REVOKED"],
)
def test_inactive_device(environment, status):

    membership, identity, conn = environment

    membership.get_device.return_value[
        "status"
    ] = status

    with pytest.raises(
        ValueError,
        match="DEVICE_NOT_TRUSTED",
    ):
        validate(environment)


def test_authoritative_trust_rejection(environment):

    membership, identity, conn = environment

    identity.is_circle_device_trusted_now.return_value = False

    with pytest.raises(
        ValueError,
        match="DEVICE_NOT_TRUSTED",
    ):
        validate(environment)


def test_shared_transaction(environment):

    membership, identity, conn = environment

    assert validate(environment) is True

    membership.get_device.assert_called_once_with(
        "device_mum_01",
        connection=conn,
    )

    identity.is_circle_device_trusted_now.assert_called_once_with(
        device_id="device_mum_01",
        circle_id="circle_test",
        connection=conn,
    )

    assert conn.in_transaction is True


def test_missing_active_transaction(environment):

    membership, identity, conn = environment

    conn.rollback()

    with pytest.raises(
        ValueError,
        match="DEPENDENCY_UNAVAILABLE",
    ):
        validate(environment)

    membership.get_device.assert_not_called()
    identity.is_circle_device_trusted_now.assert_not_called()

def test_global_trust_does_not_override_circle_trust(environment):
    membership, identity, conn = environment

    identity.is_device_trusted_now.return_value = True
    identity.is_circle_device_trusted_now.return_value = False

    with pytest.raises(ValueError, match="DEVICE_NOT_TRUSTED"):
        validate(environment)

    identity.is_device_trusted_now.assert_not_called()


@pytest.mark.parametrize("circle_id", [None, "", " "])
def test_missing_circle_rejected(environment, circle_id):
    membership, identity, conn = environment

    with pytest.raises(ValueError, match="ACCESS_DENIED"):
        verify_authenticated_device(
            membership_service=membership,
            identity_service=identity,
            authenticated_user_id="mum",
            device_id="device_mum_01",
            circle_id=circle_id,
            connection=conn,
        )

    identity.is_circle_device_trusted_now.assert_not_called()
