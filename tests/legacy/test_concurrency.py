import sqlite3

from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path

from decisions.finalisation_store import (
    initialise_finalisation_store,
    save_finalisation,
    FinalisationConflictError,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)


with TemporaryDirectory() as directory:

    db_path = str(
        Path(directory) / "test.db"
    )

    initialise_finalisation_store(db_path)

    def worker(outcome, reason):

        try:

            save_finalisation(
                request_id=REQUEST_ID,
                request_hash="a" * 64,
                outcome=outcome,
                reason_code=reason,
                policy_version=1,
                finalised_at=(
                    "2026-11-23T12:06:00Z"
                ),
                db_path=db_path,
            )

            return "SUCCESS"

        except FinalisationConflictError:

            return "CONFLICT"

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        first = executor.submit(
            worker,
            "DIRECTLY_AUTHORISED",
            "SENDER_CONFIRMED",
        )

        second = executor.submit(
            worker,
            "REJECTED",
            "SENDER_REJECTED",
        )

        results = [
            first.result(),
            second.result(),
        ]

    assert results.count("SUCCESS") == 1
    assert results.count("CONFLICT") == 1

    connection = sqlite3.connect(db_path)

    try:

        count = connection.execute(
            "SELECT COUNT(*) FROM finalisations"
        ).fetchone()[0]

        assert count == 1

    finally:

        connection.close()


print("Concurrent finalisation test passed!")