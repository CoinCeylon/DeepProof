import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app import database, clock, device_registry, membership_service, demo_auth, demo_controls

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'controls.db')
    monkeypatch.setenv('DEEPPROOF_DEMO_AUTH', '1')
    clock.reset_time()
    device_registry.provision_demo_devices()
    membership_service.provision_demo_memberships(admin_user_id='alex', grant_suspend=True)
    service = demo_auth.DemoAuthenticationService()
    app = FastAPI()
    app.include_router(demo_auth.create_demo_router(service))
    app.include_router(demo_controls.create_controls_router(service))
    yield TestClient(app)
    clock.reset_time()

def auth(client, user='mum', device='device_mum_01'):
    r = client.post('/api/demo/session', json={'userId':user,'deviceId':device})
    assert r.status_code == 200
    return {'Authorization': 'Bearer '+r.json()['accessToken']}

def test_choices(client):
    data = client.get('/api/demo/identities').json()
    assert len(data['identities']) == 5
    assert all(set(d)=={'userId','fullName','deviceId','deviceName'} for d in data['identities'])

def test_disabled(client, monkeypatch):
    monkeypatch.delenv('DEEPPROOF_DEMO_AUTH')
    assert client.get('/api/demo/identities').status_code == 503

def test_circle_auth(client):
    assert client.get('/api/demo/circle').status_code == 401
    assert client.get('/api/time').status_code == 401
    assert client.get('/api/demo/circle', headers={'Authorization':'Bearer fake'}).status_code == 401

def test_circle_data(client):
    data = client.get('/api/demo/circle',headers=auth(client)).json()
    assert len(data['members']) == 4 and len(data['devices']) == 5
    assert data['currentUserId']=='mum' and data['canAdvanceTime'] is False
    assert all('privateKey' not in d and 'publicKey' not in d for d in data['devices'])

def test_other_owner_refused(client):
    r = client.post('/api/devices/device_alex_01/compromise',headers=auth(client))
    assert r.status_code==403
    assert device_registry.is_device_trusted_now('device_alex_01')

def test_persisted_compromise(client):
    h = auth(client)
    before = clock.now()
    clock.advance_time(2)
    r = client.post('/api/devices/device_mum_02/compromise',headers=h)
    assert r.status_code==200 and r.json()['changed'] is True
    assert r.json()['sessionInvalidated'] is False
    assert device_registry.is_device_trusted_at('device_mum_02',before)
    assert not device_registry.is_device_trusted_now('device_mum_02')
    assert client.post('/api/devices/device_mum_02/compromise',headers=h).json()['changed'] is False
    assert len(client.get('/api/demo/identities').json()['identities'])==4
    refreshed=client.get('/api/demo/circle',headers=h).json()['devices']
    assert next(d for d in refreshed if d['deviceId']=='device_mum_02')['status']=='COMPROMISED'
    assert next(d for d in refreshed if d['deviceId']=='device_mum_01')['trustedNow'] is True

def test_self_compromise(client):
    h=auth(client)
    clock.advance_time(2)
    r=client.post('/api/devices/device_mum_01/compromise',headers=h)
    assert r.status_code==200 and r.json()['sessionInvalidated'] is True
    assert client.get('/api/demo/circle',headers=h).status_code==403
    assert client.get('/api/demo/circle',headers=auth(client,device='device_mum_02')).status_code==200

def test_time_one_minute(client):
    h = auth(client, 'alex', 'device_alex_01')
    before = clock.now()

    response = client.post(
        '/api/demo/time/advance',
        headers=h,
        json={'minutes': 1},
    )

    assert response.status_code == 200
    assert response.json()['simulated'] is True
    assert (clock.now() - before).total_seconds() >= 60


def test_time_admin(client):
    h=auth(client,'alex','device_alex_01')
    before=clock.now()
    assert client.post('/api/demo/time/advance',headers=h,json={'minutes':5}).status_code==200
    assert (clock.now()-before).total_seconds()>=300
    assert client.post('/api/demo/time/advance',headers=h,json={'minutes':10}).status_code==200
    assert (clock.now()-before).total_seconds()>=900
    assert client.get('/api/time',headers=h).status_code==200

@pytest.mark.parametrize('minutes', [1, 5, 10])
def test_time_nonadmin(client, minutes):
    assert client.post(
        '/api/demo/time/advance',
        headers=auth(client),
        json={'minutes': minutes},
    ).status_code == 403


@pytest.mark.parametrize('minutes', [1, 5, 10])
def test_time_unauthenticated(client, minutes):
    assert client.post(
        '/api/demo/time/advance',
        json={'minutes': minutes},
    ).status_code == 401

@pytest.mark.parametrize('minutes',[0,2,15,-5,True,'5'])
def test_time_invalid(client,minutes):
    assert client.post('/api/demo/time/advance',headers=auth(client,'alex','device_alex_01'),json={'minutes':minutes}).status_code==422
