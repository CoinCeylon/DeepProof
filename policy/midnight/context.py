"""Version 1 corroboration context. Construct only from authoritative records."""
import base64
import binascii
import hashlib
import json
import re
from datetime import datetime
from collections.abc import Mapping

DOMAIN = b'DEEPPROOF_CORROBORATION_CONTEXT_V1\x00'
FIELDS = frozenset('circleId requestId requestHash requesterId expectedSenderId corroboratorId deviceId action decision response challengeId challengeCommitment policyVersion expiresAt credentialId commitmentVersion credentialVersion'.split())
VERSIONS = frozenset(('policyVersion', 'commitmentVersion', 'credentialVersion'))
MAX_PROOF_BYTES = 65536


def canonical_context(context: Mapping) -> bytes:
    """RFC 8785 restricted to this schema: ASCII keys, strings, safe integers."""
    if not isinstance(context, Mapping) or set(context) != FIELDS:
        raise ValueError('Invalid context fields')
    for key, value in context.items():
        if key in VERSIONS:
            if type(value) is not int or not 1 <= value <= 2**53 - 1:
                raise ValueError('Invalid version')
        elif not isinstance(value, str) or not value or value != value.strip():
            raise ValueError('Invalid context string')
    for key in ('requestHash', 'challengeCommitment'):
        if not re.fullmatch('[0-9a-f]{64}', context[key]):
            raise ValueError('Invalid digest')
    if context['action'] != 'CORROBORATE' or context['decision'] != 'CORROBORATED' or context['response'] not in ('SUPPORTS_REQUEST', 'RAISES_CONCERN'):
        raise ValueError('Invalid corroboration action')
    if context['commitmentVersion'] != 1:
        raise ValueError('Unsupported commitment version')
    stamp = context['expiresAt']
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', stamp):
        raise ValueError('Invalid expiry')
    datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    # All keys are fixed ASCII and all numbers are positive safe integers.
    # JSON escaping and ordering therefore coincide with JCS for this schema.
    return json.dumps(dict(context), sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def context_digest(context: Mapping) -> str:
    return hashlib.sha256(DOMAIN + canonical_context(context)).hexdigest()


def decode_proof(proof: str) -> bytes:
    if not isinstance(proof, str) or not proof or len(proof) > 4 * ((MAX_PROOF_BYTES + 2) // 3):
        raise ValueError('Invalid proof length')
    try:
        raw = base64.b64decode(proof, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError('Invalid Base64 proof') from exc
    if not 0 < len(raw) <= MAX_PROOF_BYTES or base64.b64encode(raw).decode('ascii') != proof:
        raise ValueError('Noncanonical or oversized proof')
    return raw


def decoded_proof_digest(proof: str) -> str:
    return hashlib.sha256(decode_proof(proof)).hexdigest()


def public_inputs(context: Mapping, commitment: str) -> tuple[bytes, bytes, bytes, bytes]:
    digest = context_digest(context)
    if not isinstance(commitment, str) or not re.fullmatch('[0-9a-f]{64}', commitment):
        raise ValueError('Invalid credential commitment')
    return (hashlib.sha256(context['corroboratorId'].encode('utf-8')).digest(),
            hashlib.sha256(context['credentialId'].encode('utf-8')).digest(),
            bytes.fromhex(commitment), bytes.fromhex(digest))
