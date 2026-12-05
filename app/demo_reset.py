"""Explicit local demonstration database reset.

Not a production database administration tool.
Run only while all demonstration backend processes
are stopped.
"""

import os
from pathlib import Path

from app import database, clock


class DemoResetError(RuntimeError):
    """The demonstration reset cannot safely proceed."""


def validate_demo_environment() -> Path:
    """Require the explicitly configured local demo database."""

    if os.environ.get("DEEPPROOF_DEMO_AUTH") != "1":
        raise DemoResetError(
            "Local demonstration mode must be enabled."
        )

    base_directory = database.BASE_DIR.resolve()

    demo_directory = (
        base_directory / "local-test-data"
    )

    expected_path = demo_directory / "demo.db"

    if (
        demo_directory.is_symlink()
        or demo_directory.is_junction()
        or demo_directory.resolve() != demo_directory
    ):
        raise DemoResetError(
            "Reset refused: demonstration directory is redirected."
        )

    if (
        expected_path.is_symlink()
        or expected_path.is_junction()
        or expected_path.resolve() != expected_path
    ):
        raise DemoResetError(
            "Reset refused: demonstration database is redirected."
        )

    configured_path = database.DATABASE_PATH.resolve()

    if configured_path != expected_path:
        raise DemoResetError(
            "Reset refused: database path is not the "
            "dedicated local demonstration database."
        )

    if not expected_path.parent.is_dir():
        raise DemoResetError(
            "Local demonstration directory does not exist."
        )

    return expected_path

@clock.preserve_clock_on_failure()
def prepare_demo_database(destination: Path) -> None:
    """Prepare a fresh, isolated demonstration database."""

    from contextlib import closing

    from app import clock
    from app import device_registry
    from app import membership_service
    from app.integrated_database import (
        initialize_integrated_database,
    )

    expected_path = validate_demo_environment()
    destination = destination.resolve()

    if destination.parent != expected_path.parent:
        raise DemoResetError(
            "Preparation must use the local demo directory."
        )

    if destination == expected_path:
        raise DemoResetError(
            "Preparation must not overwrite the active database."
        )

    if destination.exists():
        raise DemoResetError(
            "Preparation destination already exists."
        )

    original_path = database.DATABASE_PATH

    try:
        database.DATABASE_PATH = destination

        clock.reset_time()

        initialize_integrated_database()

        device_registry.provision_demo_devices()

        membership_service.provision_demo_memberships(
            admin_user_id="alex",
            grant_suspend=True,
        )

        with closing(database.get_connection()) as connection:

            integrity = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            if integrity != "ok":
                raise DemoResetError(
                    "Database integrity validation failed."
                )

            violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if violations:
                raise DemoResetError(
                    "Database foreign key validation failed."
                )

            user_count = connection.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]

            device_count = connection.execute(
                "SELECT COUNT(*) FROM devices"
            ).fetchone()[0]

            member_count = connection.execute(
                "SELECT COUNT(*) FROM circle_members"
            ).fetchone()[0]

            key_count = connection.execute(
                "SELECT COUNT(*) FROM simulated_device_keys"
            ).fetchone()[0]

            if (
                user_count != 4
                or device_count != 5
                or member_count != 4
                or key_count != 5
            ):
                raise DemoResetError(
                    "Seeded demonstration records are incomplete."
                )

    finally:
        database.DATABASE_PATH = original_path

