"""Regression tests for persisted acceptance precision."""

import ast

from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import clock


@pytest.fixture
def acceptance_binding():
    # Exercise the exact production validation block.
    # This is a focused unit test, not an end-to-end proof test.
    source_path = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "corroboration_history_store.py"
    )

    tree = ast.parse(
        source_path.read_text(encoding="utf-8-sig")
    )

    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "validate_corroboration_history"
    )

    start = next(
        index
        for index, node in enumerate(function.body)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name)
            and target.id == "precise_acceptance"
            for target in node.targets
        )
    )

    block = ast.Module(
        body=function.body[start:start + 2],
        type_ignores=[],
    )

    compiled = compile(
        ast.fix_missing_locations(block),
        str(source_path),
        "exec",
    )

    def validate(persisted, precise, portable):
        namespace = {
            "clock": clock,
            "record": SimpleNamespace(
                accepted_at=persisted
            ),
            "observations": {
                "acceptanceObservedAt": precise
            },
            "evidence": {
                "acceptedAt": portable
            },
        }

        exec(compiled, namespace)

        return namespace["precise_acceptance"]

    return validate


@pytest.fixture
def timestamps():
    precise = (
        clock.now()
        - timedelta(seconds=10)
    ).replace(microsecond=456789)

    return (
        precise,
        precise.replace(microsecond=0),
        clock.format_timestamp(precise),
    )


def test_persisted_whole_second_is_supported(
    acceptance_binding,
    timestamps,
):
    precise, persisted, portable = timestamps

    assert acceptance_binding(
        persisted,
        precise,
        portable,
    ) == precise


def test_exact_precise_acceptance_is_supported(
    acceptance_binding,
    timestamps,
):
    precise, _, portable = timestamps

    assert acceptance_binding(
        precise,
        precise,
        portable,
    ) == precise


def test_different_persisted_second_is_rejected(
    acceptance_binding,
    timestamps,
):
    precise, persisted, portable = timestamps

    with pytest.raises(
        ValueError,
        match="Policy acceptance timestamp mismatch",
    ):
        acceptance_binding(
            persisted + timedelta(seconds=1),
            precise,
            portable,
        )


def test_different_portable_second_is_rejected(
    acceptance_binding,
    timestamps,
):
    precise, persisted, _ = timestamps

    with pytest.raises(
        ValueError,
        match="Policy acceptance timestamp mismatch",
    ):
        acceptance_binding(
            persisted,
            precise,
            clock.format_timestamp(
                precise + timedelta(seconds=1)
            ),
        )


def test_unrelated_precise_timestamp_is_rejected(
    acceptance_binding,
    timestamps,
):
    precise, _, portable = timestamps

    with pytest.raises(
        ValueError,
        match="Policy acceptance timestamp mismatch",
    ):
        acceptance_binding(
            precise.replace(microsecond=123456),
            precise,
            portable,
        )


def test_credential_validation_uses_precise_acceptance():
    path = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "corroboration_history_store.py"
    )

    tree = ast.parse(
        path.read_text(encoding="utf-8-sig")
    )

    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "require_historical_credential"
    ]

    assert len(calls) == 1

    accepted_at = next(
        keyword.value
        for keyword in calls[0].keywords
        if keyword.arg == "accepted_at"
    )

    assert isinstance(accepted_at, ast.Name)
    assert accepted_at.id == "precise_acceptance"
