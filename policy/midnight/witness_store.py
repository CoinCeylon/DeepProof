"""Internal encrypted witness storage using the authoritative credential database."""
import json
import secrets
import hmac
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.credential_commitment import calculate_credential_commitment


def initialize_witness_tables(connection):
    if not connection.in_transaction:
        raise RuntimeError('Active transaction required')
    connection.execute('''CREATE TABLE IF NOT EXISTS midnight_witnesses (
        credential_id TEXT PRIMARY KEY REFERENCES member_credentials(credential_id) ON DELETE RESTRICT,
        nonce BLOB NOT NULL CHECK(length(nonce)=12),
        ciphertext BLOB NOT NULL CHECK(length(ciphertext)=48),
        UNIQUE(nonce)
    ) STRICT''')


def _aad(record):
    return b'DeepProof:witness:v1\x00' + json.dumps([
        record['memberId'], record['credentialId'], record['credentialCommitment'],
        record['commitmentVersion'], record['credentialVersion']
    ], separators=(',', ':'), ensure_ascii=True).encode('ascii')


def _check(record, secret):
    if len(secret) != 32 or record['commitmentVersion'] != 1 or not hmac.compare_digest(
        calculate_credential_commitment(member_id=record['memberId'], credential_id=record['credentialId'], secret=secret),
        record['credentialCommitment']
    ):
        raise RuntimeError('Witness commitment mismatch')


class WitnessStore:
    def __init__(self, key):
        if not isinstance(key, bytes) or len(key) != 32:
            raise ValueError('AES-256 key required')
        self._cipher = AESGCM(key)

    def save(self, connection, record, secret):
        if not connection.in_transaction:
            raise RuntimeError('Active transaction required')
        _check(record, secret)
        nonce = secrets.token_bytes(12)
        ciphertext = self._cipher.encrypt(nonce, secret, _aad(record))
        connection.execute('INSERT INTO midnight_witnesses VALUES (?, ?, ?)',
                           (record['credentialId'], nonce, ciphertext))

    def load(self, connection, record):
        row = connection.execute('SELECT nonce, ciphertext FROM midnight_witnesses WHERE credential_id=?',
                                 (record['credentialId'],)).fetchone()
        if row is None:
            raise RuntimeError('Private witness unavailable')
        secret = self._cipher.decrypt(row[0], row[1], _aad(record))
        _check(record, secret)
        return secret
