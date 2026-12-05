import sqlite3
from unittest.mock import Mock
import pytest
from request_management.app.services.circle_identity_dependencies import CircleIdentityDependencies
from request_management.app.services.request_creation_dependencies import CreationDependencyError

@pytest.fixture
def setup():
    with sqlite3.connect(':memory:') as conn:
        conn.execute('BEGIN')
        lookup = Mock(return_value={'circleId':'c1','userId':'u1','memberId':'m1','status':'ACTIVE'})
        available = Mock(return_value=True)
        adapter = CircleIdentityDependencies(membership_lookup=lookup,current_trust=Mock(),historical_trust=Mock(),trusted_device_available=available)
        yield conn, lookup, available, adapter

def test_sender_available(setup):
    conn, lookup, available, adapter = setup
    assert adapter.sender_available(circle_id='c1',user_id='u1',connection=conn) is True
    lookup.assert_called_once_with(circle_id='c1',user_id='u1',connection=conn)
    available.assert_called_once_with(member_id='m1',circle_id='c1',connection=conn)
    assert conn.in_transaction

@pytest.mark.parametrize('record',[None,{'circleId':'c1','userId':'u1','memberId':'m1','status':'PENDING'}])
def test_inactive(setup,record):
    conn, lookup, available, adapter = setup
    lookup.return_value=record
    assert adapter.sender_available(circle_id='c1',user_id='u1',connection=conn) is False
    available.assert_not_called()

@pytest.mark.parametrize('field,value',[('circleId','c2'),('userId','u2'),('memberId',''),('status',None)])
def test_bad_binding(setup,field,value):
    conn, lookup, available, adapter = setup
    lookup.return_value[field]=value
    with pytest.raises(CreationDependencyError):
        adapter.sender_available(circle_id='c1',user_id='u1',connection=conn)
    available.assert_not_called()

@pytest.mark.parametrize('value',[None,1,'true'])
def test_unavailable(setup,value):
    conn, lookup, available, adapter = setup
    available.return_value=value
    with pytest.raises(CreationDependencyError):
        adapter.sender_available(circle_id='c1',user_id='u1',connection=conn)

def test_no_snapshot(setup):
    conn, lookup, available, adapter = setup
    conn.rollback()
    with pytest.raises(CreationDependencyError):
        adapter.sender_available(circle_id='c1',user_id='u1',connection=conn)
    lookup.assert_not_called()

from test_identity_verification_adapter import make_evidence

@pytest.mark.parametrize('historical',[True,False])
def test_receipt_circle_binding(setup,historical):
    conn, _, _, adapter = setup
    evidence = make_evidence('CONFIRMED')
    context = Mock()
    context.get_request_context.return_value = dict(evidence.signedPayload, circleId='c1')
    adapter.current_trust.return_value = True
    adapter.historical_trust.return_value = True
    verifier = adapter.receipt_trust_verifier(request_context=context,connection=conn)
    if historical:
        assert verifier.verify_historical(evidence=evidence) is True
        adapter.historical_trust.assert_called_once_with(device_id=evidence.signedPayload['deviceId'],circle_id='c1',checked_at=evidence.signedPayload['signedAt'],connection=conn)
    else:
        assert verifier.verify_current(evidence=evidence) is True
        adapter.current_trust.assert_called_once_with(device_id=evidence.signedPayload['deviceId'],circle_id='c1',connection=conn)
    context.get_request_context.return_value['requestHash']='bad'
    assert verifier.verify_current(evidence=evidence) is None
    assert conn.in_transaction


def test_schema_caller_rollback():
    from request_management.app.services.request_schema import initialize_request_schema
    with sqlite3.connect(':memory:') as conn:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN')
        initialize_request_schema(connection=conn)
        initialize_request_schema(connection=conn)
        assert conn.in_transaction
        conn.rollback()
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='requests'").fetchone() is None
