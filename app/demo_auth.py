"""Explicitly opt-in, local-only simulated authentication (not real login)."""
import hashlib
import os
import secrets
import sqlite3
import time
from dataclasses import dataclass
from threading import RLock
from contextlib import closing
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from app import database, device_registry, membership_service

CIRCLE_ID = 'circle_perera'
DEMO_USERS = frozenset(('alex', 'mum', 'dilini', 'kamal'))
TTL_SECONDS = 3600
MAX_SESSIONS = 256

@dataclass(frozen=True)
class DemoIdentity:
    user_id: str
    device_id: str

class SessionSelection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    userId: str
    deviceId: str

def _error(status, code, message):
    return HTTPException(status_code=status, detail={'code': code, 'message': message})

def _enabled():
    if os.environ.get('DEEPPROOF_DEMO_AUTH') != '1':
        raise _error(503, 'INTEGRATION_PENDING', 'Local demo authentication is disabled')

def _bearer(request):
    value = request.headers.get('authorization', '')
    scheme, _, token = value.partition(' ')
    if scheme.lower() != 'bearer' or not token or len(token) > 256 or any(c.isspace() for c in token):
        raise _error(401, 'UNAUTHENTICATED', 'Valid demo session required')
    return token

def _digest(token):
    return hashlib.sha256(token.encode('utf-8')).digest()

def _validate(identity):
    if identity.user_id not in DEMO_USERS:
        raise _error(403, 'DEMO_IDENTITY_REFUSED', 'Unknown demo user')
    try:
        with closing(database.get_connection()) as conn:
            conn.execute('BEGIN')
            if not membership_service.is_circle_member(CIRCLE_ID, identity.user_id, conn):
                raise _error(403, 'DEMO_IDENTITY_REFUSED', 'Active membership required')
            if not device_registry.device_belongs_to_user(identity.device_id, identity.user_id, conn):
                raise _error(403, 'DEMO_IDENTITY_REFUSED', 'Device ownership mismatch')
            if not device_registry.is_device_trusted_now(identity.device_id, conn):
                raise _error(403, 'DEVICE_NOT_TRUSTED', 'Trusted device required')
    except (sqlite3.Error, device_registry.DeviceRegistryError) as exc:
        raise _error(503, 'DEPENDENCY_UNAVAILABLE', 'Identity dependency unavailable') from exc

class DemoAuthenticationService:
    """Identity factory can be Person 3's exact AuthenticatedIdentity class."""
    def __init__(self, identity_factory=DemoIdentity):
        self.identity_factory = identity_factory
        self._sessions = {}
        self._lock = RLock()

    def create_session(self, user_id, device_id, previous_token=None):
        _enabled()
        identity = DemoIdentity(user_id, device_id)
        _validate(identity)
        token = secrets.token_urlsafe(32)
        with self._lock:
            current = time.monotonic()
            self._sessions = {k: v for k, v in self._sessions.items() if v[1] > current}
            if previous_token:
                self._sessions.pop(_digest(previous_token), None)
            if len(self._sessions) >= MAX_SESSIONS:
                raise _error(503, 'SESSION_CAPACITY', 'Demo session capacity reached')
            self._sessions[_digest(token)] = (identity, current + TTL_SECONDS)
        return token

    def authenticate(self, request):
        _enabled()
        key = _digest(_bearer(request))
        with self._lock:
            entry = self._sessions.get(key)
            if entry is None or entry[1] <= time.monotonic():
                self._sessions.pop(key, None)
                raise _error(401, 'UNAUTHENTICATED', 'Session missing or expired')
        identity = entry[0]
        _validate(identity)
        # Recheck revocation/expiry after reading the database.
        with self._lock:
            if self._sessions.get(key) != entry or entry[1] <= time.monotonic():
                raise _error(401, 'UNAUTHENTICATED', 'Session missing or expired')
        return self.identity_factory(user_id=identity.user_id, device_id=identity.device_id)

    def revoke(self, request):
        _enabled()
        with self._lock:
            self._sessions.pop(_digest(_bearer(request)), None)

    def clear(self):
        with self._lock:
            self._sessions.clear()


def create_demo_router(service):
    router = APIRouter(prefix='/api/demo', tags=['Simulated authentication'])

    @router.post('/session')
    def select_identity(selection: SessionSelection, request: Request):
        previous = _bearer(request) if request.headers.get('authorization') else None
        token = service.create_session(selection.userId, selection.deviceId, previous)
        return {'accessToken': token, 'tokenType': 'Bearer', 'expiresIn': TTL_SECONDS,
                'userId': selection.userId, 'deviceId': selection.deviceId, 'simulated': True}

    @router.get('/session')
    def current_identity(request: Request):
        identity = service.authenticate(request)
        return {'userId': identity.user_id, 'deviceId': identity.device_id, 'simulated': True}

    @router.delete('/session')
    def end_session(request: Request):
        service.revoke(request)
        return {'signedOut': True}

    return router


def create_demo_authentication():
    """Call only in consolidated backend with Person 3's api package installed."""
    from api.dependencies import AuthenticatedIdentity
    return DemoAuthenticationService(identity_factory=AuthenticatedIdentity)

# Standalone app uses its own identity type. Consolidated app must mount the
# router using the SAME service instance passed into ApplicationServices.
demo_authentication = DemoAuthenticationService()
router = create_demo_router(demo_authentication)

# Backward-compatible integration alias.
create_person3_authentication = create_demo_authentication
