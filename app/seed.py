from app.clock import now, format_timestamp

from app.database import transaction, initialize_database


def current_utc_time():
    return format_timestamp(now())


def seed_database():
    initialize_database()

    now = current_utc_time()

    users = [
        ("alex", "Alex", "requester", now),
        ("mum", "Mum", "sender", now),
        ("dilini", "Dilini", "corroborator", now),
        ("kamal", "Kamal", "corroborator", now),
    ]

    devices = [
        (
            "device_alex_01",
            "alex",
            "Alex's phone",
            "mobile",
            "active",
            now,
            now,
            None,
        ),
        (
            "device_mum_01",
            "mum",
            "Mum's phone",
            "mobile",
            "active",
            now,
            now,
            None,
        ),
        (
            "device_dilini_01",
            "dilini",
            "Dilini's phone",
            "mobile",
            "active",
            now,
            now,
            None,
        ),
        (
            "device_kamal_01",
            "kamal",
            "Kamal's phone",
            "mobile",
            "active",
            now,
            now,
            None,
        ),
    ]

    with transaction() as connection:
        connection.executemany(
            """INSERT INTO users (id, name, role, created_at)
               VALUES (?, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            users,
        )
        for device in devices:
            cursor = connection.execute(
                'INSERT INTO devices (\n                   id, owner_id, device_name, device_type, trust_status,\n                   created_at, last_used, compromised_at\n                ) \n        SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8\n        WHERE NOT EXISTS (\n            SELECT 1 FROM devices WHERE id = ?1\n        )\n        ',
                device,
            )
            if cursor.rowcount == 1:
                connection.execute(
                    """INSERT INTO device_trust_history
                       (device_id, previous_status, new_status, effective_at, reason)
                       VALUES (?, NULL, 'ACTIVE', ?, ?)""",
                    (device[0], now, "Initial demo registration"),
                )
    print("DeepProof sample data ensured; existing records preserved.")


if __name__ == "__main__":
    seed_database()
