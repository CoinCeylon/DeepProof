"""Phase 1 circle views and local demo controls; mount with shared auth instance."""
from contextlib import closing
import sqlite3
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictInt
from app import clock, database, device_registry as devices, membership_service as members
from app.demo_auth import CIRCLE_ID, DEMO_USERS, _enabled, demo_authentication

class Advance(BaseModel):
    model_config = ConfigDict(extra='forbid')
    minutes: StrictInt

def error(status, code, message):
    return HTTPException(status_code=status, detail={'code': code, 'message': message})

def authorised(identity, conn):
    member = members.get_circle_member(CIRCLE_ID, identity.user_id, conn)
    if (not member or member['status'] != 'ACTIVE' or
        not devices.device_belongs_to_user(identity.device_id, identity.user_id, conn) or
        not devices.is_device_trusted_now(identity.device_id, conn)):
        raise error(403, 'IDENTITY_NOT_TRUSTED', 'Select an active member and trusted device.')
    return member

def circle_view(conn):
    stored_circle = conn.execute('SELECT name FROM circles WHERE id=?', (CIRCLE_ID,)).fetchone()
    if stored_circle is None:
        raise members.MembershipError('Demo circle has not been provisioned')
    rows = members.get_circle_members(CIRCLE_ID, conn)
    names = {r['id']: r['name'] for r in conn.execute('SELECT id,name FROM users')}
    people = [{**m, 'fullName': names[m['userId']]} for m in rows]
    inventory = []
    for m in people:
        if m['status'] != 'ACTIVE':
            continue
        for d in devices.get_user_devices(m['userId'], conn):
            inventory.append({**d, 'ownerName': m['fullName'],
                'trustedNow': devices.is_device_trusted_now(d['deviceId'], conn)})
    return {'circleId': CIRCLE_ID, 'circleName': stored_circle['name'], 'members': people, 'devices': inventory}

def create_controls_router(authentication):
    router = APIRouter(tags=['Phase 1 demo controls'])

    @router.get('/api/demo/identities')
    def choices():
        _enabled()
        try:
            with closing(database.get_connection()) as conn:
                conn.execute('BEGIN')
                view = circle_view(conn)
                return {'simulated': True, 'identities': [
                    {'userId': d['ownerId'], 'fullName': d['ownerName'], 'deviceId': d['deviceId'], 'deviceName': d['deviceName']}
                    for d in view['devices'] if d['trustedNow'] and d['ownerId'] in DEMO_USERS]}
        except (sqlite3.Error, devices.DeviceRegistryError, members.MembershipError) as exc:
            raise error(503, 'DEPENDENCY_UNAVAILABLE', 'Unable to load demo identities.') from exc

    @router.get('/api/demo/circle')
    def circle(request: Request):
        identity = authentication.authenticate(request)
        try:
            with closing(database.get_connection()) as conn:
                conn.execute('BEGIN')
                current = authorised(identity, conn)
                return {**circle_view(conn), 'currentUserId': identity.user_id,
                        'currentDeviceId': identity.device_id, 'canAdvanceTime': 'CIRCLE_ADMIN' in current['roles']}
        except (sqlite3.Error, devices.DeviceRegistryError, members.MembershipError) as exc:
            raise error(503, 'DEPENDENCY_UNAVAILABLE', 'Unable to load circle.') from exc

    @router.post('/api/devices/{device_id}/compromise')
    def compromise(device_id: str, request: Request):
        identity = authentication.authenticate(request)
        try:
            with database.transaction() as conn:
                authorised(identity, conn)
                device = devices.get_device_by_id(device_id, conn)
                if not device:
                    raise error(404, 'DEVICE_NOT_FOUND', 'Device not found.')
                if device['ownerId'] != identity.user_id:
                    raise error(403, 'DEVICE_OWNER_REQUIRED', 'Only the device owner can report it.')
                changed = devices.mark_device_compromised(device_id, identity.user_id, conn)
                record = devices.get_device_by_id(device_id, conn)
            return {'device': record, 'changed': changed, 'sessionInvalidated': device_id == identity.device_id}
        except sqlite3.Error as exc:
            raise error(503, 'DEPENDENCY_UNAVAILABLE', 'Unable to save compromise report.') from exc
        except devices.TrustHistoryUnavailable as exc:
            raise error(503, 'DEPENDENCY_UNAVAILABLE', 'Device trust history unavailable.') from exc
        except devices.DeviceRegistryError as exc:
            raise error(409, 'TRUST_TRANSITION_REFUSED', 'Trust transition refused. A new trust event requires a later UTC second and an eligible device state.') from exc
        except members.MembershipError as exc:
            raise error(503, 'DEPENDENCY_UNAVAILABLE', 'Membership unavailable.') from exc

    @router.get('/api/time')
    def current_time(request: Request):
        authentication.authenticate(request)
        return {'now': clock.format_timestamp(clock.now()), 'simulated': True}

    @router.post('/api/demo/time/advance')
    def advance(body: Advance, request: Request):
        identity = authentication.authenticate(request)
        if body.minutes not in (1, 5, 10):
            raise error(422, 'INVALID_DEMO_ADVANCE', 'Choose 1, 5 or 10 minutes.')
        try:
            with database.transaction() as conn:
                member = authorised(identity, conn)
                if 'CIRCLE_ADMIN' not in member['roles']:
                    raise error(403, 'DEMO_ADMIN_REQUIRED', 'Circle admin required.')
                result = clock.advance_time(body.minutes * 60)
            return {'now': clock.format_timestamp(result), 'simulated': True}
        except (sqlite3.Error, devices.DeviceRegistryError, members.MembershipError) as exc:
            raise error(503, 'DEPENDENCY_UNAVAILABLE', 'Unable to advance demo clock.') from exc
    return router

router = create_controls_router(demo_authentication)
