"""DeepProof - Independent Evidence Compatibility Tests."""

import sqlite3

from copy import deepcopy

import pytest

from request_management.app.services.request_api_dependencies import (
    AcceptedCorroboration,
)

from request_management.app.services.evidence_compatibility_service import (
    EvidenceCompatibilityError,
    CorroborationCompatibilityAdapter,
    convert_corroboration_record,
    convert_corroboration_records,
    PORTABLE_EVIDENCE_FIELDS,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

OTHER_REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440001"
)

CHALLENGE_ID = (
    "ch_550e8400-e29b-41d4-a716-446655440000"
)


# --------------------------------------------------
# 1. Controlled fixtures
# --------------------------------------------------

@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.execute("BEGIN")

    try:

        yield conn

    finally:

        conn.rollback()

        conn.close()


def make_record(
    member_id="member_perera_dilini",
    response="SUPPORTS_REQUEST",
):

    return {
        "signedPayload": {
            "version": 1,
            "requestId": REQUEST_ID,
            "requestHash": "a" * 64,
            "requesterId": "alex",
            "expectedSenderId": "mum",
            "deviceId": f"device_{member_id}",
            "decision": "CORROBORATED",
            "challengeId": CHALLENGE_ID,
            "challengeCommitment": "b" * 64,
            "policyVersion": 1,
            "expiresAt": "2026-11-26T12:10:00Z",
            "signedAt": "2026-11-26T12:06:00Z",
            "corroboratorId": member_id,
            "response": response,
        },
        "signature": "controlled-test-signature",
        "verified": True,
        "eligible": True,
        "receivedAt": "2026-11-26T12:06:01Z",
        "acceptedAt": "2026-11-26T12:06:02Z",
        "policyDecisionId": f"policy_{member_id}",
    }


@pytest.fixture
def records():

    return [
        make_record(),
        make_record(
            "member_perera_kamal",
            "RAISES_CONCERN",
        ),
    ]


# --------------------------------------------------
# 2. Successful conversion
# --------------------------------------------------

@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_supported_responses(response):

    record = make_record(response=response)

    evidence = convert_corroboration_record(
        record,
        request_id=REQUEST_ID,
    )

    assert evidence.signedPayload["response"] == response


def test_exact_portable_fields():

    record = make_record()

    evidence = convert_corroboration_record(
        record,
        request_id=REQUEST_ID,
    )

    result = evidence.model_dump()

    assert set(result) == PORTABLE_EVIDENCE_FIELDS

    assert result == {
        key: record[key]
        for key in PORTABLE_EVIDENCE_FIELDS
    }


def test_original_record_preserved():

    record = make_record()

    before = deepcopy(record)

    evidence = convert_corroboration_record(
        record,
        request_id=REQUEST_ID,
    )

    evidence.signedPayload["response"] = (
        "RAISES_CONCERN"
    )

    assert record == before


def test_waiting_status_conversion(
    records,
    connection,
):

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=lambda *args, **kwargs:
            records,
    )

    assert adapter.get_accepted_corroborations(
        request_id=REQUEST_ID,
        connection=connection,
    ) == [
        AcceptedCorroboration(
            "member_perera_dilini",
            "SUPPORTS_REQUEST",
        ),
        AcceptedCorroboration(
            "member_perera_kamal",
            "RAISES_CONCERN",
        ),
    ]


def test_empty_evidence():

    assert convert_corroboration_records(
        [],
        request_id=REQUEST_ID,
    ) == []


# --------------------------------------------------
# 3. Outer record validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "signedPayload",
        "signature",
        "verified",
        "eligible",
        "receivedAt",
        "acceptedAt",
        "policyDecisionId",
    ],
)
def test_missing_outer_field(field):

    record = make_record()

    del record[field]

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            record,
            request_id=REQUEST_ID,
        )


def test_extra_outer_field():

    record = make_record()

    record["corroboratorId"] = "duplicated-field"

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            record,
            request_id=REQUEST_ID,
        )


@pytest.mark.parametrize(
    "field",
    ["verified", "eligible"],
)
@pytest.mark.parametrize(
    "value",
    [False, None, 0, 1, "true", "false"],
)
def test_invalid_acceptance_flags(field, value):

    record = make_record()

    record[field] = value

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            record,
            request_id=REQUEST_ID,
        )


@pytest.mark.parametrize(
    "value",
    [None, {}, "evidence", 1, True, ()],
)
def test_invalid_collection_type(value):

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_records(
            value,
            request_id=REQUEST_ID,
        )


# --------------------------------------------------
# 4. Payload and request binding
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("requestId", OTHER_REQUEST_ID),
        ("requestHash", "invalid"),
        ("decision", "CONFIRMED"),
        ("response", "CONFIRMED"),
        ("corroboratorId", ""),
        ("corroboratorId", None),
        ("policyVersion", True),
        ("policyVersion", 0),
        ("version", True),
        ("challengeId", "invalid"),
        ("challengeCommitment", "invalid"),
        ("signedAt", "invalid"),
        ("expiresAt", "invalid"),
    ],
)
def test_invalid_payload(field, value):

    record = make_record()

    record["signedPayload"][field] = value

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            record,
            request_id=REQUEST_ID,
        )


def test_invalid_request_identifier():

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_records(
            [],
            request_id="invalid",
        )


def test_invalid_single_record_request_identifier():

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            make_record(),
            request_id="invalid",
        )


@pytest.mark.parametrize(
    "field",
    ["signature", "policyDecisionId"],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", None, 1],
)
def test_invalid_evidence_fields(field, value):

    record = make_record()

    record[field] = value

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            record,
            request_id=REQUEST_ID,
        )


