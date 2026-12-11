"""Persisted account-backed expiration history tests."""

from datetime import datetime

from app import database, clock

from decisions.decision_store import (
    get_accepted_sender_decision,
)

from decisions.finalisation_store import (
    get_finalisation_record,
)

from request_management.app.repositories.request_repository import (
    get_request,
    get_request_cancellation,
)

from request_management.app.repositories.challenge_repository import (
    get_challenge_for_request,
)

from tests.test_challenge_history_http import (
    client,
    bound_account,
    creation_http_runtime,
    authoritative_http_runtime,
    authoritative_policy_runtime,
    authoritative_request_runtime,
    assert_isolated_runtime,
    sender_headers,
    requester_headers,
    assert_no_store,
    assert_empty,
    snapshot,
)


ENDPOINT = "/api/challenges/history"


def test_persisted_expired_history(
    client,
    creation_http_runtime,
    tmp_path,
):
    runtime, _, _, _ = creation_http_runtime

    assert_isolated_runtime(runtime, tmp_path)

    request_id = runtime.request["requestId"]

    assert_empty(
        client.get(
            ENDPOINT,
            headers=sender_headers(
                client, runtime
            ),
        )
    )

    expires_at = datetime.fromisoformat(
        runtime.challenge["expiresAt"].replace(
            "Z", "+00:00"
        )
    )

    assert clock.now() < expires_at

    seconds = max(
        0,
        int(
            (expires_at - clock.now()).total_seconds()
        ),
    )

    runtime.advance(seconds + 1)

    assert clock.now() > expires_at

    # Request the authoritative result.
    # Do not manually modify lifecycle records.

    result_response = client.get(
        f"/api/requests/{request_id}/result",
        headers=requester_headers(
            client, runtime
        ),
    )

    assert (
        result_response.status_code == 200
    ), result_response.text

    with database.transaction() as connection:

        request = get_request(
            request_id,
            connection=connection,
        )

        challenge = get_challenge_for_request(
            request_id,
            connection=connection,
        )

        direct = get_accepted_sender_decision(
            request_id,
            connection=connection,
        )

        finalisation = get_finalisation_record(
            request_id,
            connection=connection,
        )

        cancellation = get_request_cancellation(
            request_id,
            connection=connection,
        )

        assert request["status"] == "expired"
        assert challenge["state"] == "expired"

        assert direct is None
        assert cancellation is None

        assert finalisation is not None
        assert finalisation["isFinal"] is True
        assert finalisation["outcome"] == "UNVERIFIED"

        assert (
            finalisation["reasonCode"]
            == "NO_CORROBORATION"
        )

    before = snapshot()

    request_headers = sender_headers(
        client, runtime
    )

    response = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert response.status_code == 200, response.text
    assert_no_store(response)

    result = response.json()

    assert set(result) == {"challenges"}
    assert len(result["challenges"]) == 1

    row = result["challenges"][0]

    assert set(row) == {
        "requestId",
        "challengeId",
        "requesterName",
        "requestType",
        "amountMinor",
        "currency",
        "issuedAt",
        "expiresAt",
        "policyVersion",
        "requestStatus",
        "challengeState",
        "senderResponse",
        "outcome",
        "reasonCode",
        "finalisedAt",
        "cancelledAt",
    }

    assert row["requestId"] == request_id

    assert (
        row["challengeId"]
        == challenge["challengeId"]
    )

    assert row["requestStatus"] == "expired"
    assert row["challengeState"] == "expired"

    assert row["senderResponse"] is None
    assert row["cancelledAt"] is None

    assert row["outcome"] == "UNVERIFIED"
    assert row["reasonCode"] == "NO_CORROBORATION"

    assert (
        row["finalisedAt"]
        == finalisation["finalisedAt"]
    )

    assert row["requesterName"]
    assert row["requestType"] == request["requestType"]
    assert row["amountMinor"] == request["amountMinor"]
    assert row["currency"] == request["currency"]
    assert row["issuedAt"] == challenge["issuedAt"]
    assert row["expiresAt"] == challenge["expiresAt"]
    assert row["policyVersion"] == request["policyVersion"]

    assert snapshot() == before

    repeated = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert repeated.status_code == 200
    assert_no_store(repeated)
    assert repeated.json() == result
    assert snapshot() == before

    assert_empty(
        client.get(
            ENDPOINT,
            headers=requester_headers(
                client, runtime
            ),
        )
    )

    assert snapshot() == before

    restored = client.get(
        ENDPOINT,
        headers=sender_headers(
            client, runtime
        ),
    )

    assert restored.status_code == 200
    assert restored.json() == result
    assert snapshot() == before