def preserve_demo_keys(
    source: Path,
    destination: Path,
) -> None:
    """Preserve simulated signing keys between local demo databases."""

    import base64
    import sqlite3
    from contextlib import closing

    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        PublicFormat,
    )

    expected = validate_demo_environment()

    source = source.resolve()
    destination = destination.resolve()

    if (
        source.parent != expected.parent
        or destination.parent != expected.parent
        or source == destination
        or destination == expected
    ):
        raise DemoResetError(
            "Invalid demo key preservation paths."
        )

    if not source.is_file() or not destination.is_file():
        raise DemoResetError(
            "Source and destination databases must exist."
        )

    with closing(
        sqlite3.connect(
            source.as_uri() + "?mode=ro",
            uri=True,
        )
    ) as source_connection:

        source_connection.row_factory = sqlite3.Row

        rows = source_connection.execute(
            """
            SELECT
                d.id,
                d.owner_id,
                d.public_key,
                k.private_key
            FROM devices AS d
            JOIN simulated_device_keys AS k
                ON k.device_id = d.id
            ORDER BY d.id
            """
        ).fetchall()

    if len(rows) != 5:
        raise DemoResetError(
            "Existing demo signing keys are incomplete."
        )

    original_path = database.DATABASE_PATH

    try:
        database.DATABASE_PATH = destination

        with database.transaction() as connection:

            for row in rows:

                device = connection.execute(
                    """
                    SELECT owner_id
                    FROM devices
                    WHERE id = ?
                    """,
                    (row["id"],),
                ).fetchone()

                if (
                    device is None
                    or device["owner_id"] != row["owner_id"]
                ):
                    raise DemoResetError(
                        "Seeded device association mismatch."
                    )

                private_key = Ed25519PrivateKey.from_private_bytes(
                    row["private_key"]
                )

                calculated_public_key = base64.b64encode(
                    private_key.public_key().public_bytes(
                        Encoding.Raw,
                        PublicFormat.Raw,
                    )
                ).decode("ascii")

                if calculated_public_key != row["public_key"]:
                    raise DemoResetError(
                        "Existing signing key pair is inconsistent."
                    )

                cursor = connection.execute(
                    """
                    UPDATE simulated_device_keys
                    SET private_key = ?
                    WHERE device_id = ?
                    """,
                    (
                        row["private_key"],
                        row["id"],
                    ),
                )

                if cursor.rowcount != 1:
                    raise DemoResetError(
                        "Destination signing key is missing."
                    )

                connection.execute(
                    """
                    UPDATE devices
                    SET public_key = ?
                    WHERE id = ?
                    """,
                    (
                        row["public_key"],
                        row["id"],
                    ),
                )

    finally:
        database.DATABASE_PATH = original_path

# --------------------------------------------------
# Offline reset coordination
# --------------------------------------------------

from contextlib import contextmanager
from functools import wraps
from threading import Lock


_reset_operation_lock = Lock()


@contextmanager
def _exclusive_reset():

    if not _reset_operation_lock.acquire(
        blocking=False
    ):

        raise DemoResetError(
            "Another demo reset is already in progress."
        )

    try:

        active = validate_demo_environment()

        lock_path = active.parent / "demo-reset.lock"

        try:

            descriptor = os.open(
                lock_path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )

        except FileExistsError as exc:

            raise DemoResetError(
                "Another demo reset may be in progress, "
                "or a previous operation left a reset lock. "
                "Inspect the lock before attempting recovery."
            ) from exc

        try:

            os.write(
                descriptor,
                f"pid={os.getpid()}\n".encode("ascii"),
            )

            yield

        finally:

            os.close(descriptor)

            lock_path.unlink()

    finally:

        _reset_operation_lock.release()


def _coordinated_reset(function):

    @wraps(function)
    def wrapped(*, new_keys=False):

        if type(new_keys) is not bool:

            raise DemoResetError(
                "new_keys must be a boolean."
            )

        with _exclusive_reset():

            return function(
                new_keys=new_keys
            )

    return wrapped