# --------------------------------------------------
# 5. Historical timestamps
# --------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("receivedAt", "2026-11-26T12:05:59Z"),
        ("acceptedAt", "2026-11-26T12:06:00Z"),
        ("receivedAt", "2026-11-26T12:10:00Z"),
        ("acceptedAt", "2026-11-26T12:10:00Z"),
        ("acceptedAt", "2026-11-26T12:10:01Z"),
        ("receivedAt", "invalid"),
        ("acceptedAt", "2026-02-30T12:06:02Z"),
    ],
)
def test_invalid_acceptance_timestamp(field, value):

    record = make_record()

    record[field] = value

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_record(
            record,
            request_id=REQUEST_ID,
        )


# --------------------------------------------------
# 6. Collection consistency
# --------------------------------------------------

def test_duplicate_corroborator():

    record = make_record()

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_records(
            [record, deepcopy(record)],
            request_id=REQUEST_ID,
        )


def test_conflicting_duplicate_corroborator():

    records = [
        make_record(),
        make_record(response="RAISES_CONCERN"),
    ]

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_records(
            records,
            request_id=REQUEST_ID,
        )


def test_duplicate_policy_decision(records):

    records[1]["policyDecisionId"] = (
        records[0]["policyDecisionId"]
    )

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_records(
            records,
            request_id=REQUEST_ID,
        )


def test_incorrect_member_order(records):

    with pytest.raises(EvidenceCompatibilityError):

        convert_corroboration_records(
            list(reversed(records)),
            request_id=REQUEST_ID,
        )


def test_correct_member_order(records):

    evidence = convert_corroboration_records(
        records,
        request_id=REQUEST_ID,
    )

    assert [
        item.signedPayload["corroboratorId"]
        for item in evidence
    ] == [
        "member_perera_dilini",
        "member_perera_kamal",
    ]


# --------------------------------------------------
# 7. Connection and error handling
# --------------------------------------------------

def test_same_connection_forwarded(
    connection,
    records,
):

    def lookup(request_id, connection=None):

        assert request_id == REQUEST_ID

        assert connection is expected_connection

        assert connection.in_transaction

        return records

    expected_connection = connection

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=lookup,
    )

    result = adapter.get_portable_evidence(
        request_id=REQUEST_ID,
        connection=connection,
    )

    assert len(result) == 2

    assert connection.in_transaction

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1


def test_lookup_failure_propagates(connection):

    def lookup(*args, **kwargs):

        raise sqlite3.OperationalError(
            "Simulated database failure."
        )

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=lookup,
    )

    with pytest.raises(sqlite3.OperationalError):

        adapter.get_portable_evidence(
            request_id=REQUEST_ID,
            connection=connection,
        )

    assert connection.in_transaction


def test_empty_waiting_status(connection):

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=lambda *args, **kwargs: [],
    )

    assert adapter.get_accepted_corroborations(
        request_id=REQUEST_ID,
        connection=connection,
    ) == []


# --------------------------------------------------
# 8. Accepted membership identifiers
# --------------------------------------------------

@pytest.mark.parametrize(
    "ids",
    [
        frozenset(),
        frozenset({"member_perera_dilini"}),
        frozenset({
            "member_perera_dilini",
            "member_perera_kamal",
        }),
    ],
)
def test_accepted_ids(connection, ids):

    def lookup(request_id, connection=None):

        assert request_id == REQUEST_ID

        assert connection is expected_connection

        return ids

    expected_connection = connection

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=lambda *args, **kwargs: [],
        accepted_ids_lookup=lookup,
    )

    assert adapter.get_accepted_corroborator_ids(
        request_id=REQUEST_ID,
        connection=connection,
    ) == ids

    assert connection.in_transaction


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        {},
        {"member_perera_dilini"},
        frozenset({""}),
        frozenset({" "}),
        frozenset({1}),
    ],
)
def test_invalid_accepted_ids(connection, value):

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=lambda *args, **kwargs: [],
        accepted_ids_lookup=lambda *args, **kwargs:
            value,
    )

    with pytest.raises(EvidenceCompatibilityError):

        adapter.get_accepted_corroborator_ids(
            request_id=REQUEST_ID,
            connection=connection,
        )


def test_unconfigured_ids_lookup(connection):

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=lambda *args, **kwargs: [],
    )

    with pytest.raises(EvidenceCompatibilityError):

        adapter.get_accepted_corroborator_ids(
            request_id=REQUEST_ID,
            connection=connection,
        )


def test_ids_lookup_failure(connection):

    def lookup(*args, **kwargs):

        raise sqlite3.OperationalError(
            "Simulated database failure."
        )

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=lambda *args, **kwargs: [],
        accepted_ids_lookup=lookup,
    )

    with pytest.raises(sqlite3.OperationalError):

        adapter.get_accepted_corroborator_ids(
            request_id=REQUEST_ID,
            connection=connection,
        )

# --------------------------------------------------
# 9. Active transaction enforcement
# --------------------------------------------------

@pytest.mark.parametrize(
    "method_name",
    [
        "get_portable_evidence",
        "get_accepted_corroborations",
        "get_accepted_corroborator_ids",
    ],
)
def test_inactive_transaction_refused(
    connection,
    method_name,
):

    connection.rollback()

    def unexpected_lookup(*args, **kwargs):

        pytest.fail(
            "Provider must not be called "
            "without an active transaction."
        )

    adapter = CorroborationCompatibilityAdapter(
        verified_lookup=unexpected_lookup,
        accepted_ids_lookup=unexpected_lookup,
    )

    method = getattr(adapter, method_name)

    with pytest.raises(
        EvidenceCompatibilityError,
        match="Active evidence transaction required",
    ):

        method(
            request_id=REQUEST_ID,
            connection=connection,
        )

    assert not connection.in_transaction

    assert connection.execute(
        "SELECT 1"
    ).fetchone()[0] == 1
