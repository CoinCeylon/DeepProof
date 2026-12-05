import pytest

from app.membership_service import (
    MembershipError,
    MembershipHistoryUnavailable,
)

from app.device_registry import (
    DeviceRegistryError,
    UnknownDeviceError,
    TrustHistoryUnavailable,
)

from api.error_handlers import (
    convert_service_error,
)


@pytest.mark.parametrize(
    "exception,status,code",
    [
        (
            MembershipError,
            503,
            "DEPENDENCY_UNAVAILABLE",
        ),
        (
            MembershipHistoryUnavailable,
            503,
            "DEPENDENCY_UNAVAILABLE",
        ),
        (
            DeviceRegistryError,
            503,
            "DEPENDENCY_UNAVAILABLE",
        ),
        (
            TrustHistoryUnavailable,
            503,
            "DEPENDENCY_UNAVAILABLE",
        ),
        (
            UnknownDeviceError,
            404,
            "DEVICE_NOT_FOUND",
        ),
    ],
)
def test_authoritative_error_mapping(
    exception,
    status,
    code,
):

    result = convert_service_error(
        exception("Test exception")
    )

    assert result.status_code == status

    assert result.detail["code"] == code