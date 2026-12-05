"""Component schema callback for the shared migration owner."""
from request_management.app.repositories.request_repository import initialize_request_tables
from request_management.app.repositories.challenge_repository import initialize_challenge_tables


def initialize_request_schema(*, connection):
    if not connection.in_transaction:
        raise RuntimeError('Active migration transaction required.')
    if connection.execute('PRAGMA foreign_keys').fetchone()[0] != 1:
        raise RuntimeError('Foreign keys must be enabled before migration.')
    initialize_request_tables(connection)
    initialize_challenge_tables(connection)
