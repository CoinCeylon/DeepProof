import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app import database, device_registry, membership_service, demo_auth, clock

@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'auth.db')
    monkeypatch.setenv('DEEPPROOF_DEMO_AUTH', '1')
    device_registry.provision_demo_devices()
    membership_service.provision_demo_memberships(admin_user_id='alex', grant_suspend=True)
    service = demo_auth.DemoAuthenticationService()
    app = FastAPI()
    app.include_router(demo_auth.create_demo_router(service))
    return TestClient(app), service

def select(client, user='mum', device='device_mum_01', headers=None):
    return client.post('/api/demo/session', json={'userId':user,'deviceId':device}, headers=headers)

def auth(token):
    return {'Authorization': 'Bearer '+token}

def test_demo_disabled(demo, monkeypatch):
    monkeypatch.delenv('DEEPPROOF_DEMO_AUTH')
    assert select(demo[0]).status_code == 503

def test_session_roundtrip(demo):
    client, _ = demo
    data = select(client).json()
    assert data['simulated'] is True
    assert client.get('/api/demo/session', headers=auth(data['accessToken'])).json() == {'userId':'mum','deviceId':'device_mum_01','simulated':True}

def test_missing_token(demo):
    assert demo[0].get('/api/demo/session').status_code == 401

def test_forged_token(demo):
    assert demo[0].get('/api/demo/session',headers=auth('fake')).status_code == 401

def test_wrong_owner(demo):
    assert select(demo[0], 'alex').status_code == 403

def test_unknown_user(demo):
    assert select(demo[0], 'unknown').status_code == 403

def test_unknown_device(demo):
    assert select(demo[0], device='unknown').status_code == 403

def test_mum_tablet(demo):
    assert select(demo[0], device='device_mum_02').status_code == 200

def test_switch_revokes_old(demo):
    client,_ = demo
    old = select(client).json()['accessToken']
    new = select(client,'alex','device_alex_01',auth(old)).json()['accessToken']
    assert client.get('/api/demo/session',headers=auth(old)).status_code == 401
    assert client.get('/api/demo/session',headers=auth(new)).json()['userId'] == 'alex'

def test_logout(demo):
    client,_ = demo
    token = select(client).json()['accessToken']
    assert client.delete('/api/demo/session',headers=auth(token)).status_code == 200
    assert client.get('/api/demo/session',headers=auth(token)).status_code == 401

def test_expiry(demo, monkeypatch):
    client,_ = demo
    token = select(client).json()['accessToken']
    original = demo_auth.time.monotonic()
    monkeypatch.setattr(demo_auth.time, 'monotonic', lambda: original + 3601)
    assert client.get('/api/demo/session',headers=auth(token)).status_code == 401

def test_compromised_session(demo):
    client,_ = demo
    token = select(client).json()['accessToken']
    clock.advance_time(2)
    try:
        device_registry.mark_device_compromised('device_mum_01','mum')
        assert client.get('/api/demo/session',headers=auth(token)).status_code == 403
        assert select(client).status_code == 403
    finally:
        clock.reset_time()

def test_dependency_failure(demo, monkeypatch):
    import sqlite3
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError('unavailable')
    monkeypatch.setattr(database,'get_connection',fail)
    assert select(demo[0]).status_code == 503
