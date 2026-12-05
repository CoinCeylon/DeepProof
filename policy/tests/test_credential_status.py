from datetime import timedelta

import pytest

from app import database, clock

from policy.services.credential_status import (
    CredentialStatusService,
)

from .test_genuine_witness_proof import environment


def test_ready_credential(environment):
    store, credential, _, _ = environment

    service = CredentialStatusService(store)

    with database.transaction() as conn:
        result = service.get_status(
            connection=conn,
            member_id=credential["memberId"],
            checked_at=clock.now(),
        )

    assert result["status"] == "READY"
    assert result["ready"] is True
    assert result["credentialId"] == credential["credentialId"]

    assert set(result) == {
        "memberId",
        "status",
        "ready",
        "credentialId",
        "credentialVersion",
        "commitmentVersion",
        "expiresAt",
    }


def test_expired_credential(environment):
    store, credential, _, _ = environment

    with database.transaction() as conn:
        result = CredentialStatusService(store).get_status(
            connection=conn,
            member_id=credential["memberId"],
            checked_at=clock.now() + timedelta(hours=2),
        )

    assert result["status"] == "EXPIRED"
    assert result["ready"] is False


def test_unknown_membership(environment):
    store, _, _, _ = environment

    with database.transaction() as conn:
        result = CredentialStatusService(store).get_status(
            connection=conn,
            member_id="unknown_member",
            checked_at=clock.now(),
        )

    assert result["status"] == "INELIGIBLE"
    assert result["ready"] is False


def test_missing_witness(environment, monkeypatch):
    store, credential, _, _ = environment

    def unavailable(*args, **kwargs):
        raise RuntimeError("Witness unavailable")

    monkeypatch.setattr(store, "load", unavailable)

    with database.transaction() as conn:
        result = CredentialStatusService(store).get_status(
            connection=conn,
            member_id=credential["memberId"],
            checked_at=clock.now(),
        )

    assert result["status"] == "FAILED"
    assert result["ready"] is False


def test_status_requires_transaction(environment):
    store, credential, _, _ = environment

    conn = database.get_connection()

    try:
        with pytest.raises(RuntimeError):
            CredentialStatusService(store).get_status(
                connection=conn,
                member_id=credential["memberId"],
                checked_at=clock.now(),
            )
    finally:
        conn.close()
