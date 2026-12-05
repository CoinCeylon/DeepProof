# Versioned policy: defaults, validation and a read-only policy object.
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Dict, Mapping


class PolicyConfigError(ValueError):
    pass


def default_policy(circle_id: str, policy_version: int = 1) -> Dict[str, Any]:
    settings = {
        "circle_id": circle_id,
        "policy_version": policy_version,
        "membership": {
            "eligible_status": "ACTIVE",
            "approval_permission": "APPROVE_MEMBERSHIP",
        },
        "corroboration": {
            "required_count": 2,
            "distinct_members_only": True,
            "requester_allowed": False,
            "expected_sender_allowed": False,
            "required_role": "MEMBER",
            "required_permission": "CORROBORATE_REQUEST",
            "conflict_rule": "CONCERN_BLOCKS",
        },
        "timing": {
            "corroboration_unlock_minutes": 5,
            "request_expiry_minutes": 10,
            "requester_can_request_early_corroboration": True,
            "shared_clock_required": True,
        },
        "proof": {
            "midnight_required": True,
            "fail_closed": True,
            "verification_mode": "REAL_MIDNIGHT",
        },
    }
    validate_policy(settings)
    return settings


def _is_pos_int(value: Any) -> bool:
    # Using `type(...) is int` instead of isinstance, because bool is a subclass of int and
    # True would otherwise pass as a threshold or duration of 1.
    return type(value) is int and value > 0


def validate_policy(settings: Mapping[str, Any]) -> None:
    if not isinstance(settings, Mapping):
        raise PolicyConfigError("Policy settings must be a mapping")

    errors = []
    try:
        # Make sure every required section is there and has the right shape.
        for section in ("membership", "corroboration", "timing", "proof"):
            if not isinstance(settings.get(section), Mapping):
                errors.append(f"{section} must be a dictionary")

        if errors:
            raise PolicyConfigError("; ".join(errors))

        if (
            not isinstance(settings.get("circle_id"), str)
            or not settings["circle_id"].strip()
        ):
            errors.append("circle_id must be a non-empty string")
        if not _is_pos_int(settings.get("policy_version")):
            errors.append("policy_version must be a positive integer")

        membership = settings["membership"]
        if membership.get("eligible_status") != "ACTIVE":
            errors.append("membership.eligible_status must be ACTIVE")
        if membership.get("approval_permission") not in ("APPROVE_MEMBERSHIP", "APPROVE_MEMBER"):
            errors.append("membership.approval_permission is unsupported")

        corr = settings["corroboration"]
        if (type(corr.get("required_count")) is not int or corr.get("required_count") != 2):
            errors.append("corroboration.required_count must be exactly 2")
        if corr.get("conflict_rule") != "CONCERN_BLOCKS":
            errors.append("corroboration.conflict_rule must be CONCERN_BLOCKS")
        if corr.get("required_role") not in ("MEMBER", "CORROBORATOR"):
            errors.append("corroboration.required_role is unsupported")
        if corr.get("required_permission") != "CORROBORATE_REQUEST":
            errors.append("corroboration.required_permission must be CORROBORATE_REQUEST")
        # These are fixed MVP rules, not settings a circle can change.
        if corr.get("distinct_members_only") is not True:
            errors.append("corroboration.distinct_members_only must be true")
        if corr.get("requester_allowed") is not False:
            errors.append("corroboration.requester_allowed must be false")
        if corr.get("expected_sender_allowed") is not False:
            errors.append("corroboration.expected_sender_allowed must be false")

        timing = settings["timing"]
        unlock = timing.get("corroboration_unlock_minutes")
        expiry = timing.get("request_expiry_minutes")
        if type(unlock) is not int or unlock != 5:
            errors.append("timing.corroboration_unlock_minutes must be integer 5")
        if type(expiry) is not int or expiry != 10:
            errors.append("timing.request_expiry_minutes must be integer 10")
        if timing.get("requester_can_request_early_corroboration") is not True:
            errors.append("timing.requester_can_request_early_corroboration must be true")
        if timing.get("shared_clock_required") is not True:
            errors.append("timing.shared_clock_required must be true")

        proof = settings["proof"]
        if proof.get("midnight_required") is not True:
            errors.append("proof.midnight_required must be true")
        if proof.get("fail_closed") is not True:
            errors.append("proof.fail_closed must be true")
        # Test fakes get injected through the test dependencies, never through policy settings.
        if proof.get("verification_mode") != "REAL_MIDNIGHT":
            errors.append("proof.verification_mode must be REAL_MIDNIGHT")
    except (KeyError, AttributeError, TypeError) as exc:
        errors.append(f"missing or malformed section: {exc!r}")
    if errors:
        raise PolicyConfigError("; ".join(errors))


