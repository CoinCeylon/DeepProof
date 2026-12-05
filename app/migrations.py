"""Shared, dependency-aware SQLite migration mechanism.

Migration identifiers are immutable after release.

Migration callbacks must use the supplied connection and
must not commit, roll back, close the connection, execute
transaction-control statements or use executescript().

The caller owns the outer BEGIN IMMEDIATE transaction.
"""

import re
import sqlite3

from dataclasses import dataclass
from typing import Callable

from app import clock


class MigrationError(RuntimeError):
    """A migration could not be applied safely."""


@dataclass(frozen=True)
class Migration:
    migration_id: str
    description: str
    apply: Callable[[sqlite3.Connection], None]
    dependencies: tuple[str, ...] = ()


_ID_PATTERN = re.compile(
    r"[a-z][a-z0-9_]*\.[0-9]{4}\.[a-z][a-z0-9_]*"
)


def _validate_identifier(value):
    if (
        not isinstance(value, str)
        or _ID_PATTERN.fullmatch(value) is None
    ):
        raise MigrationError(
            "Invalid migration identifier."
        )


def _require_transaction(connection):
    if not connection.in_transaction:
        raise MigrationError(
            "Active caller-owned transaction required."
        )

    enabled = connection.execute(
        "PRAGMA foreign_keys"
    ).fetchone()[0]

    if enabled != 1:
        raise MigrationError(
            "Foreign key enforcement must be enabled."
        )


def _initialize_registry(connection):
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            migration_id TEXT PRIMARY KEY,
            description TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
        """
    )


def _applied_records(connection):
    return {
        row[0]: {
            "description": row[1],
            "applied_at": row[2],
        }
        for row in connection.execute(
            """
            SELECT migration_id,
                   description,
                   applied_at
            FROM schema_migrations
            """
        )
    }


def _validate_registry(migrations):
    registered = {}

    for migration in migrations:
        if not isinstance(migration, Migration):
            raise MigrationError(
                "Migration definition required."
            )

        migration_id = migration.migration_id

        _validate_identifier(migration_id)

        if migration_id in registered:
            raise MigrationError(
                "Duplicate migration identifier: "
                + migration_id
            )

        if (
            not isinstance(migration.description, str)
            or not migration.description.strip()
        ):
            raise MigrationError(
                "Migration description required."
            )

        if not callable(migration.apply):
            raise MigrationError(
                "Migration callback required."
            )

        if not isinstance(
            migration.dependencies,
            tuple,
        ):
            raise MigrationError(
                "Dependencies must be a tuple."
            )

        for dependency in migration.dependencies:
            _validate_identifier(dependency)

            if dependency == migration_id:
                raise MigrationError(
                    "Self-dependent migration."
                )

        if len(set(migration.dependencies)) != len(
            migration.dependencies
        ):
            raise MigrationError(
                "Duplicate migration dependency."
            )

        registered[migration_id] = migration

    return registered


def _resolve_order(registered, applied):
    ordered = []
    visiting = set()
    visited = set()

    def visit(migration_id):
        if migration_id in visited:
            return

        if migration_id in visiting:
            raise MigrationError(
                "Circular migration dependency."
            )

        if migration_id not in registered:
            if migration_id in applied:
                return

            raise MigrationError(
                "Missing migration dependency: "
                + migration_id
            )

        visiting.add(migration_id)

        migration = registered[migration_id]

        for dependency in sorted(
            migration.dependencies
        ):
            visit(dependency)

        visiting.remove(migration_id)
        visited.add(migration_id)

        ordered.append(migration)

    for migration_id in sorted(registered):
        visit(migration_id)

    return ordered


def _run_migration_callback(connection, migration):
    """Prevent accidental transaction control during migration.

    The migration runner must have exclusive use of this
    connection and must own its SQLite authorizer configuration.
    This is a programming safeguard, not a sandbox for
    untrusted Python callbacks.
    """

    forbidden_actions = {
        sqlite3.SQLITE_TRANSACTION,
        sqlite3.SQLITE_SAVEPOINT,
        sqlite3.SQLITE_ATTACH,
        sqlite3.SQLITE_DETACH,
    }

    refused = False

    def authorize(action, arg1, arg2, database, trigger):
        nonlocal refused

        if action in forbidden_actions:
            refused = True
            return sqlite3.SQLITE_DENY

        if action == sqlite3.SQLITE_PRAGMA:
            pragma = (arg1 or "").lower()

            if pragma in {
                "foreign_keys",
                "defer_foreign_keys",
                "writable_schema",
                "journal_mode",
                "locking_mode",
                "ignore_check_constraints",
                "recursive_triggers",
            } and arg2 is not None:
                refused = True
                return sqlite3.SQLITE_DENY

        if action in {
            sqlite3.SQLITE_INSERT,
            sqlite3.SQLITE_UPDATE,
            sqlite3.SQLITE_DELETE,
        } and arg1 == "schema_migrations":
            refused = True
            return sqlite3.SQLITE_DENY

        if action == sqlite3.SQLITE_DROP_TABLE:
            if arg1 == "schema_migrations":
                refused = True
                return sqlite3.SQLITE_DENY

        if action == sqlite3.SQLITE_ALTER_TABLE:
            if arg2 == "schema_migrations":
                refused = True
                return sqlite3.SQLITE_DENY

        return sqlite3.SQLITE_OK

    connection.set_authorizer(authorize)

    try:
        migration.apply(connection)

        if refused:
            raise MigrationError(
                "Migration attempted a forbidden operation."
            )

    finally:
        connection.set_authorizer(None)

    _require_transaction(connection)


def apply_migrations(
    *,
    connection: sqlite3.Connection,
    migrations,
) -> tuple[str, ...]:
    """Apply pending migrations in dependency order.

    Return only identifiers applied by this invocation.

    Registry changes and migration callbacks participate in
    the caller's transaction. The caller must roll back the
    outer transaction if this function fails.
    """

    _require_transaction(connection)

    registered = _validate_registry(migrations)

    _initialize_registry(connection)

    applied = _applied_records(connection)

    ordered = _resolve_order(
        registered,
        applied,
    )

    # Validate previously applied migration metadata before
    # executing any pending migration callbacks.

    for migration in ordered:
        migration_id = migration.migration_id

        if migration_id not in applied:
            continue

        if (
            applied[migration_id]["description"]
            != migration.description
        ):
            raise MigrationError(
                "Applied migration metadata differs: "
                + migration_id
            )

        if any(
            dependency not in applied
            for dependency in migration.dependencies
        ):
            raise MigrationError(
                "Applied migration dependency is missing: "
                + migration_id
            )

    violations = connection.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if violations:
        raise MigrationError(
            "Existing database foreign key violations."
        )

    completed = []

    for migration in ordered:
        migration_id = migration.migration_id

        if migration_id in applied:
            continue

        try:
            _run_migration_callback(connection, migration)

            _require_transaction(connection)

            violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if violations:
                raise MigrationError(
                    "Migration introduced foreign key violations."
                )

            applied_at = clock.format_internal_timestamp(
                clock.real_now()
            )

            connection.execute(
                """
                INSERT INTO schema_migrations (
                    migration_id,
                    description,
                    applied_at
                )
                VALUES (?, ?, ?)
                """,
                (
                    migration_id,
                    migration.description,
                    applied_at,
                ),
            )

        except Exception as exc:
            raise MigrationError(
                "Migration failed: " + migration_id
            ) from exc

        applied[migration_id] = {
            "description": migration.description,
            "applied_at": applied_at,
        }

        completed.append(migration_id)

    return tuple(completed)
