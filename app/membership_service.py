"""Authoritative circle membership; demo provisioning is explicit, not an API."""
import argparse
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from app import database, clock

CIRCLE_ID = 'circle_perera'
USERS = ('alex', 'mum', 'dilini', 'kamal')
ROLES = frozenset({'MEMBER', 'CIRCLE_ADMIN', 'CORROBORATOR'})
ADMIN_PERMISSIONS = frozenset({'INVITE_MEMBER', 'APPROVE_MEMBERSHIP', 'REMOVE_MEMBER', 'MANAGE_MEMBER_ROLES', 'MANAGE_CIRCLE_POLICY'})
PERMISSIONS = ADMIN_PERMISSIONS | {'SUSPEND_MEMBER', 'CORROBORATE_REQUEST'}
STATUSES = frozenset({'INVITED', 'INVITATION_ACCEPTED', 'PENDING_APPROVAL', 'ACTIVE', 'SUSPENDED', 'REMOVED', 'INVITATION_EXPIRED'})

class MembershipError(RuntimeError):
    pass

class MembershipHistoryUnavailable(MembershipError):
    pass

@contextmanager
def _read(connection=None):
    if connection is not None:
        yield connection
    else:
        conn = database.get_connection()
        try:
            conn.execute('BEGIN')
            yield conn
        finally:
            conn.close()

@contextmanager
def _write(connection=None):
    """Preserve atomic membership mutations."""

    if connection is None:
        with database.transaction() as conn:
            yield conn

        return

    if not connection.in_transaction:
        raise ValueError(
            "Active caller transaction required"
        )

    from uuid import uuid4

    savepoint = "membership_" + uuid4().hex

    connection.execute(
        f"SAVEPOINT {savepoint}"
    )

    try:
        yield connection

    except BaseException:
        connection.execute(
            f"ROLLBACK TO SAVEPOINT {savepoint}"
        )

        connection.execute(
            f"RELEASE SAVEPOINT {savepoint}"
        )

        raise

    else:
        connection.execute(
            f"RELEASE SAVEPOINT {savepoint}"
        )

def initialize_membership_tables(connection):
    """Caller owns transaction; do not use executescript (implicit commit)."""
    for sql in (
        '''CREATE TABLE IF NOT EXISTS circles (
            id TEXT PRIMARY KEY, name TEXT NOT NULL,
            created_by_user_id TEXT NOT NULL REFERENCES users(id),
            created_at TEXT NOT NULL,
            description TEXT)''',
        '''CREATE TABLE IF NOT EXISTS circle_members (
            member_id TEXT PRIMARY KEY, circle_id TEXT NOT NULL REFERENCES circles(id),
            user_id TEXT NOT NULL REFERENCES users(id), status TEXT NOT NULL CHECK(status IN
            ('INVITED','INVITATION_ACCEPTED','PENDING_APPROVAL','ACTIVE','SUSPENDED','REMOVED','INVITATION_EXPIRED')),
            joined_at TEXT, updated_at TEXT NOT NULL, UNIQUE(circle_id,user_id))''',
        '''CREATE TABLE IF NOT EXISTS member_roles (
            member_id TEXT NOT NULL REFERENCES circle_members(member_id),
            role TEXT NOT NULL CHECK(role IN ('MEMBER','CIRCLE_ADMIN','CORROBORATOR')),
            PRIMARY KEY(member_id,role))''',
        '''CREATE TABLE IF NOT EXISTS member_permissions (
            member_id TEXT NOT NULL REFERENCES circle_members(member_id),
            permission TEXT NOT NULL CHECK(permission IN ('INVITE_MEMBER','APPROVE_MEMBERSHIP','REMOVE_MEMBER','SUSPEND_MEMBER','MANAGE_MEMBER_ROLES','MANAGE_CIRCLE_POLICY','CORROBORATE_REQUEST')),
            PRIMARY KEY(member_id,permission))''',
        '''CREATE TABLE IF NOT EXISTS membership_history (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id TEXT NOT NULL REFERENCES circle_members(member_id),
            effective_at TEXT NOT NULL, snapshot_json TEXT NOT NULL, reason TEXT NOT NULL,
            UNIQUE(member_id,effective_at))''',
        'CREATE INDEX IF NOT EXISTS idx_membership_history ON membership_history(member_id,effective_at,event_id)',
    ):
        connection.execute(sql)

    # Additive migration for circles created before
    # optional descriptions were introduced.
    columns = {
        row[1]
        for row in connection.execute(
            "PRAGMA table_info(circles)"
        )
    }

    if "description" not in columns:
        connection.execute(
            "ALTER TABLE circles ADD COLUMN description TEXT"
        )


