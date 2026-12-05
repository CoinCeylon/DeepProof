"""Historical credential timestamp compatibility tests."""

from datetime import datetime, timezone

import pytest

from app import credential_registry as registry


def _instant(value):
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


def _record(
    *,
    created="2026-12-03T10:00:00Z",
    expires="2026-12-04T10:00:00Z",
    revoked=None,
):
    return {
        "credentialId": "cred_synthetic",
        "memberId": "member_synthetic",
        "credentialCommitment": "a" * 64,
        "commitmentVersion": 1,
        "credentialVersion": 1,
        "status": (
            "REVOKED"
            if revoked is not None
            else "ACTIVE"
        ),
        "createdAt": created,
        "expiresAt": expires,
        "revokedAt": revoked,
    }


@pytest.mark.parametrize(
    "observed, expected",
    [
        ("2026-12-03T09:59:59.999999Z", False),
        ("2026-12-03T10:00:00Z", True),
        ("2026-12-03T10:00:00.000001Z", True),
        ("2026-12-04T09:59:59.999999Z", True),
        ("2026-12-04T10:00:00Z", False),
        ("2026-12-04T10:00:00.000001Z", False),
    ],
)
def test_legacy_credential_precise_observation(
    observed,
    expected,
):
    assert registry._valid_at(
        _record(),
        _instant(observed),
    ) is expected


@pytest.mark.parametrize(
    "observed, expected",
    [
        ("2026-12-03T09:59:59.999999Z", False),
        ("2026-12-03T10:00:00Z", False),
        ("2026-12-03T10:00:00.499999Z", False),
        ("2026-12-03T10:00:00.500000Z", True),
        ("2026-12-03T10:00:00.500001Z", True),
    ],
)
def test_precise_credential_issuance_boundary(
    observed,
    expected,
):
    record = _record(
        created="2026-12-03T10:00:00.500000Z",
    )

    assert registry._valid_at(
        record,
        _instant(observed),
    ) is expected


@pytest.mark.parametrize(
    "observed, expected",
    [
        ("2026-12-03T11:00:00Z", True),
        ("2026-12-03T11:00:00.499999Z", True),
        ("2026-12-03T11:00:00.500000Z", False),
        ("2026-12-03T11:00:00.500001Z", False),
    ],
)
def test_precise_credential_revocation_boundary(
    observed,
    expected,
):
    record = _record(
        revoked="2026-12-03T11:00:00.500000Z",
    )

    assert registry._valid_at(
        record,
        _instant(observed),
    ) is expected


@pytest.mark.parametrize(
    "observed, expected",
    [
        ("2026-12-04T10:00:00Z", True),
        ("2026-12-04T10:00:00.499999Z", True),
        ("2026-12-04T10:00:00.500000Z", False),
        ("2026-12-04T10:00:00.500001Z", False),
    ],
)
def test_precise_credential_expiry_boundary(
    observed,
    expected,
):
    record = _record(
        expires="2026-12-04T10:00:00.500000Z",
    )

    assert registry._valid_at(
        record,
        _instant(observed),
    ) is expected


def test_missing_credential_not_valid():
    assert registry._valid_at(
        None,
        _instant("2026-12-03T10:00:00Z"),
    ) is False


def test_mixed_timestamp_ordering():
    legacy = registry._parse_timestamp(
        "2026-12-03T10:00:00Z"
    )

    precise = registry._parse_timestamp(
        "2026-12-03T10:00:00.500000Z"
    )

    assert legacy < precise


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-03T10:00:00",
        "2026-12-03T10:00:00+00:00",
        "2026-12-03T10:00:00.5Z",
        "invalid",
        None,
    ],
)
def test_noncanonical_persisted_timestamp_refused(
    value,
):
    with pytest.raises(
        registry.CredentialHistoryUnavailable
    ):
        registry._parse_timestamp(value)


def test_credential_validity_api_preserves_precision(
    monkeypatch,
):
    record = _record(
        revoked="2026-12-03T11:00:00.500000Z",
    )

    monkeypatch.setattr(
        registry,
        "get_credential_by_id",
        lambda credential_id, connection=None: record,
    )

    connection = object()

    assert registry.is_credential_valid_at(
        record["credentialId"],
        _instant("2026-12-03T11:00:00.499999Z"),
        connection=connection,
    )

    assert not registry.is_credential_valid_at(
        record["credentialId"],
        _instant("2026-12-03T11:00:00.500000Z"),
        connection=connection,
    )


def test_member_lookup_api_preserves_precision(
    monkeypatch,
):
    record = _record(
        revoked="2026-12-03T11:00:00.500000Z",
    )

    monkeypatch.setattr(
        registry,
        "get_member_credential_history",
        lambda member_id, connection=None: [record],
    )

    connection = object()

    assert registry.get_member_credential_at(
        record["memberId"],
        _instant("2026-12-03T11:00:00.499999Z"),
        connection=connection,
    ) == record

    assert registry.get_member_credential_at(
        record["memberId"],
        _instant("2026-12-03T11:00:00.500000Z"),
        connection=connection,
    ) is None
