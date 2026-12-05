import sqlite3
from contextlib import closing
import pytest
from app import database
from app.seed import seed_database

@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / 'schema-test.db'
    monkeypatch.setattr(database, 'DATABASE_PATH', path)
    return path


def test_new_schema_public_key(db):
    database.initialize_database()
    with closing(database.get_connection()) as conn:
        assert 'public_key' in {r['name'] for r in conn.execute('PRAGMA table_info(devices)')}


def test_history_table_and_index(db):
    database.initialize_database()
    with closing(database.get_connection()) as conn:
        names = {r['name'] for r in conn.execute('SELECT name FROM sqlite_master')}
        assert {'device_trust_history', 'idx_device_trust_history'} <= names


def test_initialization_idempotent(db):
    database.initialize_database()
    database.initialize_database()
    with closing(database.get_connection()) as conn:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'


def test_history_foreign_key(db):
    database.initialize_database()
    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as conn:
            conn.execute("INSERT INTO device_trust_history(device_id,new_status,effective_at) VALUES ('missing','ACTIVE','2026-11-25T00:00:00Z')")


def test_migration_preserves_existing_data(db):
    with closing(sqlite3.connect(db)) as conn:
        conn.executescript('''
        CREATE TABLE users(id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE devices(id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id), device_name TEXT NOT NULL, device_type TEXT NOT NULL, trust_status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL, last_used TEXT, compromised_at TEXT);
        INSERT INTO users VALUES('mum','Mum','sender','2026-11-24T00:00:00Z');
        INSERT INTO devices VALUES('device_mum_01','mum','Phone','mobile','compromised','2026-11-24T00:00:00Z',NULL,'2026-11-24T01:00:00Z');
        ''')
        conn.commit()
    database.initialize_database()
    with closing(database.get_connection()) as conn:
        device = conn.execute('SELECT * FROM devices').fetchone()
        assert device['trust_status'] == 'compromised'
        assert device['compromised_at'] == '2026-11-24T01:00:00Z'
        assert device['public_key'] is None
        assert conn.execute('SELECT COUNT(*) FROM device_trust_history').fetchone()[0] == 0


def test_busy_timeout(db):
    with closing(database.get_connection()) as conn:
        assert conn.execute('PRAGMA busy_timeout').fetchone()[0] == 10000


def test_seed_preserves_existing_trust_and_history(db):
    seed_database()
    with database.transaction() as conn:
        conn.execute("UPDATE devices SET trust_status='compromised' WHERE id='device_mum_01'")
        conn.execute("INSERT INTO device_trust_history(device_id,previous_status,new_status,effective_at) VALUES ('device_mum_01','ACTIVE','COMPROMISED','2026-11-25T12:00:00Z')")
    seed_database()
    with closing(database.get_connection()) as conn:
        assert conn.execute("SELECT trust_status FROM devices WHERE id='device_mum_01'").fetchone()[0] == 'compromised'
        assert conn.execute('SELECT COUNT(*) FROM device_trust_history').fetchone()[0] == 5