def _record(conn, row):
    if row is None:
        return None
    mid = row['member_id']
    return dict(memberId=mid, circleId=row['circle_id'], userId=row['user_id'],
                status=row['status'], joinedAt=row['joined_at'], updatedAt=row['updated_at'],
                roles=[r[0] for r in conn.execute('SELECT role FROM member_roles WHERE member_id=? ORDER BY role',(mid,))],
                permissions=[r[0] for r in conn.execute('SELECT permission FROM member_permissions WHERE member_id=? ORDER BY permission',(mid,))])

def get_circle_member(circle_id, user_id, connection=None):
    with _read(connection) as conn:
        return _record(conn, conn.execute('SELECT * FROM circle_members WHERE circle_id=? AND user_id=?',(circle_id,user_id)).fetchone())

def get_member_by_id(member_id, connection=None):
    with _read(connection) as conn:
        return _record(conn, conn.execute('SELECT * FROM circle_members WHERE member_id=?',(member_id,)).fetchone())

def get_circle_members(circle_id, connection=None):
    with _read(connection) as conn:
        return [_record(conn,r) for r in conn.execute('SELECT * FROM circle_members WHERE circle_id=? ORDER BY member_id',(circle_id,))]

def is_circle_member(circle_id,user_id,connection=None):
    record = get_circle_member(circle_id,user_id,connection)
    return record is not None and record['status']=='ACTIVE'

def get_membership(*,circle_id,user_id,connection=None):
    return get_circle_member(circle_id,user_id,connection)

def get_device(device_id,connection=None):
    from app.device_registry import get_device_by_id
    return get_device_by_id(device_id,connection)

def get_membership_history(member_id, connection=None):
    with _read(connection) as conn:
        if get_member_by_id(member_id, conn) is None:
            return []

        rows = conn.execute(
            """
            SELECT *
            FROM membership_history
            WHERE member_id = ?
            """,
            (member_id,),
        ).fetchall()

        if not rows:
            raise MembershipHistoryUnavailable(
                "No authoritative membership history"
            )

        try:
            records = [
                {
                    "eventId": row["event_id"],
                    "effectiveAt": row["effective_at"],
                    "reason": row["reason"],
                    "membership": json.loads(
                        row["snapshot_json"]
                    ),
                }
                for row in rows
            ]

            return sorted(
                records,
                key=lambda event: (
                    clock.parse_internal_timestamp(
                        event["effectiveAt"]
                    ),
                    event["eventId"],
                ),
            )

        except (TypeError, ValueError) as exc:
            raise MembershipHistoryUnavailable(
                "Invalid persisted membership history"
            ) from exc

def get_membership_at(
    circle_id,
    user_id,
    checked_at,
    connection=None,
):
    instant = clock.parse_internal_timestamp(
        clock.format_internal_timestamp(checked_at)
    )

    if instant > clock.now():
        raise ValueError("Future historical query")

    with _read(connection) as conn:
        current = get_circle_member(
            circle_id,
            user_id,
            conn,
        )

        if current is None:
            return None

        history = get_membership_history(
            current["memberId"],
            conn,
        )

        if history[-1]["membership"] != current:
            raise MembershipHistoryUnavailable(
                "Current membership differs from persisted history"
            )

        eligible = [
            event
            for event in history
            if clock.parse_internal_timestamp(
                event["effectiveAt"]
            ) <= instant
        ]

        if not eligible:
            raise MembershipHistoryUnavailable(
                "No recorded membership state at requested time"
            )

        return eligible[-1]["membership"]

def _save_snapshot(conn,member_id,stamp,reason):
    record = get_member_by_id(member_id,conn)
    conn.execute('INSERT INTO membership_history(member_id,effective_at,snapshot_json,reason) VALUES(?,?,?,?)',
                 (member_id,stamp,json.dumps(record,sort_keys=True),reason))

