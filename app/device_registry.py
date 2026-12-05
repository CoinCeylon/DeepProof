"""Authoritative demo registry. No private keys in returned records."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption
from app import database, clock

class DeviceRegistryError(RuntimeError):
    pass

class UnknownDeviceError(DeviceRegistryError):
    pass

class TrustHistoryUnavailable(DeviceRegistryError):
    pass

@contextmanager
def _read(connection=None):
    if connection is not None:
        yield connection
    else:
        conn = database.get_connection()
        try:
            conn.execute("BEGIN")
            yield conn
        finally:
            conn.close()

@contextmanager
def _write(connection=None):
    if connection is not None:
        if not connection.in_transaction:
            raise ValueError('An active caller transaction is required')
        yield connection
    else:
        with database.transaction() as conn:
            yield conn

def _parse(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DeviceRegistryError('Stored timestamp is missing timezone')
    return parsed.astimezone(timezone.utc)

def _record(row):
    if row is None:
        return None
    return {'deviceId': row['id'], 'ownerId': row['owner_id'],
            'deviceName': row['device_name'], 'deviceType': row['device_type'],
            'status': row['trust_status'].upper(), 'registeredAt': row['created_at'],
            'lastUsed': row['last_used'], 'compromisedAt': row['compromised_at']}

def get_device_by_id(device_id, connection=None):
    with _read(connection) as conn:
        return _record(conn.execute('SELECT * FROM devices WHERE id=?', (device_id,)).fetchone())

def get_user_devices(user_id, connection=None):
    with _read(connection) as conn:
        return [_record(r) for r in conn.execute('SELECT * FROM devices WHERE owner_id=? ORDER BY id', (user_id,))]

def device_belongs_to_user(device_id, user_id, connection=None):
    device = get_device_by_id(device_id, connection)
    return device is not None and device['ownerId'] == user_id

def initialize_device_keys(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS simulated_device_keys (
        device_id TEXT PRIMARY KEY REFERENCES devices(id),
        private_key BLOB NOT NULL CHECK(length(private_key)=32),
        provisioned_at TEXT NOT NULL)''')

def provision_demo_devices():
    """Explicit local demo setup only. Never run against a production database."""
    from app.seed import seed_database
    seed_database()
    with database.transaction() as conn:
        initialize_device_keys(conn)
        stamp = clock.format_timestamp(clock.now())
        cur = conn.execute("INSERT INTO devices(id,owner_id,device_name,device_type,trust_status,created_at)\n          \n        SELECT\n            'device_mum_02',\n            'mum',\n            'Mum tablet',\n            'tablet',\n            'active',\n            ?\n        WHERE NOT EXISTS (\n            SELECT 1 FROM devices\n            WHERE id = 'device_mum_02'\n        )\n        ", (stamp,))
        if cur.rowcount:
            conn.execute("INSERT INTO device_trust_history(device_id,new_status,effective_at,reason) VALUES('device_mum_02','ACTIVE',?,'Initial demo registration')", (stamp,))
        expected = {'device_alex_01':'alex','device_mum_01':'mum','device_mum_02':'mum','device_dilini_01':'dilini','device_kamal_01':'kamal'}
        for device_id, owner in expected.items():
            row = conn.execute('SELECT * FROM devices WHERE id=?', (device_id,)).fetchone()
            if row is None or row['owner_id'] != owner:
                raise DeviceRegistryError('Unexpected seeded device ownership')
            key = conn.execute('SELECT private_key FROM simulated_device_keys WHERE device_id=?', (device_id,)).fetchone()
            if row['public_key'] is not None:
                if key is not None:
                    actual = Ed25519PrivateKey.from_private_bytes(key[0]).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
                    if base64.b64encode(actual).decode('ascii') != row['public_key']:
                        raise DeviceRegistryError('Stored key mismatch')
                continue
            if key is not None:
                raise DeviceRegistryError('Private key without public key')
            if row['trust_status'].upper() != 'ACTIVE' or row['compromised_at'] is not None:
                continue
            if _parse(row['created_at']) > _parse(stamp):
                raise DeviceRegistryError('Demo clock precedes registration')
            private = Ed25519PrivateKey.generate()
            raw = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
            public = base64.b64encode(private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode('ascii')
            conn.execute('INSERT INTO simulated_device_keys VALUES(?,?,?)', (device_id, raw, stamp))
            conn.execute('UPDATE devices SET public_key=? WHERE id=?', (public, device_id))
            # Establish a present-day baseline, never invent past trust.
            if not conn.execute('SELECT 1 FROM device_trust_history WHERE device_id=?', (device_id,)).fetchone():
                conn.execute("INSERT INTO device_trust_history(device_id,new_status,effective_at,reason) VALUES(?,'ACTIVE',?,'Legacy demo device trust established at provisioning')", (device_id, stamp))

def get_device_public_key(device_id, connection=None):
    with _read(connection) as conn:
        row = conn.execute('SELECT public_key FROM devices WHERE id=?', (device_id,)).fetchone()
        if row is None:
            return None
        if row[0] is None:
            raise DeviceRegistryError('Device public key not provisioned')
        return Ed25519PublicKey.from_public_bytes(base64.b64decode(row[0], validate=True))

def get_device_trust_history(device_id, connection=None):
    with _read(connection) as conn:
        if get_device_by_id(device_id, conn) is None:
            raise UnknownDeviceError(device_id)

        records = [
            dict(row)
            for row in conn.execute(
                """
                SELECT event_id, device_id, previous_status,
                       new_status, effective_at, reason
                FROM device_trust_history
                WHERE device_id = ?
                """,
                (device_id,),
            )
        ]

        return sorted(
            records,
            key=lambda event: (
                _parse(event["effective_at"]),
                event["event_id"],
            ),
        )

def is_device_trusted_at(device_id, checked_at, connection=None):
    instant = clock.parse_internal_timestamp(
        clock.format_internal_timestamp(checked_at)
    )

    with _read(connection) as conn:
        device = get_device_by_id(device_id, conn)

        if device is None:
            raise UnknownDeviceError(device_id)

        if instant < _parse(device["registeredAt"]):
            return False

        if (
            device["compromisedAt"] is not None
            and instant >= _parse(device["compromisedAt"])
        ):
            return False

        history = get_device_trust_history(
            device_id,
            connection=conn,
        )

        selected = None

        for event in history:
            effective = _parse(event["effective_at"])

            if effective > instant:
                break

            selected = event

        if selected is None:
            raise TrustHistoryUnavailable(device_id)

        return selected["new_status"] == "ACTIVE"

def is_device_trusted_now(device_id, connection=None):
    with _read(connection) as conn:
        device = get_device_by_id(device_id, conn)
        if device is None:
            raise UnknownDeviceError(device_id)
        if device['status'] != 'ACTIVE' or device['compromisedAt'] is not None:
            return False
        return is_device_trusted_at(device_id, clock.now(), conn)

def is_trusted_at(device, checked_at, connection=None):
    return is_device_trusted_at(device['deviceId'], checked_at, connection)

def get_device_trust_status(device, signed_at, current_time, connection=None):
    with _read(connection) as conn:
        current = get_device_by_id(device['deviceId'], conn)
        if current is None:
            raise UnknownDeviceError(device['deviceId'])
        return {'trustedAtSigning': is_trusted_at(device, signed_at, conn),
                'trustedNow': current['status'] == 'ACTIVE' and current['compromisedAt'] is None and is_trusted_at(device, current_time, conn)}

def mark_device_compromised(
    device_id,
    authenticated_user_id,
    connection=None,
):
    """Internal owner-only operation; caller resolves identity."""

    with _write(connection) as conn:
        device = get_device_by_id(device_id, conn)

        if device is None:
            raise UnknownDeviceError(device_id)

        if device["ownerId"] != authenticated_user_id:
            raise PermissionError("Device ownership mismatch")

        if device["status"] == "COMPROMISED":
            return False

        if device["status"] == "REVOKED":
            raise DeviceRegistryError(
                "Revoked device cannot transition"
            )

        if device["status"] not in ("ACTIVE", "SUSPENDED"):
            raise DeviceRegistryError("Unknown device state")

        stamp = clock.format_internal_timestamp(
            clock.now()
        )

        instant = _parse(stamp)

        history = get_device_trust_history(
            device_id,
            connection=conn,
        )

        if not history:
            raise TrustHistoryUnavailable(device_id)

        if history[-1]["new_status"] != device["status"]:
            raise TrustHistoryUnavailable(
                "Device status differs from its history"
            )

        if (
            instant < _parse(device["registeredAt"])
            or instant < _parse(history[-1]["effective_at"])
        ):
            raise DeviceRegistryError(
                "Trust event precedes existing device history"
            )

        conn.execute(
            """
            UPDATE devices
            SET trust_status = 'compromised',
                compromised_at = ?
            WHERE id = ?
            """,
            (stamp, device_id),
        )

        conn.execute(
            """
            INSERT INTO device_trust_history (
                device_id,
                previous_status,
                new_status,
                effective_at,
                reason
            )
            VALUES (?, ?, 'COMPROMISED', ?,
                    'Owner reported compromise')
            """,
            (
                device_id,
                device["status"],
                stamp,
            ),
        )

        return True

if __name__ == '__main__':
    provision_demo_devices()
    print('Demo device provisioning complete.')
