import sqlite3
import tempfile

from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

from decisions.decision_store import open_connection

from decisions.finalisation_store import (
    initialise_finalisation_store,
    save_finalisation,
    get_finalisation_record,
    FinalisationConflictError,
)


REQUEST_ID = "req_550e8400-e29b-41d4-a716-446655440000"
REQUEST_ID_2 = "req_550e8400-e29b-41d4-a716-446655440002"

REQUEST_HASH = "a" * 64

FINALISED_AT = "2026-11-23T12:05:00Z"
LATER_TIME = "2026-11-23T12:15:00Z"


def build_arguments(request_id=REQUEST_ID):
    return {
        "request_id": request_id,
        "request_hash": REQUEST_HASH,
        "outcome": "DIRECTLY_AUTHORISED",
        "reason_code": "SENDER_CONFIRMED",
        "policy_version": 1,
        "finalised_at": FINALISED_AT,
    }


def expect_exception(exception_type, operation):

    try:
        operation()

    except exception_type:
        return

    raise AssertionError(
        f"Expected {exception_type.__name__}"
    )


def retrieve(db_path, request_id=REQUEST_ID):

    with closing(open_connection(db_path)) as connection:

        return get_finalisation_record(
            request_id,
            connection,
        )


def submit_finalisation(db_path, arguments):

    try:
        record = save_finalisation(
            db_path=db_path,
            **arguments,
        )

        return ("accepted", record)

    except FinalisationConflictError:
        return ("conflict", None)


