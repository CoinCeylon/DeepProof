
"""Tests for Person 4 authoritative verification support."""

import base64
import sqlite3
from app.cardano_client import CardanoUnavailableError

from shared.receipt_commitment import compute_receipt_commitment
from copy import deepcopy

import pytest

from app.receipt_service import (
    build_receipt,
    to_portable_evidence,
)

from app.receipt_verification_support import (
    verify_corroboration_record,
    verify_finalised_receipt,
    verify_persisted_receipt_identity,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

RECEIPT_ID = (
    "rcpt_550e8400-e29b-41d4-a716-446655440001"
)

OTHER_REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440099"
)

FINALISED_AT = "2026-11-26T12:10:00Z"


def make_corroboration(
    member_id="member_perera_dilini",
    policy_id="policy_dilini",
):
    return {
        "signedPayload": {
            "version": 1,
            "requestId": REQUEST_ID,
            "requestHash": "a" * 64,
            "requesterId": "alex",
            "expectedSenderId": "mum",
            "deviceId": "device_dilini_01",
            "decision": "CORROBORATED",
            "corroboratorId": member_id,
            "response": "SUPPORTS_REQUEST",
            "challengeId": (
                "ch_550e8400-e29b-41d4-a716-446655440002"
            ),
            "challengeCommitment": "b" * 64,
            "policyVersion": 1,
            "expiresAt": FINALISED_AT,
            "signedAt": "2026-11-26T12:05:00Z",
        },
        "signature": base64.b64encode(
            bytes(64)
        ).decode("ascii"),
        "receivedAt": "2026-11-26T12:05:01Z",
        "acceptedAt": "2026-11-26T12:05:02Z",
        "policyDecisionId": policy_id,
        "verified": True,
        "eligible": True,
    }


def make_direct_decision():
    record = make_corroboration()

    payload = record["signedPayload"]

    del payload["corroboratorId"]
    del payload["response"]

    payload["decision"] = "CONFIRMED"
    payload["deviceId"] = "device_mum_01"
    payload["signedAt"] = "2026-11-26T12:06:00Z"

    record["receivedAt"] = "2026-11-26T12:06:01Z"
    record["acceptedAt"] = "2026-11-26T12:06:02Z"
    record["policyDecisionId"] = "policy_direct"

    del record["verified"]
    del record["eligible"]

    return record


@pytest.fixture
def stored_record():
    return make_corroboration()


@pytest.fixture
def portable_evidence(stored_record):
    return to_portable_evidence(stored_record)


def check_record(evidence, records):
    def provider(request_id, connection=None):
        assert request_id == REQUEST_ID
        return deepcopy(records)

    return verify_corroboration_record(
        request_id=REQUEST_ID,
        evidence=evidence,
        corroboration_provider=provider,
    )


def test_exact_accepted_record_matches(
    portable_evidence,
    stored_record,
):
    assert check_record(
        portable_evidence,
        [stored_record],
    ) is True


@pytest.mark.parametrize(
    "field,value",
    [
        (
            "signature",
            base64.b64encode(
                bytes([1]) * 64
            ).decode("ascii"),
        ),
        (
            "receivedAt",
            "2026-11-26T12:05:00Z",
        ),
        (
            "acceptedAt",
            "2026-11-26T12:05:03Z",
        ),
        (
            "policyDecisionId",
            "different_policy",
        ),
    ],
)
def test_modified_evidence_metadata(
    portable_evidence,
    stored_record,
    field,
    value,
):
    portable_evidence[field] = value

    assert check_record(
        portable_evidence,
        [stored_record],
    ) is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestHash", "c" * 64),
        ("deviceId", "different_device"),
        ("response", "RAISES_CONCERN"),
        ("policyVersion", 2),
        ("corroboratorId", "unknown_member"),
        ("requestId", OTHER_REQUEST_ID),
        ("decision", "CONFIRMED"),
    ],
)
def test_modified_signed_payload(
    portable_evidence,
    stored_record,
    field,
    value,
):
    portable_evidence["signedPayload"][field] = value

    assert check_record(
        portable_evidence,
        [stored_record],
    ) is False


