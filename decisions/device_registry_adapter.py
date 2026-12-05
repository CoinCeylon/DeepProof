from app.integration_adapters import (
    IdentityServiceAdapter,
)


class DeviceRegistryAdapter(IdentityServiceAdapter):
    """
    Compatibility adapter for Person 3.

    All identity operations, including signing,
    delegate to Person 1's authoritative services.
    """

    pass