def provision_demo_memberships(*,admin_user_id,grant_suspend=False):
    """Explicit seed configuration. Never modifies an existing membership."""
    if admin_user_id not in ('alex','mum') or type(grant_suspend) is not bool:
        raise ValueError('Explicit Alex/Mum administrator and boolean permission required')
    with database.transaction() as conn:
        initialize_membership_tables(conn)
        stamp = clock.format_timestamp(clock.now())
        existing = conn.execute('SELECT * FROM circles WHERE id=?',(CIRCLE_ID,)).fetchone()
        if existing is not None:
            if existing['created_by_user_id'] != admin_user_id:
                raise MembershipError('Existing creator differs; do not reseed to change privileges')
            # Existing data is authoritative, including any later role changes.
            if not all(get_circle_member(CIRCLE_ID,u,conn) is not None for u in USERS):
                raise MembershipError('Incomplete existing seed; investigate before modifying')
            # Reject changed seed options instead of silently granting privileges.
            initial = get_membership_history('member_perera_'+admin_user_id,conn)[0]['membership']
            if ('SUSPEND_MEMBER' in initial['permissions']) != grant_suspend:
                raise MembershipError('Existing initial permission differs; use explicit authorised migration')
            return get_circle_members(CIRCLE_ID,conn)
        conn.execute(
            'INSERT INTO circles '
            '(id,name,created_by_user_id,created_at) '
            'VALUES(?,?,?,?)',
            (CIRCLE_ID,'Perera Family',admin_user_id,stamp),
        )
        for user in USERS:
            mid = 'member_perera_'+user
            roles = {'MEMBER'}
            permissions = set()
            if user == admin_user_id:
                roles.add('CIRCLE_ADMIN'); permissions.update(ADMIN_PERMISSIONS)
                if grant_suspend: permissions.add('SUSPEND_MEMBER')
            if user in ('dilini','kamal'):
                roles.add('CORROBORATOR'); permissions.add('CORROBORATE_REQUEST')
            conn.execute('INSERT INTO circle_members VALUES(?,?,?,?,?,?)',(mid,CIRCLE_ID,user,'ACTIVE',stamp,stamp))
            conn.executemany('INSERT INTO member_roles VALUES(?,?)',[(mid,r) for r in sorted(roles)])
            conn.executemany('INSERT INTO member_permissions VALUES(?,?)',[(mid,p) for p in sorted(permissions)])
            _save_snapshot(conn,mid,stamp,'Initial demo membership')
        return get_circle_members(CIRCLE_ID,conn)

def update_demo_membership(member_id, *, status, roles, permissions, reason, connection=None):
    """Internal test/demo fixture only, NOT a public administration or auth endpoint.
    A trusted caller must control access. Full membership lifecycle is Phase 2.
    """
    roles, permissions = set(roles), set(permissions)
    if status not in {'ACTIVE','SUSPENDED','REMOVED'} or not roles <= ROLES or not permissions <= PERMISSIONS or not isinstance(reason,str) or not reason.strip():
        raise ValueError('Invalid demo membership state')
    with _write(connection) as conn:
        old = get_member_by_id(member_id,conn)
        if old is None: raise MembershipError('Unknown member')
        if old['status']=='REMOVED' and status!='REMOVED': raise MembershipError('Removed membership cannot be restored')
        if old['status']==status and set(old['roles'])==roles and set(old['permissions'])==permissions:
            return old
        stamp = clock.format_internal_timestamp(clock.now())
        history = get_membership_history(member_id,conn)
        if history[-1]['membership'] != old or clock.parse_internal_timestamp(stamp) <= clock.parse_internal_timestamp(history[-1]['effectiveAt']):
            raise MembershipHistoryUnavailable('Inconsistent history or non-increasing event time')
        if 'CIRCLE_ADMIN' in roles and status!='ACTIVE':
            raise MembershipError('Administrator must be active')
        others = [m for m in get_circle_members(old['circleId'],conn) if m['memberId']!=member_id and m['status']=='ACTIVE' and 'CIRCLE_ADMIN' in m['roles']]
        if not others and not (status=='ACTIVE' and 'CIRCLE_ADMIN' in roles):
            raise MembershipError('Circle must retain an active administrator')
        conn.execute('UPDATE circle_members SET status=?,updated_at=? WHERE member_id=?',(status,stamp,member_id))
        conn.execute('DELETE FROM member_roles WHERE member_id=?',(member_id,))
        conn.execute('DELETE FROM member_permissions WHERE member_id=?',(member_id,))
        conn.executemany('INSERT INTO member_roles VALUES(?,?)',[(member_id,r) for r in sorted(roles)])
        conn.executemany('INSERT INTO member_permissions VALUES(?,?)',[(member_id,p) for p in sorted(permissions)])
        _save_snapshot(conn,member_id,stamp,reason)

        if status == "REMOVED":
            from app import credential_registry

            credential_registry.revoke_member_credential(
                member_id=member_id,
                connection=conn,
            )

        return get_member_by_id(member_id,conn)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Provision local simulated memberships only')
    parser.add_argument('--admin',choices=['alex','mum'],required=True)
    parser.add_argument('--suspend',choices=['yes','no'],required=True)
    args=parser.parse_args()
    from app.seed import seed_database
    seed_database()
    members=provision_demo_memberships(admin_user_id=args.admin,grant_suspend=args.suspend=='yes')
    print('Demo memberships ensured:',len(members))