def test_missing_accepted_record(portable_evidence):
    assert check_record(
        portable_evidence,
        [],
    ) is False


@pytest.mark.parametrize(
    "records",
    [None, {}, "invalid"],
)
def test_unavailable_record_collection(
    portable_evidence,
    records,
):
    assert check_record(
        portable_evidence,
        records,
    ) is None


@pytest.mark.parametrize(
    "flag",
    ["verified", "eligible"],
)
def test_untrusted_authoritative_record(
    portable_evidence,
    stored_record,
    flag,
):
    stored_record[flag] = False

    assert check_record(
        portable_evidence,
        [stored_record],
    ) is None


def test_duplicate_authoritative_records(
    portable_evidence,
    stored_record,
):
    assert check_record(
        portable_evidence,
        [
            stored_record,
            deepcopy(stored_record),
        ],
    ) is None


def test_record_provider_database_failure(
    portable_evidence,
):
    def unavailable(request_id, connection=None):
        raise sqlite3.OperationalError(
            "Storage unavailable"
        )

    assert verify_corroboration_record(
        request_id=REQUEST_ID,
        evidence=portable_evidence,
        corroboration_provider=unavailable,
    ) is None


def test_record_verification_does_not_modify_input(
    portable_evidence,
    stored_record,
):
    original = deepcopy(portable_evidence)

    assert check_record(
        portable_evidence,
        [stored_record],
    ) is True

    assert portable_evidence == original


def test_nonportable_evidence_rejected(
    portable_evidence,
    stored_record,
):
    portable_evidence["eligible"] = True

    assert check_record(
        portable_evidence,
        [stored_record],
    ) is False


@pytest.fixture
def verification_harness():

    state = {
        "finalisation": {
            "requestId": REQUEST_ID,
            "requestHash": "a" * 64,
            "outcome": "UNVERIFIED",
            "reasonCode": "NO_CORROBORATION",
            "policyVersion": 1,
            "isFinal": True,
            "finalisedAt": FINALISED_AT,
        },
        "direct": None,
        "corroborations": [],
        "connections": [],
        "reads": [],
    }

    def connection_factory():
        connection = sqlite3.connect(":memory:")
        state["connections"].append(connection)
        return connection

    def read_provider(key):
        def provider(request_id, connection=None):
            assert request_id == REQUEST_ID
            assert connection.in_transaction

            assert connection is (
                state["connections"][-1]
            )

            state["reads"].append(key)

            return deepcopy(state[key])

        return provider

    def verify(receipt, **overrides):
        dependencies = {
            "connection_factory": connection_factory,
            "finalisation_provider": read_provider(
                "finalisation"
            ),
            "sender_decision_provider": read_provider(
                "direct"
            ),
            "corroboration_provider": read_provider(
                "corroborations"
            ),
        }

        dependencies.update(overrides)

        return verify_finalised_receipt(
            receipt=receipt,
            **dependencies,
        )

    def make_receipt():
        finalisation = state["finalisation"]

        evidence = []

        if state["direct"] is not None:
            evidence.append(state["direct"])

        evidence.extend(state["corroborations"])

        return build_receipt(
            receipt_id=RECEIPT_ID,
            request_id=REQUEST_ID,
            request_hash=finalisation["requestHash"],
            outcome=finalisation["outcome"],
            policy_version=finalisation["policyVersion"],
            reason_code=finalisation["reasonCode"],
            finalised_at=finalisation["finalisedAt"],
            accepted_evidence=evidence,
        )

    return state, verify, make_receipt


def configure_corroborated_outcome(state):
    state["finalisation"]["outcome"] = (
        "CORROBORATED_NOT_AUTHORISED"
    )

    state["finalisation"]["reasonCode"] = (
        "THRESHOLD_MET"
    )

    state["corroborations"] = [
        make_corroboration(),
        make_corroboration(
            "member_perera_kamal",
            "policy_kamal",
        ),
    ]

    state["corroborations"][1]["signedPayload"][
        "deviceId"
    ] = "device_kamal_01"


