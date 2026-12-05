"""Controlled independent integration tests, no teammate implementation imports."""
import asyncio
import sqlite3
import pytest
from request_management.app.models.receipt_verification import CardanoVerificationResult
from request_management.app.services.receipt_verification_service import ReceiptVerificationService, UnavailableVerificationDependencies
from request_management.app.services.authoritative_verification_dependencies import AuthoritativeVerificationDependencies
from test_finalisation_compatibility import conn, adapter, envelope, final_record, direct_record


class CardanoStub:
    async def verify_commitment(self, envelope):
        return CardanoVerificationResult(cardanoCommitmentValid=None, status='PENDING',
            network='preprod', metadataLabel=2026, txHash=None,
            computedCommitment=None, onChainCommitment=None, errorCode=None)


@pytest.mark.parametrize('value,expected', [(True,True),(False,False),(None,None),(1,None),('true',None)])
def test_historical_policy_result(conn, value, expected):
    r = final_record('DIRECTLY_AUTHORISED','SENDER_CONFIRMED')
    d = direct_record()
    calls = []
    def historical(e, evidence, *, connection):
        assert connection is conn and conn.in_transaction
        assert evidence.policyDecisionId == d['policyDecisionId']
        calls.append(1)
        return value
    deps = AuthoritativeVerificationDependencies(connection=conn, finalisation=adapter(conn,r,d),
        base=UnavailableVerificationDependencies(), historical_check=historical)
    result = asyncio.run(ReceiptVerificationService(dependencies=deps, cardano_client=CardanoStub()).verify_receipt(envelope(r,[d])))
    assert result.historicalAcceptanceValid is expected
    assert result.outcomeConsistencyValid is True
    assert result.signatureValid is None
    assert calls == [1] and conn.in_transaction


@pytest.mark.parametrize('mode,expected', [('missing_policy',None),('substitution',False),('policy_error',None),('missing_evidence',False)])
def test_acceptance_failures(conn, mode, expected):
    r = final_record('DIRECTLY_AUTHORISED','SENDER_CONFIRMED')
    d = direct_record()
    uploaded = direct_record()
    if mode == 'substitution':
        uploaded['signature'] = 'substituted'
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError('controlled failure')
    deps = AuthoritativeVerificationDependencies(connection=conn,
        finalisation=adapter(conn,r,None if mode=='missing_evidence' else d),
        base=UnavailableVerificationDependencies(), historical_check=fail if mode=='policy_error' else None)
    result = asyncio.run(ReceiptVerificationService(dependencies=deps, cardano_client=CardanoStub()).verify_receipt(envelope(r,[uploaded])))
    assert result.historicalAcceptanceValid is expected
    assert result.outcomeConsistencyValid is (mode not in ('substitution','missing_evidence'))
    assert conn.in_transaction


def test_empty_final_receipt(conn):
    r = final_record()
    deps = AuthoritativeVerificationDependencies(connection=conn, finalisation=adapter(conn,r), base=UnavailableVerificationDependencies())
    result = asyncio.run(ReceiptVerificationService(dependencies=deps, cardano_client=CardanoStub()).verify_receipt(envelope(r)))
    assert result.historicalAcceptanceValid is None
    assert result.outcomeConsistencyValid is True
    assert conn.in_transaction


def test_inactive_snapshot(conn):
    r = final_record()
    deps = AuthoritativeVerificationDependencies(connection=conn, finalisation=adapter(conn,r), base=UnavailableVerificationDependencies())
    conn.rollback()
    result = asyncio.run(ReceiptVerificationService(dependencies=deps, cardano_client=CardanoStub()).verify_receipt(envelope(r)))
    assert result.outcomeConsistencyValid is None
    assert not conn.in_transaction
