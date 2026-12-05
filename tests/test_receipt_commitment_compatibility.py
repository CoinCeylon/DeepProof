"""Person 2 independent receipt commitment compatibility tests."""
import hashlib
import json
from pathlib import Path

import pytest
import rfc8785
from request_management.app.models.receipt_verification import ReceiptEnvelope

EXPECTED = 'a1088e6406943cad0173c56888a9430cdc8b5aa9a8c3eb351603b782fc3de8fd'
PREFIX = b'DeepProof:receipt:v1:'

@pytest.fixture
def vector():
    return json.loads((Path(__file__).parent / 'fixtures' / 'test-receipt.json').read_text(encoding='utf-8'))

def commitment(envelope):
    salt = bytes.fromhex(envelope['salt'])
    assert len(salt) == 32
    return hashlib.sha256(PREFIX + salt + rfc8785.dumps(envelope['receipt'])).hexdigest()

def test_reference_commitment(vector):
    assert len(vector['receipt']) == 9
    assert vector['cardano']['commitment'] == EXPECTED
    assert commitment(vector) == EXPECTED

def test_reordered_keys(vector):
    vector['receipt'] = dict(reversed(list(vector['receipt'].items())))
    assert commitment(vector) == EXPECTED

@pytest.mark.parametrize('field,value', [('reasonCode','THRESHOLD_NOT_MET'), ('requestHash','f'*64), ('policyVersion',2), ('createdAt','2026-11-23T12:10:01Z')])
def test_modified_receipt(vector, field, value):
    vector['receipt'][field] = value
    assert commitment(vector) != EXPECTED

def test_modified_salt(vector):
    vector['salt'] = 'ff' + vector['salt'][2:]
    assert commitment(vector) != EXPECTED

def test_metadata_excluded(vector):
    vector['cardano'].update(status='CONFIRMED', txHash='e'*64)
    assert commitment(vector) == EXPECTED

def test_hex_text_is_not_raw_salt(vector):
    wrong = hashlib.sha256(PREFIX + vector['salt'].encode('ascii') + rfc8785.dumps(vector['receipt'])).hexdigest()
    assert wrong != EXPECTED

def test_entire_envelope_is_not_inner_receipt(vector):
    wrong = hashlib.sha256(PREFIX + bytes.fromhex(vector['salt']) + rfc8785.dumps(vector)).hexdigest()
    assert wrong != EXPECTED

def test_model_round_trip(vector):
    restored = ReceiptEnvelope.model_validate(vector).model_dump(mode='json')
    assert restored == vector
    assert commitment(restored) == EXPECTED
