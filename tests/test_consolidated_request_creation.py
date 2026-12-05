
import pytest

from app.request_creation_integration import (
    build_request_creation_dependencies,
)

from request_management.app.services.request_creation_dependencies import (
    CreationDependencies,
)


def build(**overrides):
    configuration = {
        "allowed_request_types": ["money"],
        "supported_currencies": ["LKR"],
        "recipient_required_types": ["money"],
    }

    configuration.update(overrides)

    return build_request_creation_dependencies(
        **configuration
    )


def test_authoritative_creation_configuration():
    result = build()

    assert isinstance(result, CreationDependencies)
    assert result.allowed_request_types == frozenset({"money"})
    assert result.supported_currencies == frozenset({"LKR"})
    assert result.recipient_required_types == frozenset({"money"})


def test_generator_configuration_is_not_consumed():
    result = build(
        allowed_request_types=(x for x in ["money"]),
        supported_currencies=(x for x in ["LKR"]),
        recipient_required_types=(x for x in ["money"]),
    )

    assert result.allowed_request_types == frozenset({"money"})
    assert result.supported_currencies == frozenset({"LKR"})
    assert result.recipient_required_types == frozenset({"money"})


@pytest.mark.parametrize(
    "overrides",
    [
        {"allowed_request_types": []},
        {"allowed_request_types": "money"},
        {"allowed_request_types": None},
        {"allowed_request_types": [""]},
        {"allowed_request_types": [" money"]},
        {"allowed_request_types": [True]},
        {"supported_currencies": []},
        {"supported_currencies": "LKR"},
        {"supported_currencies": [None]},
        {"recipient_required_types": ["other"]},
        {"recipient_required_types": "money"},
    ],
)
def test_invalid_configuration_rejected(overrides):
    with pytest.raises(ValueError):
        build(**overrides)


def test_optional_recipient_configuration():
    result = build(recipient_required_types=[])

    assert result.recipient_required_types == frozenset()


def test_duplicate_configuration_normalized():
    result = build(
        allowed_request_types=["money", "money"],
        supported_currencies=["LKR", "LKR"],
    )

    assert result.allowed_request_types == frozenset({"money"})
    assert result.supported_currencies == frozenset({"LKR"})
