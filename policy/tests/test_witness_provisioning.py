from datetime import timedelta
import pytest
from cryptography.exceptions import InvalidTag
from app import database, clock, membership_service, device_registry, credential_registry
from policy.midnight.key_manager import initialize_key, load_key
from policy.midnight.witness_store import WitnessStore, initialize_witness_tables
from policy.services.credential_provisioning import CredentialProvisioning

MEMBER = 'member_perera_dilini'

@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'test.db')
    database.initialize_database()
    device_registry.provision_demo_devices()
    membership_service.provision_demo_memberships(admin_user_id='alex', grant_suspend=True)
    with database.transaction() as conn:
        initialize_witness_tables(conn)
    store = WitnessStore(b'x'*32)
    return store, CredentialProvisioning(store)


def issue(service, conn):
    return service.provision(connection=conn, member_id=MEMBER, expires_at=clock.now()+timedelta(hours=1))


def test_key(tmp_path):
    tmp_path.chmod(0o700)
    path = tmp_path / 'key'
    initialize_key(path)
    assert len(load_key(path)) == 32
    with pytest.raises(FileExistsError):
        initialize_key(path)
    path.chmod(0o644)
    with pytest.raises(RuntimeError):
        load_key(path)


def test_issue_and_retry(env):
    store, service = env
    with database.transaction() as conn:
        record = issue(service, conn)
        assert issue(service, conn) == record
        secret = store.load(conn, record)
        assert len(secret) == 32
        assert secret not in conn.execute('SELECT ciphertext FROM midnight_witnesses').fetchone()[0]
    with database.transaction() as conn:
        assert store.load(conn, record) == secret


def test_rollback(env, monkeypatch):
    store, service = env
    def fail(*args):
        raise RuntimeError('test failure')
    monkeypatch.setattr(store, 'save', fail)
    with database.transaction() as conn:
        with pytest.raises(RuntimeError):
            issue(service, conn)
        assert credential_registry.get_member_credential(MEMBER, connection=conn) is None


def test_tamper(env):
    store, service = env
    with database.transaction() as conn:
        record = issue(service, conn)
        conn.execute('UPDATE midnight_witnesses SET ciphertext=?', (b'0'*48,))
        with pytest.raises(InvalidTag):
            store.load(conn, record)
        with pytest.raises(InvalidTag):
            issue(service, conn)


def test_legacy_fails_closed(env):
    store, service = env
    with database.transaction() as conn:
        credential_registry.issue_credential(member_id=MEMBER, credential_commitment='legacy', commitment_version=1,
                                             expires_at=clock.now()+timedelta(hours=1), connection=conn)
        with pytest.raises(RuntimeError, match='witness unavailable'):
            issue(service, conn)


def test_replacement(env, monkeypatch):
    store, service = env
    with database.transaction() as conn:
        first = issue(service, conn)
        old = store.load(conn, first)
        later = clock.now()+timedelta(seconds=2)
        monkeypatch.setattr(clock, 'now', lambda: later)
        second = service.replace(connection=conn, member_id=MEMBER, expected_credential_id=first['credentialId'], expires_at=later+timedelta(hours=1))
        assert second['credentialVersion'] == 2
        assert store.load(conn, second) != old
        assert credential_registry.get_credential_by_id(first['credentialId'], connection=conn)['status'] == 'REVOKED'
