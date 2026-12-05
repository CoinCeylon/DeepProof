from datetime import datetime, timedelta, timezone
import sqlite3
import pytest
from app import database, clock, membership_service as m
from app.seed import seed_database
from app.device_registry import provision_demo_devices

@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database,'DATABASE_PATH',tmp_path/'membership.db')
    monkeypatch.setattr(clock,'now',lambda: datetime(2026,11,25,12,0,tzinfo=timezone.utc))
    from app import seed
    monkeypatch.setattr(seed,"now",clock.now)
    seed_database()
    m.provision_demo_memberships(admin_user_id='alex',grant_suspend=False)
    return tmp_path

def test_membership_ids(db):
    records=m.get_circle_members(m.CIRCLE_ID)
    assert len(records)==4
    assert {x['memberId'] for x in records}=={'member_perera_'+u for u in m.USERS}
    assert all(x['status']=='ACTIVE' for x in records)

def test_admin_not_corroborator(db):
    r=m.get_circle_member(m.CIRCLE_ID,'alex')
    assert set(r['roles'])=={'MEMBER','CIRCLE_ADMIN'}
    assert set(r['permissions'])==m.ADMIN_PERMISSIONS

def test_corroborators(db):
    for u in ('dilini','kamal'):
        r=m.get_circle_member(m.CIRCLE_ID,u)
        assert set(r['roles'])=={'MEMBER','CORROBORATOR'}
        assert r['permissions']==['CORROBORATE_REQUEST']
    assert m.get_circle_member(m.CIRCLE_ID,'mum')['roles']==['MEMBER']

def test_lookups_and_adapter(db):
    r=m.get_membership(circle_id=m.CIRCLE_ID,user_id='mum')
    assert r==m.get_member_by_id('member_perera_mum')
    assert m.get_device('device_mum_01')['ownerId']==r['userId']
    assert m.get_circle_member(m.CIRCLE_ID,'missing') is None
    assert m.get_member_by_id('mum') is None
    assert m.get_circle_members('missing')==[]

def test_repeat_seed_preserves_history(db,monkeypatch):
    monkeypatch.setattr(clock,'now',lambda:datetime(2026,11,25,12,1,tzinfo=timezone.utc))
    m.update_demo_membership('member_perera_dilini',status='SUSPENDED',roles=['MEMBER','CORROBORATOR'],permissions=['CORROBORATE_REQUEST'],reason='test')
    m.provision_demo_memberships(admin_user_id='alex',grant_suspend=False)
    assert not m.is_circle_member(m.CIRCLE_ID,'dilini')
    assert len(m.get_membership_history('member_perera_dilini'))==2

def test_seed_refuses_changed_config(db):
    with pytest.raises(m.MembershipError): m.provision_demo_memberships(admin_user_id='mum',grant_suspend=False)
    with pytest.raises(m.MembershipError): m.provision_demo_memberships(admin_user_id='alex',grant_suspend=True)

def test_history_preserves_role_permission_state(db,monkeypatch):
    first=clock.now()
    monkeypatch.setattr(clock,'now',lambda:first+timedelta(seconds=60))
    m.update_demo_membership('member_perera_dilini',status='ACTIVE',roles=['MEMBER'],permissions=[],reason='test')
    old=m.get_membership_at(m.CIRCLE_ID,'dilini',first)
    assert 'CORROBORATOR' in old['roles'] and 'CORROBORATE_REQUEST' in old['permissions']
    assert m.get_membership_at(m.CIRCLE_ID,'dilini',clock.now())['permissions']==[]

def test_missing_history_and_naive_time(db):
    with pytest.raises(m.MembershipHistoryUnavailable): m.get_membership_at(m.CIRCLE_ID,'mum',clock.now()-timedelta(seconds=1))
    with pytest.raises(ValueError): m.get_membership_at(m.CIRCLE_ID,'mum',datetime(2026,11,25))

def test_shared_transaction_rollback(db,monkeypatch):
    first=clock.now(); monkeypatch.setattr(clock,'now',lambda:first+timedelta(seconds=60))
    with pytest.raises(RuntimeError):
        with database.transaction() as conn:
            m.update_demo_membership('member_perera_dilini',status='SUSPENDED',roles=['MEMBER'],permissions=[],reason='test',connection=conn)
            assert not m.is_circle_member(m.CIRCLE_ID,'dilini',conn)
            assert conn.in_transaction
            raise RuntimeError('rollback')
    assert m.is_circle_member(m.CIRCLE_ID,'dilini')
    assert len(m.get_membership_history('member_perera_dilini'))==1

def test_no_same_second_changes(db):
    with pytest.raises(m.MembershipHistoryUnavailable): m.update_demo_membership('member_perera_dilini',status='SUSPENDED',roles=['MEMBER'],permissions=[],reason='test')

def test_keep_active_admin(db,monkeypatch):
    first=clock.now(); monkeypatch.setattr(clock,'now',lambda:first+timedelta(seconds=60))
    with pytest.raises(m.MembershipError): m.update_demo_membership('member_perera_alex',status='SUSPENDED',roles=['MEMBER'],permissions=[],reason='test')

def test_foreign_keys_and_unique_membership(db):
    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as c: c.execute("INSERT INTO member_roles VALUES('missing','MEMBER')")
    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as c: c.execute("INSERT INTO circle_members SELECT 'duplicate',circle_id,user_id,status,joined_at,updated_at FROM circle_members WHERE member_id='member_perera_alex'")

def test_mum_admin_suspend_option(tmp_path,monkeypatch):
    monkeypatch.setattr(database,'DATABASE_PATH',tmp_path/'mum.db')
    seed_database(); m.provision_demo_memberships(admin_user_id='mum',grant_suspend=True)
    assert 'SUSPEND_MEMBER' in m.get_circle_member(m.CIRCLE_ID,'mum')['permissions']
    assert 'CIRCLE_ADMIN' not in m.get_circle_member(m.CIRCLE_ID,'alex')['roles']

def test_preserve_device_keys(db):
    from app.device_registry import get_device_public_key
    from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
    provision_demo_devices()
    key=get_device_public_key('device_mum_01').public_bytes(Encoding.Raw,PublicFormat.Raw)
    database.initialize_database(); m.provision_demo_memberships(admin_user_id='alex',grant_suspend=False)
    assert get_device_public_key('device_mum_01').public_bytes(Encoding.Raw,PublicFormat.Raw)==key