with tempfile.TemporaryDirectory() as directory:

    db_path = str(
        Path(directory) / "finalisations.db"
    )

    initialise_finalisation_store(db_path)

    arguments = build_arguments()


    # Test 1: Missing finalisation returns None.
    assert retrieve(db_path) is None

    print("Test 1 passed: Missing finalisation handled")


    # Test 2: Persist a final outcome.
    record = save_finalisation(
        db_path=db_path,
        **arguments,
    )

    assert record is not None
    assert record["isFinal"] is True

    print("Test 2 passed: Finalisation persisted")


    # Test 3: Exact agreed record structure.
    assert set(record.keys()) == {
        "requestId",
        "requestHash",
        "outcome",
        "reasonCode",
        "policyVersion",
        "isFinal",
        "finalisedAt",
    }

    print("Test 3 passed: Record structure correct")


    # Test 4: All stored values are correct.
    assert record == {
        "requestId": REQUEST_ID,
        "requestHash": REQUEST_HASH,
        "outcome": "DIRECTLY_AUTHORISED",
        "reasonCode": "SENDER_CONFIRMED",
        "policyVersion": 1,
        "isFinal": True,
        "finalisedAt": FINALISED_AT,
    }

    print("Test 4 passed: Finalisation values correct")


    # Test 5: Persisted record can be retrieved.
    assert retrieve(db_path) == record

    print("Test 5 passed: Historical record retrieved")


    # Test 6: Identical retry is idempotent.
    retry = save_finalisation(
        db_path=db_path,
        **arguments,
    )

    assert retry == record

    print("Test 6 passed: Identical retry is idempotent")


    # Test 7: Retry preserves original finalisedAt.
    changed = {
        **arguments,
        "finalised_at": LATER_TIME,
    }

    retry = save_finalisation(
        db_path=db_path,
        **changed,
    )

    assert retry["finalisedAt"] == FINALISED_AT

    print("Test 7 passed: Original timestamp preserved")


    # Test 8: Conflicting outcome rejected.
    changed = {
        **arguments,
        "outcome": "REJECTED",
        "reason_code": "SENDER_REJECTED",
    }

    expect_exception(
        FinalisationConflictError,
        lambda: save_finalisation(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 8 passed: Conflicting outcome rejected")


    # Test 9: Conflicting request hash rejected.
    changed = {
        **arguments,
        "request_hash": "b" * 64,
    }

    expect_exception(
        FinalisationConflictError,
        lambda: save_finalisation(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 9 passed: Conflicting request hash rejected")


    # Test 10: Conflicting policy version rejected.
    changed = {
        **arguments,
        "policy_version": 2,
    }

    expect_exception(
        FinalisationConflictError,
        lambda: save_finalisation(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 10 passed: Policy version cannot change")


    # Test 11: Provisional outcome cannot be persisted.
    changed = {
        **build_arguments(REQUEST_ID_2),
        "outcome": "UNVERIFIED",
        "reason_code": "AWAITING_RESPONSES",
    }

    expect_exception(
        ValueError,
        lambda: save_finalisation(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 11 passed: Provisional outcome rejected")


    # Test 12: Contradictory outcome and reason rejected.
    changed = {
        **build_arguments(REQUEST_ID_2),
        "reason_code": "SENDER_REJECTED",
    }

    expect_exception(
        ValueError,
        lambda: save_finalisation(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 12 passed: Contradictory reason rejected")


    # Test 13: Invalid request hash rejected.
    for invalid_hash in (
        "",
        "a" * 63,
        "A" * 64,
        "z" * 64,
        None,
    ):

        changed = {
            **build_arguments(REQUEST_ID_2),
            "request_hash": invalid_hash,
        }

        expect_exception(
            ValueError,
            lambda: save_finalisation(
                db_path=db_path,
                **changed,
            ),
        )

    print("Test 13 passed: Invalid request hashes rejected")


    # Test 14: Invalid request ID rejected.
    changed = {
        **arguments,
        "request_id": "req_invalid",
    }

    expect_exception(
        ValueError,
        lambda: save_finalisation(
            db_path=db_path,
            **changed,
        ),
    )

    print("Test 14 passed: Invalid request ID rejected")


    # Test 15: Invalid policy versions rejected.
    for invalid_version in (
        0,
        -1,
        "1",
        True,
        1.0,
        None,
        9007199254740992,
    ):

        changed = {
            **build_arguments(REQUEST_ID_2),
            "policy_version": invalid_version,
        }

        expect_exception(
            ValueError,
            lambda: save_finalisation(
                db_path=db_path,
                **changed,
            ),
        )

    print("Test 15 passed: Invalid policy versions rejected")


    # Test 16: Invalid finalisation timestamps rejected.
    for invalid_timestamp in (
        "",
        None,
        "2026-11-23T12:05:00+00:00",
        "2026-11-23T12:05:00.000Z",
        "2026-02-30T12:05:00Z",
    ):

        changed = {
            **build_arguments(REQUEST_ID_2),
            "finalised_at": invalid_timestamp,
        }

        expect_exception(
            ValueError,
            lambda: save_finalisation(
                db_path=db_path,
                **changed,
            ),
        )

    print("Test 16 passed: Invalid timestamps rejected")


    # Test 17: Failed attempts preserve original record.
    assert retrieve(db_path) == record

    print("Test 17 passed: Original finalisation unchanged")


    # Test 18: Supplied connection does not commit.
    with closing(open_connection(db_path)) as connection:

        connection.execute("BEGIN IMMEDIATE")

        save_finalisation(
            connection=connection,
            **build_arguments(REQUEST_ID_2),
        )

        assert connection.in_transaction

        assert get_finalisation_record(
            REQUEST_ID_2,
            connection,
        ) is not None

        assert retrieve(
            db_path,
            REQUEST_ID_2,
        ) is None

        connection.rollback()

    print("Test 18 passed: Shared transaction not committed")


    # Test 19: Rollback removes uncommitted finalisation.
    assert retrieve(
        db_path,
        REQUEST_ID_2,
    ) is None

    print("Test 19 passed: Finalisation rolled back")


    # Test 20: Caller-controlled commit.
    with closing(open_connection(db_path)) as connection:

        connection.execute("BEGIN IMMEDIATE")

        save_finalisation(
            connection=connection,
            **build_arguments(REQUEST_ID_2),
        )

        connection.commit()

    assert retrieve(
        db_path,
        REQUEST_ID_2,
    ) is not None

    print("Test 20 passed: Caller-controlled commit successful")


    # Test 21: Supplied connection remains open.
    with closing(open_connection(db_path)) as connection:

        get_finalisation_record(
            REQUEST_ID,
            connection,
        )

        assert connection.execute(
            "SELECT 1"
        ).fetchone()[0] == 1

    print("Test 21 passed: Supplied connection remains open")


    # Test 22: Missing write transaction rejected.
    with closing(open_connection(db_path)) as connection:

        expect_exception(
            RuntimeError,
            lambda: save_finalisation(
                connection=connection,
                **arguments,
            ),
        )

    print("Test 22 passed: Missing transaction rejected")


    # Test 23: Database failures propagate.
    with closing(sqlite3.connect(":memory:")) as connection:

        expect_exception(
            sqlite3.OperationalError,
            lambda: get_finalisation_record(
                REQUEST_ID,
                connection,
            ),
        )

    print("Test 23 passed: Database failures propagate")


    # Test 24: Earlier retry timestamp cannot replace
    # the original timestamp after a demo clock reset.
    changed = {
        **arguments,
        "finalised_at": "2026-11-23T12:01:00Z",
    }

    retry = save_finalisation(
        db_path=db_path,
        **changed,
    )

    assert retry == record

    print("Test 24 passed: Earlier retry preserves finalisation")


    # Test 25: All seven valid final reason codes.
    combinations = [
        ("DIRECTLY_AUTHORISED", "SENDER_CONFIRMED"),
        ("REJECTED", "SENDER_REJECTED"),
        ("CORROBORATED_NOT_AUTHORISED", "THRESHOLD_MET"),
        ("UNVERIFIED", "CORROBORATION_CONFLICT"),
        ("UNVERIFIED", "CORROBORATION_CONCERN"),
        ("UNVERIFIED", "THRESHOLD_NOT_MET"),
        ("UNVERIFIED", "NO_CORROBORATION"),
    ]

    for index, (outcome, reason_code) in enumerate(
        combinations,
        start=100,
    ):

        request_id = (
            "req_550e8400-e29b-41d4-a716-"
            f"{index:012d}"
        )

        changed = {
            **build_arguments(request_id),
            "outcome": outcome,
            "reason_code": reason_code,
        }

        result = save_finalisation(
            db_path=db_path,
            **changed,
        )

        assert result["outcome"] == outcome
        assert result["reasonCode"] == reason_code
        assert result["isFinal"] is True

    print("Test 25 passed: All seven final combinations accepted")


    # Test 26: Concurrent conflicting finalisations.
    concurrent_db = str(
        Path(directory) / "concurrent.db"
    )

    initialise_finalisation_store(concurrent_db)

    confirmation = build_arguments()

    rejection = {
        **confirmation,
        "outcome": "REJECTED",
        "reason_code": "SENDER_REJECTED",
    }

    with ThreadPoolExecutor(max_workers=2) as executor:

        futures = [
            executor.submit(
                submit_finalisation,
                concurrent_db,
                confirmation,
            ),
            executor.submit(
                submit_finalisation,
                concurrent_db,
                rejection,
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

    conflicts = [
        result
        for result in results
        if result[0] == "conflict"
    ]

    assert len(accepted) == 1
    assert len(conflicts) == 1

    print("Test 26 passed: Concurrent conflict prevented")


    # Test 27: Only one concurrent finalisation stored.
    with closing(open_connection(concurrent_db)) as connection:

        count = connection.execute(
            "SELECT COUNT(*) FROM finalisations"
        ).fetchone()[0]

    assert count == 1

    assert retrieve(concurrent_db) == accepted[0][1]

    print("Test 27 passed: Only winning finalisation stored")


    # Test 28: Historical reason code cannot change
    # even when the outcome remains UNVERIFIED.
    reason_db = str(
        Path(directory) / "reason_test.db"
    )

    initialise_finalisation_store(reason_db)

    original = {
        **arguments,
        "outcome": "UNVERIFIED",
        "reason_code": "NO_CORROBORATION",
    }

    original_record = save_finalisation(
        db_path=reason_db,
        **original,
    )

    changed = {
        **original,
        "reason_code": "THRESHOLD_NOT_MET",
    }

    expect_exception(
        FinalisationConflictError,
        lambda: save_finalisation(
            db_path=reason_db,
            **changed,
        ),
    )

    assert retrieve(reason_db) == original_record

    print("Test 28 passed: Historical reason code preserved")


print("\nAll 28 finalisation storage tests passed!")