import pytest

from policy.services.policy_config_service import (
    Policy,
    PolicyConfigError,
    default_policy,
    validate_policy,
)


CIRCLE = "circle_1"


def valid_settings():
    return default_policy(CIRCLE, 1)


def test_default_policy_has_expected_circle_and_version():
    settings = default_policy(CIRCLE, 1)

    assert settings["circle_id"] == CIRCLE
    assert settings["policy_version"] == 1


def test_default_policy_has_active_membership_requirement():
    settings = valid_settings()

    assert settings["membership"]["eligible_status"] == "ACTIVE"
    assert settings["membership"]["approval_permission"] == "APPROVE_MEMBERSHIP"


def test_default_policy_has_two_distinct_corroborators():
    settings = valid_settings()
    corroboration = settings["corroboration"]

    assert corroboration["required_count"] == 2
    assert corroboration["distinct_members_only"] is True
    assert corroboration["requester_allowed"] is False
    assert corroboration["expected_sender_allowed"] is False
    assert corroboration["required_role"] == "MEMBER"
    assert corroboration["required_permission"] == "CORROBORATE_REQUEST"
    assert corroboration["conflict_rule"] == "CONCERN_BLOCKS"


def test_default_policy_has_expected_timing():
    settings = valid_settings()
    timing = settings["timing"]

    assert timing["corroboration_unlock_minutes"] == 5
    assert timing["request_expiry_minutes"] == 10
    assert timing["requester_can_request_early_corroboration"] is True
    assert timing["shared_clock_required"] is True


def test_default_policy_requires_real_midnight_and_fail_closed():
    settings = valid_settings()
    proof = settings["proof"]

    assert proof["midnight_required"] is True
    assert proof["fail_closed"] is True
    assert proof["verification_mode"] == "REAL_MIDNIGHT"


def test_validate_policy_accepts_default_policy():
    validate_policy(valid_settings())


@pytest.mark.parametrize("settings", [None, [], "invalid", 1, True])
def test_validate_policy_rejects_non_mapping(settings):
    with pytest.raises(PolicyConfigError):
        validate_policy(settings)


@pytest.mark.parametrize(
    "section",
    ["membership", "corroboration", "timing", "proof"],
)
def test_validate_policy_rejects_missing_sections(section):
    settings = valid_settings()
    del settings[section]

    with pytest.raises(PolicyConfigError):
        validate_policy(settings)


@pytest.mark.parametrize(
    "path,value",
    [
        (("membership", "eligible_status"), "INVITED"),
        (("membership", "approval_permission"), "REMOVE_MEMBER"),
        (("corroboration", "distinct_members_only"), False),
        (("corroboration", "requester_allowed"), True),
        (("corroboration", "expected_sender_allowed"), True),
        (("corroboration", "required_role"), "UNKNOWN_ROLE"),
        (("corroboration", "required_permission"), "INVITE_MEMBER"),
        (("corroboration", "conflict_rule"), "IGNORE_CONCERN"),
        (("timing", "corroboration_unlock_minutes"), 4),
        (("timing", "request_expiry_minutes"), 11),
        (("timing", "requester_can_request_early_corroboration"), False),
        (("timing", "shared_clock_required"), False),
        (("proof", "midnight_required"), False),
        (("proof", "fail_closed"), False),
        (("proof", "verification_mode"), "TEST_FAKE"),
    ],
)
def test_validate_policy_rejects_weakening_fixed_policy_rule(path, value):
    settings = valid_settings()
    target = settings

    for key in path[:-1]:
        target = target[key]

    target[path[-1]] = value

    with pytest.raises(PolicyConfigError):
        validate_policy(settings)


@pytest.mark.parametrize("version", [0, -1, True, 1.0, "1"])
def test_validate_policy_rejects_invalid_version(version):
    settings = valid_settings()
    settings["policy_version"] = version

    with pytest.raises(PolicyConfigError):
        validate_policy(settings)


def test_policy_from_settings_preserves_identity():
    policy = Policy.from_settings(valid_settings())

    assert policy.circle_id == CIRCLE
    assert policy.policy_version == 1


def test_policy_settings_returns_independent_copy():
    policy = Policy.from_settings(valid_settings())

    first = policy.settings
    first["corroboration"]["required_count"] = 99

    assert policy.required_count == 2


def test_policy_settings_are_deeply_immutable():
    policy = Policy.from_settings(valid_settings())

    with pytest.raises((TypeError, AttributeError)):
        policy._settings["corroboration"]["required_count"] = 99


def test_policy_status_snapshot_returns_plain_independent_data():
    policy = Policy.from_settings(valid_settings())

    first = policy.status_snapshot()
    second = policy.status_snapshot()

    assert isinstance(first, dict)
    assert first == second
    assert first is not second

    first.clear()

    assert policy.status_snapshot() == second


def test_policy_rejects_empty_circle_identity():
    settings = valid_settings()
    settings["circle_id"] = ""

    with pytest.raises(PolicyConfigError):
        Policy.from_settings(settings)


def test_policy_rejects_invalid_version_identity():
    settings = valid_settings()
    settings["policy_version"] = 0

    with pytest.raises(PolicyConfigError):
        Policy.from_settings(settings)

def test_validate_policy_rejects_boolean_corroboration_threshold():
    settings = valid_settings()
    settings["corroboration"]["required_count"] = True

    with pytest.raises(PolicyConfigError):
        validate_policy(settings)

@pytest.mark.parametrize("threshold", [1, 3, 5])
def test_validate_policy_rejects_thresholds_other_than_two(threshold):
    settings = valid_settings()
    settings["corroboration"]["required_count"] = threshold

    with pytest.raises(
        PolicyConfigError,
        match="corroboration.required_count must be exactly 2",
    ):
        validate_policy(settings)

def test_policy_is_independent_of_original_settings():
    settings = valid_settings()
    policy = Policy.from_settings(settings)

    settings["corroboration"]["required_count"] = 99
    settings["membership"]["eligible_status"] = "INVITED"

    assert policy.required_count == 2
    assert policy.eligible_status == "ACTIVE"

def test_policy_rejects_mismatched_circle_id():
    settings = valid_settings()

    with pytest.raises(PolicyConfigError):
        Policy(
            circle_id="different_circle",
            policy_version=1,
            _settings=settings,
        )

def test_policy_rejects_mismatched_policy_version():
    settings = valid_settings()

    with pytest.raises(PolicyConfigError):
        Policy(
            circle_id=CIRCLE,
            policy_version=2,
            _settings=settings,
        )

@pytest.mark.parametrize(
    "section",
    ["membership", "corroboration", "timing", "proof"],
)
def test_validate_policy_rejects_malformed_sections(section):
    settings = valid_settings()
    settings[section] = "invalid"

    with pytest.raises(PolicyConfigError):
        validate_policy(settings)

