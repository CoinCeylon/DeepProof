import sqlite3
import tempfile

from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from contextlib import closing

from decisions.decision_store import (
    initialise_store,
    save_challenge,
    save_decision,
    get_decision,
    get_challenge,
    open_connection,
    has_accepted_sender_decision,
    get_accepted_sender_decision,
)

from decisions.validation import DecisionValidationException
from shared.schemas import DecisionError


REQUEST_ID = "req_550e8400-e29b-41d4-a716-446655440000"
CHALLENGE_ID = "ch_550e8400-e29b-41d4-a716-446655440001"

REQUEST_ID_2 = "req_550e8400-e29b-41d4-a716-446655440002"
CHALLENGE_ID_2 = "ch_550e8400-e29b-41d4-a716-446655440003"

SIGNED_AT = "2026-11-23T12:05:00Z"
RECEIVED_AT = "2026-11-23T12:05:01Z"
ACCEPTED_AT = "2026-11-23T12:05:02Z"
EXPIRES_AT = "2026-11-23T12:10:00Z"

POLICY_DECISION_ID = "policy_decision_test_001"


def build_payload(
    decision="CONFIRMED",
    request_id=REQUEST_ID,
    challenge_id=CHALLENGE_ID,
):
    """Create a structurally valid test payload."""

    return {
        "version": 1,
        "requestId": request_id,
        "requestHash": "a" * 64,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "deviceId": "device_mum",
        "decision": decision,
        "challengeId": challenge_id,
        "challengeCommitment": "b" * 64,
        "policyVersion": 1,
        "expiresAt": EXPIRES_AT,
        "signedAt": SIGNED_AT,
    }


def build_arguments(
    decision="CONFIRMED",
    request_id=REQUEST_ID,
    challenge_id=CHALLENGE_ID,
):
    """Create arguments for storage-layer testing."""

    return {
        "request_id": request_id,
        "challenge_id": challenge_id,
        "decision": decision,
        "device_id": "device_mum",
        "signed_at": SIGNED_AT,
        "signature": "test-signature",
        "signed_payload": build_payload(
            decision,
            request_id,
            challenge_id,
        ),
        "received_at": RECEIVED_AT,
        "accepted_at": ACCEPTED_AT,
        "policy_decision_id": POLICY_DECISION_ID,
    }


def submit(db_path, decision):
    """Attempt concurrent decision persistence."""

    try:
        save_decision(
            db_path=db_path,
            **build_arguments(decision),
        )

        return ("accepted", decision)

    except DecisionValidationException as exc:
        return ("rejected", exc.code)


def expect_error(expected_code, **arguments):

    try:
        save_decision(**arguments)

    except DecisionValidationException as exc:

        assert exc.code == expected_code, (
            exc.code,
            expected_code,
        )

        return

    raise AssertionError(
        "Expected decision validation failure"
    )


def expect_exception(exception_type, operation):

    try:
        operation()

    except exception_type:
        return

    raise AssertionError(
        f"Expected {exception_type.__name__}"
    )