@_coordinated_reset
@clock.preserve_clock_on_failure()
def reset_demo_database(
    *,
    new_keys: bool = False,
) -> dict:
    """Reset the dedicated local demonstration database.

    All backend processes must be stopped before calling.
    """

    import sqlite3
    from contextlib import closing
    from datetime import datetime, timezone
    from uuid import uuid4

    if type(new_keys) is not bool:
        raise DemoResetError(
            "new_keys must be a boolean."
        )

    active = validate_demo_environment()

    operation_id = uuid4().hex

    prepared = active.parent / (
        f"prepared-{operation_id}.db"
    )

    backup = None
    keys_preserved = False

    # Refuse databases with outstanding SQLite sidecar files.
    for suffix in ("-wal", "-shm", "-journal"):

        sidecar = Path(str(active) + suffix)

        if sidecar.exists():
            raise DemoResetError(
                "SQLite sidecar files exist. "
                "Stop the backend and close database connections "
                "before resetting."
            )

    try:
        # Prepare a fresh database first.
        prepare_demo_database(prepared)

        if active.exists():

            if not active.is_file():
                raise DemoResetError(
                    "Active database is not a regular file."
                )

            stamp = datetime.now(timezone.utc).strftime(
                "%Y%m%dT%H%M%SZ"
            )

            backup = active.parent / (
                f"demo-backup-{stamp}-{operation_id}.db"
            )

            # Preserve the old database using SQLite backup.
            with closing(
                sqlite3.connect(
                    active.as_uri() + "?mode=ro",
                    uri=True,
                )
            ) as source_connection:

                with closing(
                    sqlite3.connect(backup)
                ) as backup_connection:

                    source_connection.backup(
                        backup_connection
                    )

                    integrity = backup_connection.execute(
                        "PRAGMA integrity_check"
                    ).fetchone()[0]

                    if integrity != "ok":
                        raise DemoResetError(
                            "Database backup validation failed."
                        )

            # Refuse replacement if registered accounts exist.
            with closing(
                sqlite3.connect(
                    backup.as_uri() + "?mode=ro",
                    uri=True,
                )
            ) as account_check_connection:

                account_table = account_check_connection.execute(
                    """
                    SELECT 1
                    FROM sqlite_master
                    WHERE type = 'table'
                      AND name = 'account_credentials'
                    """
                ).fetchone()

                if account_table is not None:
                    registered_account = (
                        account_check_connection.execute(
                            "SELECT 1 FROM account_credentials LIMIT 1"
                        ).fetchone()
                    )

                    if registered_account is not None:
                        raise DemoResetError(
                            "Reset refused: registered accounts exist."
                        )

            # Keep existing signing keys by default.
            if not new_keys:

                preserve_demo_keys(
                    backup,
                    prepared,
                )

                keys_preserved = True

        # Validate the completed replacement.
        with closing(
            sqlite3.connect(
                prepared.as_uri() + "?mode=ro",
                uri=True,
            )
        ) as connection:

            integrity = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            if integrity != "ok":
                raise DemoResetError(
                    "Replacement database integrity check failed."
                )

            violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if violations:
                raise DemoResetError(
                    "Replacement database has foreign key violations."
                )

        # Activate only after successful preparation.
        os.replace(prepared, active)

        return {
            "databasePath": str(active),
            "backupPath": (
                str(backup)
                if backup is not None
                else None
            ),
            "keysPreserved": keys_preserved,
            "simulated": True,
        }

    finally:

        # Remove incomplete preparation files only.
        for suffix in ("", "-wal", "-shm", "-journal"):

            temporary_file = Path(
                str(prepared) + suffix
            )

            if temporary_file.is_file():
                temporary_file.unlink()

def main() -> None:
    """Command-line entry point for local demo reset."""

    import argparse
    import json
    import sqlite3

    parser = argparse.ArgumentParser(
        description=(
            "Reset the local DeepProof demonstration "
            "database. Stop all backend processes first."
        )
    )

    parser.add_argument(
        "--new-keys",
        action="store_true",
        help=(
            "Generate new simulated signing keys instead "
            "of preserving existing keys."
        ),
    )

    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Confirm the local demonstration reset.",
    )

    args = parser.parse_args()

    if not args.confirm:
        parser.error(
            "Reset requires --confirm. "
            "Ensure all backend processes are stopped."
        )

    try:
        result = reset_demo_database(
            new_keys=args.new_keys,
        )

    except (
        DemoResetError,
        sqlite3.Error,
        OSError,
        ValueError,
    ) as error:

        parser.exit(
            status=1,
            message=f"Demo reset failed: {error}\n",
        )

    print("DeepProof demonstration reset completed.")

    print(
        json.dumps(
            result,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
