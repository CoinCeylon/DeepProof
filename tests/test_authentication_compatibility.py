from types import SimpleNamespace
from fastapi import FastAPI, Depends, HTTPException
from fastapi.testclient import TestClient
import pytest
from request_management.app.services.request_api_dependencies import get_authenticated_user_id, get_authenticated_device_id
from request_management.app.services.authentication_compatibility import install_authentication

class FakeAuth:
    def __init__(self):
        self.calls = 0
        self.result = SimpleNamespace(user_id='alex', device_id='device_alex')
    def authenticate(self, request):
        self.calls += 1
        assert request.headers['authorization'] == 'Bearer controlled'
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

@pytest.fixture
def setup():
    app = FastAPI()
    @app.get('/protected')
    def protected(user=Depends(get_authenticated_user_id), device=Depends(get_authenticated_device_id)):
        return {'user':user,'device':device}
    auth = FakeAuth()
    install_authentication(app, auth)
    return app, TestClient(app), auth

HEADERS = {'Authorization':'Bearer controlled'}

def test_shared_identity(setup):
    _, client, auth = setup
    assert client.get('/protected', headers=HEADERS).json() == {'user':'alex','device':'device_alex'}
    assert auth.calls == 1
    auth.result = SimpleNamespace(user_id='mum', device_id='device_mum')
    assert client.get('/protected', headers=HEADERS).json() == {'user':'mum','device':'device_mum'}
    assert auth.calls == 2

@pytest.mark.parametrize('header',[None,'Basic abc','Bearer','Bearer a b'])
def test_missing_or_invalid_token(setup, header):
    _, client, auth = setup
    response = client.get('/protected', headers={} if header is None else {'Authorization':header})
    assert response.status_code == 401
    assert response.headers['WWW-Authenticate'] == 'Bearer'
    assert auth.calls == 0

@pytest.mark.parametrize('status',[401,403,503])
def test_authoritative_refusal(setup,status):
    _, client, auth = setup
    auth.result = HTTPException(status, detail={'code':'CONTROLLED_REFUSAL'})
    response = client.get('/protected',headers=HEADERS)
    assert response.status_code == status
    assert response.json()['detail']['code'] == 'CONTROLLED_REFUSAL'
    if status == 401:
        assert response.headers['WWW-Authenticate'] == 'Bearer'

@pytest.mark.parametrize('result',[None, SimpleNamespace(user_id='',device_id='d'), SimpleNamespace(user_id='u',device_id=None), RuntimeError('private diagnostic')])
def test_unavailable(setup,result):
    _, client, auth = setup
    auth.result = result
    response = client.get('/protected',headers=HEADERS)
    assert response.status_code == 503
    assert response.json()['detail']['code'] == 'AUTHENTICATION_UNAVAILABLE'
    assert 'private diagnostic' not in response.text

def test_duplicate_install(setup):
    app, _, auth = setup
    with pytest.raises(RuntimeError):
        install_authentication(app,auth)
