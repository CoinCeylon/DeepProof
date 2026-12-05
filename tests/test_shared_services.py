from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import pytest

from app import database
from app import clock
import clock as legacy_clock


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / 'shared-test.db'
    monkeypatch.setattr(database, 'DATABASE_PATH', path)
    database.initialize_database()
    return path


def test_clock_shared_and_reset():
    clock.reset_time()
    try:
        before = clock.now()
        after = legacy_clock.advance_time(300)
        assert 300 <= (after - before).total_seconds() < 305
        assert abs((clock.now() - after).total_seconds()) < 5
        assert abs((clock.reset_demo_time() - clock.real_now()).total_seconds()) < 5
        assert clock.now().utcoffset().total_seconds() == 0
    finally:
        clock.reset_time()


def test_clock_format_and_validation():
    assert clock.format_timestamp(datetime(2026, 11, 24, 12, tzinfo=timezone.utc)) == '2026-11-24T12:00:00Z'
    with pytest.raises(ValueError):
        clock.format_timestamp(datetime(2026, 11, 24))
    with pytest.raises(ValueError):
        clock.advance_time(-1)


def test_transaction_commit(db):
    with database.transaction() as conn:
        conn.execute('INSERT INTO users VALUES (?, ?, ?, ?)', ('demo', 'Demo', 'requester', '2026-11-24T12:00:00Z'))
    conn = database.get_connection()
    try:
        assert conn.execute('SELECT id FROM users').fetchone()['id'] == 'demo'
    finally:
        conn.close()


def test_transaction_rolls_back(db):
    with pytest.raises(RuntimeError):
        with database.transaction() as conn:
            conn.execute('INSERT INTO users VALUES (?, ?, ?, ?)', ('demo', 'Demo', 'requester', '2026-11-24T12:00:00Z'))
            raise RuntimeError('simulated failure')
    conn = database.get_connection()
    try:
        assert conn.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0
    finally:
        conn.close()


def test_foreign_keys(db):
    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as conn:
            conn.execute('INSERT INTO devices (id, owner_id, device_name, device_type, created_at) VALUES (?, ?, ?, ?, ?)', ('d1', 'missing', 'phone', 'mobile', '2026-11-24T12:00:00Z'))
