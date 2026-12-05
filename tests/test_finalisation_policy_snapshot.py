from copy import deepcopy

import pytest

from decisions.finalisation_workflow import (
    _normalise_policy_snapshot,
)
from policy.services.policy_config_service import (
    Policy,
    default_policy,
)


def genuine_policy(version=1):
    return Policy.from_settings(
        default_policy("circle_perera", version)
    )


def expected_snapshot(policy):
    return {
        "policyVersion": policy.policy_version,
        "circleId": policy.circle_id,
        "requiredCorroborations": policy.required_corroborations,
        "corroborationUnlockMinutes": policy.unlock_minutes,
        "earlyCorroborationAllowed": policy.early_corroboration_allowed,
    }


@pytest.mark.parametrize("version", [1, 2, 7])
def test_genuine_policy_preserves_exact_version(version):
    policy = genuine_policy(version)
    original = deepcopy(policy.settings)

    result = _normalise_policy_snapshot(policy)

    assert result == expected_snapshot(policy)
    assert result["policyVersion"] == version
    assert policy.settings == original


def test_legacy_dictionary_is_preserved():
    original = expected_snapshot(genuine_policy())
    before = deepcopy(original)

    result = _normalise_policy_snapshot(original)

    assert result == before
    assert result is not original

    result["policyVersion"] = 99

    assert original == before


def test_normalisation_cannot_mutate_genuine_policy():
    policy = genuine_policy()
    before = deepcopy(policy.settings)

    result = _normalise_policy_snapshot(policy)
    result["requiredCorroborations"] = 999
    result["earlyCorroborationAllowed"] = False

    assert policy.settings == before


@pytest.mark.parametrize(
    "field",
    [
        "policyVersion",
        "circleId",
        "requiredCorroborations",
        "corroborationUnlockMinutes",
        "earlyCorroborationAllowed",
    ],
)
def test_missing_policy_field_is_rejected(field):
    snapshot = expected_snapshot(genuine_policy())
    del snapshot[field]

    with pytest.raises(ValueError, match="INVALID_POLICY_SNAPSHOT"):
        _normalise_policy_snapshot(snapshot)


@pytest.mark.parametrize(
    "field,value",
    [
        ("policyVersion", True),
        ("policyVersion", 0),
        ("policyVersion", -1),
        ("policyVersion", "1"),
        ("circleId", None),
        ("circleId", ""),
        ("circleId", " "),
        ("circleId", " circle_perera"),
        ("requiredCorroborations", True),
        ("requiredCorroborations", 0),
        ("requiredCorroborations", -1),
        ("requiredCorroborations", "2"),
        ("corroborationUnlockMinutes", True),
        ("corroborationUnlockMinutes", -1),
        ("corroborationUnlockMinutes", "5"),
        ("earlyCorroborationAllowed", 1),
        ("earlyCorroborationAllowed", "true"),
        ("earlyCorroborationAllowed", None),
    ],
)
def test_invalid_policy_field_is_rejected(field, value):
    snapshot = expected_snapshot(genuine_policy())
    snapshot[field] = value

    with pytest.raises(ValueError, match="INVALID_POLICY_SNAPSHOT"):
        _normalise_policy_snapshot(snapshot)


@pytest.mark.parametrize(
    "value",
    [None, True, 1, [], "policy", object()],
)
def test_unsupported_policy_representation_is_rejected(value):
    with pytest.raises(ValueError, match="INVALID_POLICY_SNAPSHOT"):
        _normalise_policy_snapshot(value)


def test_historical_and_newer_policy_versions_remain_distinct():
    historical = genuine_policy(1)
    newer = genuine_policy(2)

    assert _normalise_policy_snapshot(historical)["policyVersion"] == 1
    assert _normalise_policy_snapshot(newer)["policyVersion"] == 2


def test_early_corroboration_boolean_is_not_coerced():
    snapshot = expected_snapshot(genuine_policy())

    for value in (True, False):
        snapshot["earlyCorroborationAllowed"] = value

        assert (
            _normalise_policy_snapshot(snapshot)[
                "earlyCorroborationAllowed"
            ] is value
        )
