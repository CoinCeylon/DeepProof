from unittest.mock import Mock
import pytest
from app import database
from app.integrated_database import initialize_integrated_database
from app.cardano_client import CardanoUnavailableError, CardanoConflictError
from decisions.durable_receipt_recovery import DurableReceiptTrigger, AuthoritativeReceiptRecoverySource
from decisions.receipt_trigger import trigger_receipt_after_commit
from legacy_receipt_fixtures import make_finalisation, make_valid_envelope, REQUEST_ID

@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'recovery.db')
    initialize_integrated_database()
    f = make_finalisation()
    with database.transaction() as conn:
        conn.execute('INSERT INTO finalisations VALUES (?,?,?,?,?,?,?)', (REQUEST_ID,f['requestHash'],f['outcome'],f['reasonCode'],f['policyVersion'],1,f['finalisedAt']))
    return AuthoritativeReceiptRecoverySource()

@pytest.mark.parametrize('error,eligible', [(CardanoUnavailableError('temporary',retryable=True),True),(CardanoConflictError('conflict'),False),(RuntimeError('unknown'),False)])
def test_failure_persists(source,error,eligible):
    service=Mock()
    service.create_receipt_for_request.side_effect=error
    assert source.get_pending_receipt_request_ids()==[REQUEST_ID]
    trigger_receipt_after_commit(request_id=REQUEST_ID,receipt_service=DurableReceiptTrigger(service))
    assert AuthoritativeReceiptRecoverySource().get_pending_receipt_request_ids()==([REQUEST_ID] if eligible else [])
    if not eligible:
        trigger_receipt_after_commit(request_id=REQUEST_ID,receipt_service=DurableReceiptTrigger(service))
        assert service.create_receipt_for_request.call_count==1

@pytest.mark.parametrize('status,eligible',[('CONFIRMED',False),('PENDING',True),('FAILED',False),('UNAVAILABLE',False)])
def test_registration_state(source,status,eligible):
    service=Mock()
    envelope=make_valid_envelope(REQUEST_ID)
    envelope['cardano']['status']=status
    service.create_receipt_for_request.return_value=envelope
    result=trigger_receipt_after_commit(request_id=REQUEST_ID,receipt_service=DurableReceiptTrigger(service))
    assert result['status']=='TRIGGERED'
    assert source.get_pending_receipt_request_ids()==([REQUEST_ID] if eligible else [])

def test_interrupted_claim_is_not_retried(source):
    with database.transaction() as conn:
        conn.execute("INSERT INTO receipt_recovery(request_id,state,status) VALUES (?, 'IN_PROGRESS','IN_PROGRESS')",(REQUEST_ID,))
    assert source.get_pending_receipt_request_ids()==[]
    service=Mock()
    trigger_receipt_after_commit(request_id=REQUEST_ID,receipt_service=DurableReceiptTrigger(service))
    service.create_receipt_for_request.assert_not_called()
