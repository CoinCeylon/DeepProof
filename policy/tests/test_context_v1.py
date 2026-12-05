import json
import hashlib
from pathlib import Path
import pytest
from policy.midnight.context import canonical_context, context_digest, decode_proof, decoded_proof_digest, public_inputs

VECTOR = json.loads((Path(__file__).parents[1] / 'midnight/test_vectors/context-v1.json').read_text())
C = VECTOR['context']


def test_vector():
    assert canonical_context(C).decode() == VECTOR['canonicalJson']
    assert context_digest(C) == VECTOR['contextDigest']
    assert [x.hex() for x in public_inputs(C, VECTOR['credentialCommitment'])] == VECTOR['publicInputs']
    assert context_digest(dict(reversed(list(C.items())))) == VECTOR['contextDigest']


@pytest.mark.parametrize('key', sorted(C))
def test_missing(key):
    with pytest.raises(ValueError):
        canonical_context({k:v for k,v in C.items() if k != key})


@pytest.mark.parametrize('key,value', [('extra',1),('policyVersion',True),('credentialVersion',2**53),('commitmentVersion',2),('requestHash','AB'*32),('expiresAt','2026-02-30T00:00:00Z'),('expiresAt','2026-12-03T12:00:00+00:00'),('response','CONFIRMED'),('decision','REJECTED'),('action','DIRECT'),('deviceId',None)])
def test_invalid(key,value):
    with pytest.raises(ValueError):
        canonical_context(dict(C, **{key:value}))


@pytest.mark.parametrize('key,value', [('deviceId','device_other'),('response','RAISES_CONCERN'),('credentialVersion',2),('expiresAt','2026-12-03T12:00:01Z'),('requesterId','member_other')])
def test_binding(key,value):
    assert context_digest(dict(C, **{key:value})) != context_digest(C)


@pytest.mark.parametrize('proof', ['', 'YQ', 'YR==', 'YQ==\n', '!!!!', 'YQ===', 'A'*87384])
def test_bad_proof(proof):
    with pytest.raises(ValueError):
        decode_proof(proof)


def test_decoded_digest():
    assert decode_proof('YQ==') == b'a'
    assert decoded_proof_digest('YQ==') == hashlib.sha256(b'a').hexdigest()
