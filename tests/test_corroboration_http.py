import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse
from request_management.app.routers.corroborations import router, get_corroboration_acceptance, MAX_BODY_BYTES
from request_management.app.services.request_api_dependencies import get_authenticated_user_id, get_authenticated_device_id

@pytest.fixture
def setup(monkeypatch):
    from datetime import datetime, timezone
    from request_management.app.services import lifecycle_clock
    monkeypatch.setattr(lifecycle_clock, "_clock", lambda: datetime(2026,12,3,tzinfo=timezone.utc))
    app = FastAPI(); app.include_router(router)
    calls = []
    def accept(**kwargs):
        calls.append(kwargs)
        return JSONResponse({'test': 'delegated'}, status_code=201)
    app.dependency_overrides.update({get_authenticated_user_id: lambda:'user', get_authenticated_device_id:lambda:'device', get_corroboration_acceptance:lambda:accept})
    return app, TestClient(app), calls

def payload():
    return {'response':'SUPPORTS_REQUEST','proof':{'proof':'YWJj','circle_id':'circle','action':'CORROBORATE','request_id':'req_test','request_hash':'a'*64,'challenge_id':'ch_test','challenge_commitment':'b'*64,'policy_version':1,'response':'SUPPORTS_REQUEST'}}

URL='/api/requests/req_test/corroborations'

def test_delegates(setup):
    _, client, calls = setup
    assert client.post(URL,json=payload()).status_code == 201
    assert calls[0]['authenticated_user_id']=='user'
    assert calls[0]['authenticated_device_id']=='device'
    assert calls[0]['submission_id'].startswith('sub_')
    assert calls[0]['received_at'].isoformat() == '2026-12-03T00:00:00+00:00'
    assert client.post(URL,json=payload()).status_code == 201
    assert calls[0]['submission_id'] != calls[1]['submission_id']

@pytest.mark.parametrize('field,value,status', [('request_id','other',400),('response','RAISES_CONCERN',400),('action','CONFIRM',422),('policy_version',True,422),('request_hash','bad',422),('proof','',422),('user_id','spoof',422)])
def test_rejects(setup,field,value,status):
    _, client, calls = setup
    data=payload(); data['proof'][field]=value
    assert client.post(URL,json=data).status_code==status
    assert not calls

def test_authentication(setup):
    app,client,calls=setup
    del app.dependency_overrides[get_authenticated_user_id]
    assert client.post(URL,json=payload()).status_code==401
    assert client.post(URL,json=payload(),headers={'Authorization':'Bearer fake'}).status_code==503
    assert not calls

def test_unavailable(setup):
    app,client,calls=setup
    del app.dependency_overrides[get_corroboration_acceptance]
    assert client.post(URL,json=payload()).status_code==503
    assert not calls

def test_size(setup):
    _,client,calls=setup
    assert client.post(URL,content=b'x'*(MAX_BODY_BYTES+1),headers={'Content-Type':'application/json'}).status_code==413
    assert not calls

def test_invalid_adapter(setup):
    app,client,calls=setup
    app.dependency_overrides[get_corroboration_acceptance]=lambda:lambda **kw: {'accepted':True}
    assert client.post(URL,json=payload()).status_code==503

def test_openapi():
    from request_management.app.main import app
    paths=app.openapi()['paths']
    expected={'/api/receipts/verify':{'post'},'/api/requests':{'get','post'},'/api/requests/{requestId}':{'get'},'/api/requests/{requestId}/status':{'get'},'/api/requests/{requestId}/early-corroboration':{'post'},'/api/requests/{requestId}/cancel':{'post'},'/api/challenges/inbox':{'get'},'/api/challenges/{challengeId}':{'get'},'/api/requests/{request_id}/corroborations':{'post'},'/health':{'get'}}
    for path,methods in expected.items():
        assert methods <= paths[path].keys()