with tempfile.TemporaryDirectory() as directory:

    db_path = str(
        Path(directory) / "decisions.db"
    )

    initialise_store(db_path)

    save_challenge(
        db_path=db_path,
        challenge_id=CHALLENGE_ID,
        request_id=REQUEST_ID,
    )

    # Test 1: Challenge initially issued.
    challenge = get_challenge(
        db_path,
        CHALLENGE_ID,
    )

    assert challenge["state"] == "issued"

    print("Test 1 passed: Challenge initially issued")


    # Test 2: Concurrent decision submissions.
    with ThreadPoolExecutor(max_workers=2) as executor:

        futures = [
            executor.submit(
                submit,
                db_path,
                "CONFIRMED",
            ),
            executor.submit(
                submit,
                db_path,
                "REJECTED",
            ),
        ]

        results = [
            future.result()
            for future in futures
        ]

    accepted = [
        result
        for result in results
        if result[0] == "accepted"
    ]

    rejected = [
        result
        for result in results
        if result[0] == "rejected"
    ]

    assert len(accepted) == 1, results
    assert len(rejected) == 1, results

    assert rejected[0][1] in (
        DecisionError.CHALLENGE_ALREADY_USED,
        DecisionError.DECISION_ALREADY_ACCEPTED,
    )

    print("Test 2 passed: Exactly one decision accepted")


    # Test 3: Challenge becomes used.
    challenge = get_challenge(
        db_path,
        CHALLENGE_ID,
    )

    assert challenge["state"] == "used"

    print("Test 3 passed: Challenge marked used")


    # Test 4: Stored decision matches the winner.
    stored = get_decision(
        db_path,
        REQUEST_ID,
    )

    assert stored is not None
    assert stored["decision"] == accepted[0][1]

    print("Test 4 passed: Correct decision stored")


    # Test 5: Exactly one stored decision.
    with closing(open_connection(db_path)) as connection:

        count = connection.execute(
            "SELECT COUNT(*) FROM decisions"
        ).fetchone()[0]

    assert count == 1

    print("Test 5 passed: Only one decision stored")


    # Test 6: Later submission rejected.
    later = submit(db_path, "REJECTED")

    assert later[0] == "rejected"

    print("Test 6 passed: Later submission rejected")


    # Test 7: Accepted sender decision exists.
    with closing(open_connection(db_path)) as connection:

        assert has_accepted_sender_decision(
            REQUEST_ID,
            connection,
        ) is True

    print("Test 7 passed: Accepted decision detected")


    # Test 8: Missing accepted decision.
    with closing(open_connection(db_path)) as connection:

        assert has_accepted_sender_decision(
            REQUEST_ID_2,
            connection,
        ) is False

        assert get_accepted_sender_decision(
            REQUEST_ID_2,
            connection,
        ) is None

    print("Test 8 passed: Missing decision handled correctly")


    # Test 9: Historical evidence structure.
    with closing(open_connection(db_path)) as connection:

        evidence = get_accepted_sender_decision(
            REQUEST_ID,
            connection,
        )

    assert set(evidence.keys()) == {
        "signedPayload",
        "signature",
        "receivedAt",
        "acceptedAt",
        "policyDecisionId",
    }

    print("Test 9 passed: Historical evidence structure correct")


    # Test 10: Original signed payload preserved.
    assert evidence["signedPayload"] == build_payload(
        accepted[0][1]
    )

    assert evidence["signature"] == "test-signature"

    print("Test 10 passed: Original signed evidence preserved")


    # Test 11: Historical acceptance metadata preserved.
    assert evidence["receivedAt"] == RECEIVED_AT
    assert evidence["acceptedAt"] == ACCEPTED_AT

    assert (
        evidence["policyDecisionId"]
        == POLICY_DECISION_ID
    )

    print("Test 11 passed: Acceptance metadata preserved")


    # Prepare another challenge.
    save_challenge(
        db_path=db_path,
        challenge_id=CHALLENGE_ID_2,
        request_id=REQUEST_ID_2,
    )

    arguments = build_arguments(
        request_id=REQUEST_ID_2,
        challenge_id=CHALLENGE_ID_2,
    )


    # Test 12: Supplied transaction is not committed.
    with closing(open_connection(db_path)) as connection:

        connection.execute("BEGIN IMMEDIATE")

        save_decision(
            connection=connection,
            **arguments,
        )

        assert connection.in_transaction

        assert has_accepted_sender_decision(
            REQUEST_ID_2,
            connection,
        ) is True

        with closing(open_connection(db_path)) as observer:

            assert has_accepted_sender_decision(
                REQUEST_ID_2,
                observer,
            ) is False

        connection.rollback()

    print("Test 12 passed: Supplied transaction not committed")


    # Test 13: Rollback removes accepted decision.
    assert get_decision(
        db_path,
        REQUEST_ID_2,
    ) is None

    print("Test 13 passed: Decision rolled back")


    # Test 14: Rollback restores challenge state.
    challenge = get_challenge(
        db_path,
        CHALLENGE_ID_2,
    )

    assert challenge["state"] == "issued"

    print("Test 14 passed: Challenge consumption rolled back")


    # Test 15: Supplied connection remains open.
    with closing(open_connection(db_path)) as connection:

        has_accepted_sender_decision(
            REQUEST_ID,
            connection,
        )

        get_accepted_sender_decision(
            REQUEST_ID,
            connection,
        )

        assert connection.execute(
            "SELECT 1"
        ).fetchone()[0] == 1

    print("Test 15 passed: Supplied connection remains open")


    # Test 16: Supplied write connection requires transaction.
    with closing(open_connection(db_path)) as connection:

        expect_exception(
            RuntimeError,
            lambda: save_decision(
                connection=connection,
                **arguments,
            ),
        )

    print("Test 16 passed: Missing transaction rejected")


    # Test 17: Received exactly at expiry.
    changed = deepcopy(arguments)
    changed["received_at"] = EXPIRES_AT
    changed["accepted_at"] = EXPIRES_AT

    expect_error(
        DecisionError.CHALLENGE_EXPIRED,
        db_path=db_path,
        **changed,
    )

    print("Test 17 passed: Receipt at expiry rejected")


    # Test 18: Accepted exactly at expiry.
    changed = deepcopy(arguments)
    changed["accepted_at"] = EXPIRES_AT

    expect_error(
        DecisionError.CHALLENGE_EXPIRED,
        db_path=db_path,
        **changed,
    )

    print("Test 18 passed: Acceptance at expiry rejected")


    # Test 19: Received before signedAt.
    changed = deepcopy(arguments)

    changed["received_at"] = (
        "2026-11-23T12:04:59Z"
    )

    expect_error(
        DecisionError.CHALLENGE_EXPIRED,
        db_path=db_path,
        **changed,
    )

    print("Test 19 passed: Invalid receipt ordering rejected")


    # Test 20: Accepted before receivedAt.
    changed = deepcopy(arguments)
    changed["accepted_at"] = SIGNED_AT

    expect_error(
        DecisionError.CHALLENGE_EXPIRED,
        db_path=db_path,
        **changed,
    )

    print("Test 20 passed: Invalid acceptance ordering rejected")


    # Test 21: Missing policy decision association.
    changed = deepcopy(arguments)
    changed["policy_decision_id"] = ""

    expect_exception(
        ValueError,
        lambda: save_decision(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 21 passed: Missing policy decision ID rejected")


    # Test 22: Invalid metadata timestamp.
    changed = deepcopy(arguments)

    changed["received_at"] = (
        "2026-11-23T12:05:01+00:00"
    )

    expect_exception(
        ValueError,
        lambda: save_decision(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 22 passed: Invalid timestamp rejected")


    # Test 23: Signed and stored fields must match.
    for field, value in (
        ("decision", "REJECTED"),
        ("device_id", "different_device"),
        ("request_id", REQUEST_ID),
        ("challenge_id", CHALLENGE_ID),
        ("signed_at", RECEIVED_AT),
    ):

        changed = deepcopy(arguments)
        changed[field] = value

        expect_error(
            DecisionError.INVALID_REQUEST,
            db_path=db_path,
            **changed,
        )

    print("Test 23 passed: Evidence field mismatches rejected")


    # Test 24: Missing signature.
    changed = deepcopy(arguments)
    changed["signature"] = ""

    expect_exception(
        ValueError,
        lambda: save_decision(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 24 passed: Missing signature rejected")


    # Test 25: Failed validation leaves challenge issued.
    assert get_decision(
        db_path,
        REQUEST_ID_2,
    ) is None

    assert get_challenge(
        db_path,
        CHALLENGE_ID_2,
    )["state"] == "issued"

    print("Test 25 passed: Failed validation changes no state")


    # Test 26: Database failure must not mean missing evidence.
    with closing(sqlite3.connect(":memory:")) as connection:

        expect_exception(
            sqlite3.OperationalError,
            lambda: has_accepted_sender_decision(
                REQUEST_ID,
                connection,
            ),
        )

        expect_exception(
            sqlite3.OperationalError,
            lambda: get_accepted_sender_decision(
                REQUEST_ID,
                connection,
            ),
        )

    print("Test 26 passed: Database failures propagate")


    # Test 27: Missing challenge.
    missing_arguments = build_arguments(
        request_id=REQUEST_ID_2,
        challenge_id=(
            "ch_550e8400-e29b-41d4-a716-446655440099"
        ),
    )

    expect_error(
        DecisionError.CHALLENGE_NOT_FOUND,
        db_path=db_path,
        **missing_arguments,
    )

    print("Test 27 passed: Missing challenge rejected")


    # Test 28: Challenge belongs to another request.
    wrong_arguments = build_arguments(
        request_id=(
            "req_550e8400-e29b-41d4-a716-446655440099"
        ),
        challenge_id=CHALLENGE_ID_2,
    )

    expect_error(
        DecisionError.INVALID_REQUEST,
        db_path=db_path,
        **wrong_arguments,
    )

    print("Test 28 passed: Incorrect challenge binding rejected")


    # Test 29: Expired challenge rejected.
    with closing(open_connection(db_path)) as connection:

        with connection:

            connection.execute(
                """
                UPDATE challenges
                SET state = 'expired'
                WHERE challenge_id = ?
                """,
                (CHALLENGE_ID_2,),
            )

    expect_error(
        DecisionError.CHALLENGE_EXPIRED,
        db_path=db_path,
        **arguments,
    )

    print("Test 29 passed: Expired challenge rejected")


    # Prepare a fresh database for commit and failure tests.
    db_path_2 = str(
        Path(directory) / "commit_test.db"
    )

    initialise_store(db_path_2)

    save_challenge(
        db_path=db_path_2,
        challenge_id=CHALLENGE_ID_2,
        request_id=REQUEST_ID_2,
    )


    # Test 30: Failed insert rolls back challenge consumption.
    with closing(open_connection(db_path_2)) as connection:

        with connection:

            connection.execute("""
                CREATE TRIGGER reject_decision_insert
                BEFORE INSERT ON decisions
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Simulated storage failure'
                    );
                END
            """)

    expect_exception(
        sqlite3.IntegrityError,
        lambda: save_decision(
            db_path=db_path_2,
            **arguments,
        ),
    )

    assert get_decision(
        db_path_2,
        REQUEST_ID_2,
    ) is None

    assert get_challenge(
        db_path_2,
        CHALLENGE_ID_2,
    )["state"] == "issued"

    print("Test 30 passed: Failed insert fully rolled back")


    # Remove the simulated failure.
    with closing(open_connection(db_path_2)) as connection:

        with connection:

            connection.execute(
                "DROP TRIGGER reject_decision_insert"
            )


    # Test 31: Shared transaction owner controls commit.
    with closing(open_connection(db_path_2)) as connection:

        connection.execute("BEGIN IMMEDIATE")

        save_decision(
            connection=connection,
            **arguments,
        )

        assert connection.in_transaction

        connection.commit()

    with closing(open_connection(db_path_2)) as connection:

        assert has_accepted_sender_decision(
            REQUEST_ID_2,
            connection,
        ) is True

    assert get_challenge(
        db_path_2,
        CHALLENGE_ID_2,
    )["state"] == "used"

    print("Test 31 passed: Caller-controlled commit successful")


    # Test 32: Outdated database schema detected.
    old_db_path = str(
        Path(directory) / "old_schema.db"
    )

    with closing(sqlite3.connect(old_db_path)) as connection:

        with connection:

            connection.execute("""
                CREATE TABLE decisions (
                    request_id TEXT PRIMARY KEY
                )
            """)

    expect_exception(
        RuntimeError,
        lambda: initialise_store(old_db_path),
    )

    print("Test 32 passed: Outdated database schema detected")


print("\nAll 32 atomic decision tests passed!")