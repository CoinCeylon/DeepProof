import sqlite3
from copy import deepcopy
import pytest
from request_management.app.models.receipt_verification import ReceiptEnvelope
from request_management.app.services.evidence_compatibility_service import (
    CorroborationCompatibilityAdapter, EvidenceCompatibilityError,
)
from request_management.app.services.finalisation_compatibility_service import (
    FinalisationCompatibilityAdapter, validate_finalisation_record, convert_direct_record,
)

RID = 'req_550e8400-e29b-41d4-a716-446655440000'
TIME = '2026-11-26T12:10:00Z'

@pytest.fixture
def conn():
    c = sqlite3.connect(':memory:')
    c.execute('BEGIN')
    try:
        yield c
    finally:
        c.rollback()
        c.close()


def final_record(outcome='UNVERIFIED', reason='NO_CORROBORATION'):
    return dict(requestId=RID, requestHash='a'*64, outcome=outcome,
                reasonCode=reason, policyVersion=1, isFinal=True, finalisedAt=TIME)


def direct_record(decision='CONFIRMED'):
    return dict(signedPayload=dict(version=1, requestId=RID, requestHash='a'*64,
        requesterId='alex', expectedSenderId='mum', deviceId='device_mum',
        decision=decision, challengeId='ch_550e8400-e29b-41d4-a716-446655440000',
        challengeCommitment='b'*64, policyVersion=1, expiresAt=TIME,
        signedAt='2026-11-26T12:06:00Z'), signature='controlled-signature',
        receivedAt='2026-11-26T12:06:01Z', acceptedAt='2026-11-26T12:06:02Z',
        policyDecisionId='policy_direct')


def corroboration_record():
    r = direct_record('CORROBORATED')
    r['signedPayload'].update(corroboratorId='member_dilini', response='SUPPORTS_REQUEST', deviceId='device_dilini')
    r.update(verified=True, eligible=True, policyDecisionId='policy_corroborator')
    return r


def envelope(r, evidence=()):
    return ReceiptEnvelope.model_validate(dict(receipt=dict(version=1,
        receiptId='rcpt_550e8400-e29b-41d4-a716-446655440000',
        **{k:r[k] for k in ('requestId','requestHash','outcome','reasonCode','policyVersion')},
        createdAt=r['finalisedAt'], evidence=list(evidence)), salt='c'*64,
        cardano=dict(network='preprod', metadataLabel=2026, commitment=None, txHash=None, status='PENDING')))


def adapter(conn, final, direct=None, corroborations=()):
    def lookup(value):
        def read(request_id, connection=None):
            assert request_id == RID and connection is conn and conn.in_transaction
            return value
        return read
    return FinalisationCompatibilityAdapter(finalisation_lookup=lookup(final),
        sender_lookup=lookup(direct), corroborations=CorroborationCompatibilityAdapter(
            verified_lookup=lookup(list(corroborations))))


@pytest.mark.parametrize('field,value', [('requestId','invalid'),('requestHash','bad'),
    ('policyVersion',True),('policyVersion',0),('isFinal',False),('isFinal',1),
    ('finalisedAt','2026-02-30T12:10:00Z'),('outcome',[]),('outcome','UNKNOWN'),
    ('reasonCode','AWAITING_RESPONSES'),('reasonCode',None)])
def test_invalid_finalisation(field,value):
    r=final_record(); r[field]=value
    with pytest.raises(EvidenceCompatibilityError):
        validate_finalisation_record(r,request_id=RID)

@pytest.mark.parametrize('field', list(final_record()))
def test_missing_finalisation_field(field):
    r=final_record(); del r[field]
    with pytest.raises(EvidenceCompatibilityError):
        validate_finalisation_record(r,request_id=RID)

@pytest.mark.parametrize('decision',['CONFIRMED','REJECTED'])
def test_direct_conversion(decision):
    r=direct_record(decision)
    e=convert_direct_record(r,request_id=RID)
    assert e.model_dump()==r
    e.signedPayload['decision']='changed'
    assert r['signedPayload']['decision']==decision

@pytest.mark.parametrize('field,value',[('signature',' '),('policyDecisionId',' '),
    ('acceptedAt',TIME),('receivedAt','2026-11-26T12:05:00Z')])
def test_invalid_direct(field,value):
    r=direct_record(); r[field]=value
    with pytest.raises(EvidenceCompatibilityError):
        convert_direct_record(r,request_id=RID)


def test_empty_final_receipt(conn):
    r=final_record(); a=adapter(conn,r)
    assert a.check_outcome_consistency(envelope(r),connection=conn) is True
    assert a.get_final_outcome(request_id=RID,connection=conn).is_final is True
    assert conn.in_transaction


def test_missing_finalisation(conn):
    a=adapter(conn,None)
    assert a.get_final_outcome(request_id=RID,connection=conn) is None
    assert a.check_outcome_consistency(envelope(final_record()),connection=conn) is False

@pytest.mark.parametrize('decision,outcome,reason', [('CONFIRMED','DIRECTLY_AUTHORISED','SENDER_CONFIRMED'),('REJECTED','REJECTED','SENDER_REJECTED')])
def test_direct_receipt(conn,decision,outcome,reason):
    r=final_record(outcome,reason); d=direct_record(decision)
    a=adapter(conn,r,d)
    assert a.check_outcome_consistency(envelope(r,[d]),connection=conn) is True
    assert a.check_outcome_consistency(envelope(r),connection=conn) is False
    altered=deepcopy(d); altered['signature']='substituted'
    assert a.check_outcome_consistency(envelope(r,[altered]),connection=conn) is False


def test_corroboration_receipt(conn):
    r=final_record('CORROBORATED_NOT_AUTHORISED','THRESHOLD_MET'); c=corroboration_record()
    portable={k:v for k,v in c.items() if k not in ('verified','eligible')}
    a=adapter(conn,r,corroborations=[c])
    assert a.check_outcome_consistency(envelope(r,[portable]),connection=conn) is True
    assert a.check_outcome_consistency(envelope(r),connection=conn) is False


def test_extra_evidence(conn):
    r=final_record(); a=adapter(conn,r)
    assert a.check_outcome_consistency(envelope(r,[direct_record()]),connection=conn) is False

@pytest.mark.parametrize('field,value',[('requestHash','d'*64),('policyVersion',2),
    ('createdAt','2026-11-26T12:10:01Z'),('reasonCode','THRESHOLD_NOT_MET'),('outcome','REJECTED')])
def test_receipt_mismatch(conn,field,value):
    r=final_record(); e=envelope(r); setattr(e.receipt,field,value)
    assert adapter(conn,r).check_outcome_consistency(e,connection=conn) is False


def test_duplicate_policy_id(conn):
    d=direct_record(); c=corroboration_record(); c['policyDecisionId']=d['policyDecisionId']
    with pytest.raises(EvidenceCompatibilityError):
        adapter(conn,final_record(),d,[c]).get_complete_evidence(request_id=RID,connection=conn)


def test_lookup_failure(conn):
    def fail(*args,**kwargs):
        raise sqlite3.OperationalError('controlled failure')
    a=FinalisationCompatibilityAdapter(finalisation_lookup=fail,sender_lookup=fail,
        corroborations=CorroborationCompatibilityAdapter(verified_lookup=fail))
    with pytest.raises(sqlite3.OperationalError):
        a.check_outcome_consistency(envelope(final_record()),connection=conn)
    assert conn.in_transaction


def test_inactive_connection(conn):
    conn.rollback()
    with pytest.raises(EvidenceCompatibilityError):
        adapter(conn,final_record()).get_finalisation(request_id=RID,connection=conn)
