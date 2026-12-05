import tempfile
import sqlite3

from pathlib import Path
from contextlib import closing

from decisions.decision_store import (
    initialise_store,
    open_connection,
    save_challenge,
    save_decision,
    get_challenge,
    get_accepted_sender_decision,
)

from decisions.finalisation_store import (
    initialise_finalisation_store,
    save_finalisation,
    get_finalisation_record,
    FinalisationConflictError,
)


REQUEST_ID = "req_550e8400-e29b-41d4-a716-446655440000"
CHALLENGE_ID = "ch_550e8400-e29b-41d4-a716-446655440001"

REQUEST_HASH = "a" * 64

SIGNED_AT = "2026-11-23T12:04:00Z"
RECEIVED_AT = "2026-11-23T12:04:01Z"
ACCEPTED_AT = "2026-11-23T12:04:02Z"
EXPIRES_AT = "2026-11-23T12:10:00Z"


def prepare_database(db_path):

    initialise_store(db_path)
    initialise_finalisation_store(db_path)

    save_challenge(
        db_path=db_path,
        request_id=REQUEST_ID,
        challenge_id=CHALLENGE_ID,
    )


def persist_decision(connection, decision="CONFIRMED"):

    payload = {
        "version": 1,
        "requestId": REQUEST_ID,
        "requestHash": REQUEST_HASH,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "deviceId": "device_mum",
        "decision": decision,
        "challengeId": CHALLENGE_ID,
        "challengeCommitment": "b" * 64,
        "policyVersion": 1,
        "expiresAt": EXPIRES_AT,
        "signedAt": SIGNED_AT,
    }

    save_decision(
        connection=connection,
        request_id=REQUEST_ID,
        challenge_id=CHALLENGE_ID,
        decision=decision,
        device_id="device_mum",
        signed_at=SIGNED_AT,
        signature="test-signature",
        signed_payload=payload,
        received_at=RECEIVED_AT,
        accepted_at=ACCEPTED_AT,
        policy_decision_id="policy_decision_test_001",
    )


def persist_finalisation(
    connection,
    outcome="DIRECTLY_AUTHORISED",
    reason_code="SENDER_CONFIRMED",
):

    return save_finalisation(
        connection=connection,
        request_id=REQUEST_ID,
        request_hash=REQUEST_HASH,
        outcome=outcome,
        reason_code=reason_code,
        policy_version=1,
        finalised_at=ACCEPTED_AT,
    )


def retrieve(db_path):

    with closing(open_connection(db_path)) as connection:

        decision = get_accepted_sender_decision(
            REQUEST_ID,
            connection,
        )

        finalisation = get_finalisation_record(
            REQUEST_ID,
            connection,
        )

    challenge = get_challenge(
        db_path,
        CHALLENGE_ID,
    )

    return decision, finalisation, challenge["state"]


with tempfile.TemporaryDirectory() as directory:

    # Test 1: Successful atomic confirmation.
    db_path = str(Path(directory) / "success.db")

    prepare_database(db_path)

    with closing(open_connection(db_path)) as connection:

        connection.execute("BEGIN IMMEDIATE")

        persist_decision(connection)
        persist_finalisation(connection)

        connection.commit()

    decision, finalisation, state = retrieve(db_path)

    assert decision is not None
    assert finalisation is not None
    assert state == "used"

    assert (
        decision["signedPayload"]["decision"]
        == "CONFIRMED"
    )

    assert (
        finalisation["outcome"]
        == "DIRECTLY_AUTHORISED"
    )

    print("Test 1 passed: Atomic confirmation successful")


    # Test 2: Finalisation timestamp matches acceptance.
    assert (
        finalisation["finalisedAt"]
        == decision["acceptedAt"]
    )

    print("Test 2 passed: Direct finalisation timestamp correct")


    # Test 3: Historical policy version matches.
    assert (
        finalisation["policyVersion"]
        == decision["signedPayload"]["policyVersion"]
    )

    print("Test 3 passed: Historical policy version consistent")


    # Test 4: Successful atomic rejection.
    db_path = str(Path(directory) / "rejection.db")

    prepare_database(db_path)

    with closing(open_connection(db_path)) as connection:

        connection.execute("BEGIN IMMEDIATE")

        persist_decision(connection, "REJECTED")

        persist_finalisation(
            connection,
            "REJECTED",
            "SENDER_REJECTED",
        )

        connection.commit()

    decision, finalisation, state = retrieve(db_path)

    assert decision["signedPayload"]["decision"] == "REJECTED"
    assert finalisation["outcome"] == "REJECTED"
    assert state == "used"

    print("Test 4 passed: Atomic rejection successful")


    # Test 5: Uncommitted changes remain invisible.
    db_path = str(Path(directory) / "rollback.db")

    prepare_database(db_path)

    with closing(open_connection(db_path)) as connection:

        connection.execute("BEGIN IMMEDIATE")

        persist_decision(connection)
        persist_finalisation(connection)

        assert retrieve(db_path) == (
            None,
            None,
            "issued",
        )

        connection.rollback()

    print("Test 5 passed: Uncommitted changes remain invisible")


    # Test 6: Rollback reverses all three changes.
    assert retrieve(db_path) == (
        None,
        None,
        "issued",
    )

    print("Test 6 passed: Complete transaction rolled back")


    # Test 7: Finalisation insertion failure.
    db_path = str(Path(directory) / "failure.db")

    prepare_database(db_path)

    with closing(open_connection(db_path)) as connection:

        with connection:

            connection.execute("""
                CREATE TRIGGER reject_finalisation
                BEFORE INSERT ON finalisations
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Simulated finalisation failure'
                    );
                END
            """)

        connection.execute("BEGIN IMMEDIATE")

        try:

            persist_decision(connection)
            persist_finalisation(connection)

        except sqlite3.IntegrityError:

            connection.rollback()

        else:

            connection.rollback()

            raise AssertionError(
                "Expected finalisation insertion failure"
            )

    assert retrieve(db_path) == (
        None,
        None,
        "issued",
    )

    print("Test 7 passed: Finalisation failure rolls back decision")


    # Test 8: Conflicting existing finalisation.
    db_path = str(Path(directory) / "conflict.db")

    prepare_database(db_path)

    original = save_finalisation(
        db_path=db_path,
        request_id=REQUEST_ID,
        request_hash=REQUEST_HASH,
        outcome="UNVERIFIED",
        reason_code="NO_CORROBORATION",
        policy_version=1,
        finalised_at=EXPIRES_AT,
    )

    with closing(open_connection(db_path)) as connection:

        connection.execute("BEGIN IMMEDIATE")

        try:

            persist_decision(connection)
            persist_finalisation(connection)

        except FinalisationConflictError:

            connection.rollback()

        else:

            connection.rollback()

            raise AssertionError(
                "Expected finalisation conflict"
            )

    decision, finalisation, state = retrieve(db_path)

    assert decision is None
    assert finalisation == original
    assert state == "issued"

    print("Test 8 passed: Existing finalisation protected")


print("\nAll 8 atomic finalisation tests passed!")