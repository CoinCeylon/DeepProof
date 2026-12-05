import pytest

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PublicKey,
)

from app import database, clock, device_registry

from decisions.device_registry_adapter import (
    DeviceRegistryAdapter,
)


@pytest.fixture
def registry_environment(tmp_path, monkeypatch):

    # Use an isolated temporary database.
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "adapter_test.db",
    )

    clock.reset_time()

    try:
        database.initialize_database()
        device_registry.provision_demo_devices()

        yield DeviceRegistryAdapter()

    finally:
        clock.reset_time()


def test_authoritative_public_key(registry_environment):

    adapter = registry_environment

    public_key = adapter.get_device_public_key(
        "device_mum_01"
    )

    assert isinstance(public_key, Ed25519PublicKey)


def test_unknown_device_public_key(registry_environment):

    adapter = registry_environment

    assert adapter.get_device_public_key(
        "unknown_device"
    ) is None


def test_current_device_trust(registry_environment):

    adapter = registry_environment

    assert adapter.is_device_trusted_now(
        "device_mum_01"
    ) is True


def test_historical_device_trust(registry_environment):

    adapter = registry_environment

    assert adapter.is_device_trusted_at(
        "device_mum_01",
        clock.now(),
    ) is True


def test_compromised_device_trust(registry_environment):

    adapter = registry_environment

    signed_at = clock.now()

    clock.advance_time(5)

    assert device_registry.mark_device_compromised(
        "device_mum_01",
        "mum",
    ) is True

    # Previously trusted evidence retains historical trust.
    assert adapter.is_device_trusted_at(
        "device_mum_01",
        signed_at,
    ) is True

    # New decisions must not trust the compromised device.
    assert adapter.is_device_trusted_now(
        "device_mum_01"
    ) is False


def test_shared_transaction(registry_environment):

    adapter = registry_environment

    clock.advance_time(5)

    with database.transaction() as conn:

        device_registry.mark_device_compromised(
            "device_mum_01",
            "mum",
            connection=conn,
        )

        assert adapter.is_device_trusted_now(
            "device_mum_01",
            connection=conn,
        ) is False

        assert isinstance(
            adapter.get_device_public_key(
                "device_mum_01",
                connection=conn,
            ),
            Ed25519PublicKey,
        )

        # The adapter must not commit or close
        # the caller's transaction.
        assert conn.in_transaction is True


def test_signing_delegates_to_authoritative_service():

    from app.integration_adapters import (
        IdentityServiceAdapter,
    )

    from decisions.device_registry_adapter import (
        DeviceRegistryAdapter,
    )

    from app.device_signing import sign_as_device

    adapter = DeviceRegistryAdapter()

    assert isinstance(
        adapter,
        IdentityServiceAdapter,
    )

    assert adapter.sign_as_device is sign_as_device