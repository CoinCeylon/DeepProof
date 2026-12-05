"""Trusted internal service; not an HTTP endpoint or authorization boundary."""
from uuid import uuid4
from contextlib import contextmanager
from app import credential_registry as registry, membership_service, clock
from app.credential_commitment import generate_credential_secret


@contextmanager
def _atomic(connection):
    if not connection.in_transaction:
        raise RuntimeError('Active caller-owned transaction required')
    name = 'witness_' + uuid4().hex
    connection.execute(f'SAVEPOINT {name}')
    try:
        yield
    except BaseException:
        connection.execute(f'ROLLBACK TO {name}')
        connection.execute(f'RELEASE {name}')
        raise
    else:
        connection.execute(f'RELEASE {name}')


class CredentialProvisioning:
    def __init__(self, store):
        self._store = store

    def provision(self, *, connection, member_id, expires_at):
        """Idempotent initial issuance. Existing invalid credentials require explicit recovery."""
        with _atomic(connection):
            member = membership_service.get_member_by_id(member_id, connection=connection)
            if member is None or member['status'] != 'ACTIVE':
                raise RuntimeError('Active membership required')
            existing = registry.get_member_credential(member_id, connection=connection)
            if existing is not None:
                if not registry.is_credential_valid_at(existing['credentialId'], clock.now(), connection=connection):
                    raise RuntimeError('Credential renewal required')
                self._store.load(connection, existing)
                return existing
            secret = generate_credential_secret()
            record = registry.issue_credential_v1(member_id=member_id, secret=secret, expires_at=expires_at, connection=connection)
            self._store.save(connection, record, secret)
            return record

    def replace(self, *, connection, member_id, expected_credential_id, expires_at):
        """Explicit trusted replacement; caller must authorize recovery or renewal."""
        with _atomic(connection):
            secret = generate_credential_secret()
            record = registry.replace_credential_v1(member_id=member_id, expected_credential_id=expected_credential_id,
                                                     secret=secret, expires_at=expires_at, connection=connection)
            self._store.save(connection, record, secret)
            return record