def test_finalised_empty_receipt_matches(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    assert verify(make_receipt()) is True


def test_finalised_corroborated_receipt_matches(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    configure_corroborated_outcome(state)

    assert verify(make_receipt()) is True


def test_finalised_direct_receipt_matches(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    state["direct"] = make_direct_decision()

    state["finalisation"]["outcome"] = (
        "DIRECTLY_AUTHORISED"
    )

    state["finalisation"]["reasonCode"] = (
        "SENDER_CONFIRMED"
    )

    assert verify(make_receipt()) is True


def test_finalised_mixed_receipt_matches(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    configure_corroborated_outcome(state)

    state["direct"] = make_direct_decision()

    state["finalisation"]["outcome"] = (
        "DIRECTLY_AUTHORISED"
    )

    state["finalisation"]["reasonCode"] = (
        "SENDER_CONFIRMED"
    )

    assert verify(make_receipt()) is True


def test_omitted_accepted_evidence_detected(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    configure_corroborated_outcome(state)

    receipt = make_receipt()

    receipt["evidence"].pop()

    assert verify(receipt) is False


def test_added_evidence_detected(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    configure_corroborated_outcome(state)

    receipt = make_receipt()

    receipt["evidence"].append(
        to_portable_evidence(
            make_corroboration(
                "member_perera_zara",
                "policy_zara",
            )
        )
    )

    assert verify(receipt) is False


def test_changed_final_outcome_detected(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    configure_corroborated_outcome(state)

    receipt = make_receipt()

    receipt["outcome"] = "UNVERIFIED"
    receipt["reasonCode"] = "THRESHOLD_NOT_MET"

    assert verify(receipt) is False


def test_changed_finalisation_timestamp(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()

    receipt["createdAt"] = (
        "2026-11-26T12:11:00Z"
    )

    assert verify(receipt) is False


def test_changed_request_hash(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()
    receipt["requestHash"] = "c" * 64

    assert verify(receipt) is False


def test_changed_policy_version(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()
    receipt["policyVersion"] = 2

    assert verify(receipt) is False


def test_missing_finalisation_is_undetermined(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()
    state["finalisation"] = None

    assert verify(receipt) is None


def test_nonfinal_request_rejected(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()

    state["finalisation"]["isFinal"] = False

    assert verify(receipt) is False


def test_incomplete_finalisation_is_undetermined(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()

    del state["finalisation"]["policyVersion"]

    assert verify(receipt) is None


def test_missing_corroboration_provider_data(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()

    state["corroborations"] = None

    assert verify(receipt) is None


def test_invalid_authoritative_direct_decision(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()
    state["direct"] = {}

    assert verify(receipt) is None


def test_invalid_receipt_rejected_before_database(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()
    receipt["version"] = 2

    assert verify(receipt) is False
    assert state["connections"] == []


@pytest.mark.parametrize(
    "provider_name",
    [
        "finalisation_provider",
        "sender_decision_provider",
        "corroboration_provider",
    ],
)
def test_authoritative_provider_failure(
    verification_harness,
    provider_name,
):
    state, verify, make_receipt = verification_harness

    def unavailable(request_id, connection=None):
        raise sqlite3.OperationalError(
            "Authoritative storage unavailable"
        )

    assert verify(
        make_receipt(),
        **{provider_name: unavailable},
    ) is None


def test_all_reads_share_one_snapshot(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    assert verify(make_receipt()) is True

    assert len(state["connections"]) == 1

    assert state["reads"] == [
        "finalisation",
        "direct",
        "corroborations",
    ]


def test_connection_closed_after_verification(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    assert verify(make_receipt()) is True

    connection = state["connections"][0]

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_connection_closed_after_provider_failure(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    def unavailable(request_id, connection=None):
        raise sqlite3.OperationalError(
            "Database unavailable"
        )

    assert verify(
        make_receipt(),
        finalisation_provider=unavailable,
    ) is None

    with pytest.raises(sqlite3.ProgrammingError):
        state["connections"][0].execute("SELECT 1")


def test_receipt_verification_does_not_modify_input(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()
    original = deepcopy(receipt)

    assert verify(receipt) is True
    assert receipt == original

# ---------------------------------------------------------
# Final authoritative verification regression
# ---------------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("signature", "invalid_signature"),
        ("policyDecisionId", ""),
        ("receivedAt", "invalid_timestamp"),
        ("acceptedAt", "2026-11-26T12:04:00Z"),
        ("acceptedAt", FINALISED_AT),
    ],
)
def test_malformed_matching_evidence_metadata(
    stored_record,
    field,
    value,
):
    stored_record[field] = value

    supplied = to_portable_evidence(stored_record)

    assert check_record(
        supplied,
        [stored_record],
    ) is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", 2),
        ("version", True),
        ("requestHash", "invalid_hash"),
        ("challengeId", "invalid_challenge"),
        ("challengeCommitment", "invalid_commitment"),
        ("policyVersion", 0),
        ("policyVersion", True),
        ("response", "INVALID_RESPONSE"),
        ("deviceId", ""),
        ("signedAt", "invalid_timestamp"),
        ("expiresAt", "2026-11-26T12:04:00Z"),
        ("requesterId", "mum"),
    ],
)
def test_malformed_matching_signed_payload(
    stored_record,
    field,
    value,
):
    stored_record["signedPayload"][field] = value

    supplied = to_portable_evidence(stored_record)

    assert check_record(
        supplied,
        [stored_record],
    ) is False


def test_matching_payload_missing_required_field(
    stored_record,
):
    del stored_record["signedPayload"]["challengeId"]

    supplied = to_portable_evidence(stored_record)

    assert check_record(
        supplied,
        [stored_record],
    ) is False


def test_matching_payload_unexpected_field(
    stored_record,
):
    stored_record["signedPayload"]["unexpected"] = True

    supplied = to_portable_evidence(stored_record)

    assert check_record(
        supplied,
        [stored_record],
    ) is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("signature", "invalid_signature"),
        ("policyDecisionId", ""),
        ("receivedAt", "invalid_timestamp"),
        ("acceptedAt", FINALISED_AT),
    ],
)
def test_malformed_authoritative_metadata(
    portable_evidence,
    stored_record,
    field,
    value,
):
    stored_record[field] = value

    assert check_record(
        portable_evidence,
        [stored_record],
    ) is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("requestHash", "invalid_hash"),
        ("policyVersion", 0),
        ("response", "INVALID_RESPONSE"),
        ("challengeCommitment", ""),
        ("deviceId", ""),
    ],
)
def test_malformed_authoritative_payload(
    portable_evidence,
    stored_record,
    field,
    value,
):
    stored_record["signedPayload"][field] = value

    assert check_record(
        portable_evidence,
        [stored_record],
    ) is None


def test_malformed_unrelated_authoritative_record(
    portable_evidence,
    stored_record,
):
    other = make_corroboration(
        "member_perera_kamal",
        "policy_kamal",
    )

    other["signature"] = "invalid_signature"

    assert check_record(
        portable_evidence,
        [stored_record, other],
    ) is None


def test_malformed_evidence_rejected_before_provider(
    portable_evidence,
):
    portable_evidence["signature"] = "invalid"

    calls = []

    def provider(request_id, connection=None):
        calls.append(request_id)
        return []

    result = verify_corroboration_record(
        request_id=REQUEST_ID,
        evidence=portable_evidence,
        corroboration_provider=provider,
    )

    assert result is False
    assert calls == []


@pytest.mark.parametrize(
    "failure_stage",
    ["rollback", "close", "both"],
)
def test_database_cleanup_failure_is_undetermined(
    verification_harness,
    failure_stage,
):
    state, verify, make_receipt = verification_harness

    events = []

    class CleanupFailureConnection(sqlite3.Connection):

        def rollback(self):
            events.append("rollback")

            if failure_stage in ("rollback", "both"):
                raise sqlite3.OperationalError(
                    "Rollback failed"
                )

            return super().rollback()

        def close(self):
            events.append("close")

            super().close()

            if failure_stage in ("close", "both"):
                raise sqlite3.OperationalError(
                    "Close failed"
                )

    def connection_factory():
        connection = sqlite3.connect(
            ":memory:",
            factory=CleanupFailureConnection,
        )

        state["connections"].append(connection)

        return connection

    result = verify(
        make_receipt(),
        connection_factory=connection_factory,
    )

    assert result is None

    assert events == [
        "rollback",
        "close",
    ]

    with pytest.raises(sqlite3.ProgrammingError):
        state["connections"][0].execute("SELECT 1")


def test_cleanup_failure_after_provider_failure(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    events = []

    class CleanupFailureConnection(sqlite3.Connection):

        def rollback(self):
            events.append("rollback")

            raise sqlite3.OperationalError(
                "Rollback failed"
            )

        def close(self):
            events.append("close")
            super().close()

    def connection_factory():
        connection = sqlite3.connect(
            ":memory:",
            factory=CleanupFailureConnection,
        )

        state["connections"].append(connection)

        return connection

    def unavailable(request_id, connection=None):
        raise sqlite3.OperationalError(
            "Authoritative provider unavailable"
        )

    result = verify(
        make_receipt(),
        connection_factory=connection_factory,
        finalisation_provider=unavailable,
    )

    assert result is None

    assert events == [
        "rollback",
        "close",
    ]


    # ---------------------------------------------------------
# Caller-owned connection verification regression
# Step 73.10B.5
# ---------------------------------------------------------


@pytest.mark.parametrize(
    "scenario,expected",
    [
        ("valid", True),
        ("mismatch", False),
        ("nonfinal", False),
        ("missing_finalisation", None),
        ("invalid_receipt", False),
    ],
)
def test_caller_owned_connection_preserved(
    verification_harness,
    scenario,
    expected,
):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()

    if scenario == "mismatch":
        receipt["requestHash"] = "c" * 64

    elif scenario == "nonfinal":
        state["finalisation"]["isFinal"] = False

    elif scenario == "missing_finalisation":
        state["finalisation"] = None

    elif scenario == "invalid_receipt":
        receipt["version"] = 2

    connection = sqlite3.connect(":memory:")

    try:
        connection.execute(
            "CREATE TABLE ownership_probe (value INTEGER)"
        )

        connection.execute("BEGIN")

        connection.execute(
            "INSERT INTO ownership_probe VALUES (1)"
        )

        state["connections"].append(connection)

        statements = []
        connection.set_trace_callback(statements.append)

        def forbidden_factory():
            pytest.fail(
                "Caller-owned connection must be reused"
            )

        result = verify(
            receipt,
            connection=connection,
            connection_factory=forbidden_factory,
        )

        assert result is expected
        assert connection.in_transaction is True

        assert connection.execute(
            "SELECT value FROM ownership_probe"
        ).fetchall() == [(1,)]

        assert not any(
            statement.strip().upper().startswith(
                ("BEGIN", "COMMIT", "ROLLBACK")
            )
            for statement in statements
        )

        connection.rollback()

        assert connection.execute(
            "SELECT value FROM ownership_probe"
        ).fetchall() == []

    finally:
        connection.close()


def test_caller_owned_connection_shared_by_all_providers(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    connection = sqlite3.connect(":memory:")

    try:
        connection.execute("BEGIN")
        state["connections"].append(connection)

        assert verify(
            make_receipt(),
            connection=connection,
            connection_factory=None,
        ) is True

        assert state["reads"] == [
            "finalisation",
            "direct",
            "corroborations",
        ]

        assert state["connections"] == [connection]
        assert connection.in_transaction is True

    finally:
        connection.rollback()
        connection.close()


def test_inactive_caller_owned_connection_rejected(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    connection = sqlite3.connect(":memory:")

    try:
        assert connection.in_transaction is False

        assert verify(
            make_receipt(),
            connection=connection,
            connection_factory=None,
        ) is None

        assert state["reads"] == []
        assert connection.in_transaction is False

        assert connection.execute(
            "SELECT 1"
        ).fetchone() == (1,)

    finally:
        connection.close()


@pytest.mark.parametrize(
    "provider_name",
    [
        "finalisation_provider",
        "sender_decision_provider",
        "corroboration_provider",
    ],
)
def test_caller_owned_connection_survives_provider_failure(
    verification_harness,
    provider_name,
):
    state, verify, make_receipt = verification_harness

    connection = sqlite3.connect(":memory:")

    try:
        connection.execute("BEGIN")
        state["connections"].append(connection)

        def unavailable(request_id, connection=None):
            raise sqlite3.OperationalError(
                "Authoritative provider unavailable"
            )

        result = verify(
            make_receipt(),
            connection=connection,
            connection_factory=None,
            **{provider_name: unavailable},
        )

        assert result is None
        assert connection.in_transaction is True

        assert connection.execute(
            "SELECT 1"
        ).fetchone() == (1,)

    finally:
        connection.rollback()
        connection.close()


def test_missing_verification_connection_and_factory(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    assert verify(
        make_receipt(),
        connection=None,
        connection_factory=None,
    ) is None

    assert state["reads"] == []
    assert state["connections"] == []


def test_closed_caller_owned_connection(
    verification_harness,
):
    state, verify, make_receipt = verification_harness

    connection = sqlite3.connect(":memory:")
    connection.close()

    assert verify(
        make_receipt(),
        connection=connection,
        connection_factory=None,
    ) is None

    assert state["reads"] == []

    # ---------------------------------------------------------
# Authoritative persisted receipt identity regression
# Step 73.10C.2
# ---------------------------------------------------------


OTHER_RECEIPT_ID = (
    "rcpt_550e8400-e29b-41d4-a716-446655440099"
)


@pytest.fixture
def persisted_receipt_envelope(verification_harness):
    state, verify, make_receipt = verification_harness

    receipt = make_receipt()
    salt = "ab" * 32

    return {
        "receipt": receipt,
        "salt": salt,
        "cardano": {
            "network": "preprod",
            "metadataLabel": 2026,
            "commitment": compute_receipt_commitment(
                receipt,
                salt,
            ),
            "txHash": "c" * 64,
            "status": "CONFIRMED",
        },
    }


def test_persisted_receipt_identity_matches(
    persisted_receipt_envelope,
):
    calls = []

    def lookup(request_id):
        calls.append(request_id)
        return deepcopy(persisted_receipt_envelope)

    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider=lookup,
    ) is True

    assert calls == [REQUEST_ID]


def test_existing_nondeterministic_receipt_identity(
    persisted_receipt_envelope,
):
    from app.receipt_service import derive_receipt_id

    envelope = persisted_receipt_envelope

    envelope["receipt"]["receiptId"] = OTHER_RECEIPT_ID

    envelope["cardano"]["commitment"] = (
        compute_receipt_commitment(
            envelope["receipt"],
            envelope["salt"],
        )
    )

    assert OTHER_RECEIPT_ID != derive_receipt_id(
        REQUEST_ID
    )

    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=OTHER_RECEIPT_ID,
        receipt_lookup_provider=lambda _: envelope,
    ) is True


def test_different_persisted_receipt_identity(
    persisted_receipt_envelope,
):
    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=OTHER_RECEIPT_ID,
        receipt_lookup_provider=lambda _: (
            persisted_receipt_envelope
        ),
    ) is False


@pytest.mark.parametrize(
    "request_id,receipt_id",
    [
        ("invalid", RECEIPT_ID),
        (REQUEST_ID, "invalid"),
        (None, RECEIPT_ID),
        (REQUEST_ID, None),
        (
            "req_" + REQUEST_ID[4:].upper(),
            RECEIPT_ID,
        ),
        (
            REQUEST_ID,
            "rcpt_" + RECEIPT_ID[5:].upper(),
        ),
        (
            REQUEST_ID.replace("e29b", "E29b"),
            RECEIPT_ID,
        ),
        (
            REQUEST_ID,
            RECEIPT_ID.replace("e29b", "E29b"),
        ),
    ],
)
def test_invalid_receipt_identity_rejected_before_lookup(
    request_id,
    receipt_id,
):
    def forbidden_lookup(_):
        pytest.fail(
            "Invalid identifiers must not reach storage"
        )

    assert verify_persisted_receipt_identity(
        request_id=request_id,
        receipt_id=receipt_id,
        receipt_lookup_provider=forbidden_lookup,
    ) is False


def test_missing_persisted_receipt_identity():
    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider=lambda _: None,
    ) is None


@pytest.mark.parametrize(
    "error",
    [
        CardanoUnavailableError(
            "Cardano storage unavailable"
        ),
        sqlite3.OperationalError(
            "Database unavailable"
        ),
        OSError("Connection failed"),
        RuntimeError("Lookup failed"),
    ],
)
def test_persisted_receipt_lookup_failure(error):
    def unavailable(_):
        raise error

    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider=unavailable,
    ) is None


@pytest.mark.parametrize(
    "malformed",
    [
        {},
        [],
        "invalid",
        {"receipt": {}},
    ],
)
def test_malformed_persisted_receipt_envelope(
    malformed,
):
    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider=lambda _: malformed,
    ) is None


def test_persisted_receipt_wrong_request(
    persisted_receipt_envelope,
):
    envelope = persisted_receipt_envelope

    envelope["receipt"]["requestId"] = OTHER_REQUEST_ID

    envelope["cardano"]["commitment"] = (
        compute_receipt_commitment(
            envelope["receipt"],
            envelope["salt"],
        )
    )

    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider=lambda _: envelope,
    ) is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("commitment", "0" * 64),
        ("network", "mainnet"),
        ("metadataLabel", 2027),
        ("status", "INVALID"),
        ("txHash", None),
    ],
)
def test_invalid_persisted_registration_details(
    persisted_receipt_envelope,
    field,
    value,
):
    envelope = persisted_receipt_envelope

    envelope["cardano"][field] = value

    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider=lambda _: envelope,
    ) is None


def test_persisted_identity_does_not_modify_envelope(
    persisted_receipt_envelope,
):
    original = deepcopy(persisted_receipt_envelope)

    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider=lambda _: (
            persisted_receipt_envelope
        ),
    ) is True

    assert persisted_receipt_envelope == original


def test_invalid_receipt_lookup_provider():
    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider="invalid",
    ) is None


def test_default_authoritative_receipt_lookup(
    monkeypatch,
    persisted_receipt_envelope,
):
    calls = []

    class MockCardanoClient:

        def get_receipt_by_request_id(
            self,
            request_id,
        ):
            calls.append(request_id)
            return deepcopy(
                persisted_receipt_envelope
            )

    monkeypatch.setattr(
        "app.receipt_verification_support.CardanoClient",
        MockCardanoClient,
    )

    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
    ) is True

    assert calls == [REQUEST_ID]


def test_pending_persisted_receipt_identity(
    persisted_receipt_envelope,
):
    envelope = persisted_receipt_envelope

    envelope["cardano"]["status"] = "PENDING"
    envelope["cardano"]["txHash"] = None

    assert verify_persisted_receipt_identity(
        request_id=REQUEST_ID,
        receipt_id=RECEIPT_ID,
        receipt_lookup_provider=lambda _: envelope,
    ) is True