def _freeze(value: Any) -> Any:
    # Recursively swap dicts for read-only mappings and lists for tuples.
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return value


def _thaw(value: Any) -> Any:
    # Reverse of _freeze: gives back plain, independent containers that json can serialise.
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


@dataclass(frozen=True)
class Policy:
    circle_id: str
    policy_version: int
    # Deeply read-only: the nested sections are MappingProxyType, so neither the dataclass
    # nor any nested section can be changed after creation (P20). compare=False keeps the
    # policy hashable, since (circle_id, policy_version) already identifies one immutable
    # snapshot.
    _settings: Mapping[str, Any] = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        settings = copy.deepcopy(_thaw(self._settings))

        validate_policy(settings)

        if settings["circle_id"] != self.circle_id:
            raise PolicyConfigError(
                "Policy circle_id does not match its settings"
            )

        if settings["policy_version"] != self.policy_version:
            raise PolicyConfigError(
                "Policy version does not match its settings"
            )

        object.__setattr__(self, "_settings", _freeze(settings))

    @classmethod
    def from_settings(cls, settings: Mapping[str, Any]) -> "Policy":
        independent_settings = _thaw(settings)
        validate_policy(independent_settings)

        return cls(
            circle_id=independent_settings["circle_id"],
            policy_version=independent_settings["policy_version"],
            _settings=independent_settings,
        )

    @property
    def settings(self) -> Dict[str, Any]:
        # Always a fresh plain copy, so callers can't change the stored policy.
        return _thaw(self._settings)

    @property
    def eligible_status(self) -> str:
        return self._settings["membership"]["eligible_status"]

    @property
    def approval_permission(self) -> str:
        return self._settings["membership"]["approval_permission"]

    @property
    def required_count(self) -> int:
        return self._settings["corroboration"]["required_count"]

    @property
    def required_corroborations(self) -> int:
        # Same threshold, under the name the request status service uses.
        return self.required_count

    @property
    def required_role(self) -> str:
        return self._settings["corroboration"]["required_role"]

    @property
    def required_permission(self) -> str:
        return self._settings["corroboration"]["required_permission"]

    @property
    def conflict_rule(self) -> str:
        return self._settings["corroboration"]["conflict_rule"]

    @property
    def unlock_minutes(self) -> int:
        return self._settings["timing"]["corroboration_unlock_minutes"]

    @property
    def expiry_minutes(self) -> int:
        return self._settings["timing"]["request_expiry_minutes"]

    @property
    def early_corroboration_allowed(self) -> bool:
        return self._settings["timing"]["requester_can_request_early_corroboration"]

    @property
    def distinct_members_only(self) -> bool:
        return self._settings["corroboration"]["distinct_members_only"]

    @property
    def requester_allowed(self) -> bool:
        return self._settings["corroboration"]["requester_allowed"]

    @property
    def expected_sender_allowed(self) -> bool:
        return self._settings["corroboration"]["expected_sender_allowed"]

    @property
    def midnight_required(self) -> bool:
        return self._settings["proof"]["midnight_required"]

    @property
    def fail_closed(self) -> bool:
        return self._settings["proof"]["fail_closed"]

    @property
    def verification_mode(self) -> str:
        return self._settings["proof"]["verification_mode"]

    @property
    def shared_clock_required(self) -> bool:
        return self._settings["timing"]["shared_clock_required"]

    def status_snapshot(self) -> Dict[str, Any]:
        # The fields the request status service needs, taken from this exact policy version.
        # Get the policy with get_request_policy_snapshot(request_id) so the request's own
        # version is used, never just the latest one.
        return {
            "policy_version": self.policy_version,
            "required_corroborations": self.required_count,
            "early_corroboration_allowed": self.early_corroboration_allowed,
        }

# Names used in the shared specification.
FamilyPolicy = Policy