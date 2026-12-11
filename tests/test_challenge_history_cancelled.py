"""Persisted account-backed cancellation history tests."""

from app import database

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


def test_persisted_cancelled_history(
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

    owner_headers = requester_headers(
        client, runtime
    )

    cancellation_response = client.post(
        f"/api/requests/{request_id}/cancel",
        headers=owner_headers,
    )

    assert (
        cancellation_response.status_code == 200
    ), cancellation_response.text

    with database.transaction() as connection:

        request = get_request(
            request_id,
            connection=connection,
        )

        challenge = get_challenge_for_request(
            request_id,
            connection=connection,
        )

        cancellation = get_request_cancellation(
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

        assert request["status"] == "cancelled"
        assert challenge["state"] == "cancelled"

        assert cancellation is not None

        assert (
            cancellation["requestId"]
            == request_id
        )

        assert (
            cancellation["cancelledBy"]
            == request["requesterId"]
        )

        assert direct is None
        assert finalisation is None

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

    assert row["requestStatus"] == "cancelled"
    assert row["challengeState"] == "cancelled"
    assert row["senderResponse"] is None
    assert row["outcome"] is None
    assert row["finalisedAt"] is None

    assert row["reasonCode"] == "REQUEST_CANCELLED"

    assert (
        row["cancelledAt"]
        == cancellation["cancelledAt"]
    )

    assert (
        row["requestType"]
        == request["requestType"]
    )

    assert row["requesterName"]
    assert row["issuedAt"] == challenge["issuedAt"]
    assert row["expiresAt"] == challenge["expiresAt"]

    assert snapshot() == before

    repeated = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert repeated.status_code == 200
    assert_no_store(repeated)
    assert repeated.json() == result
    assert snapshot() == before

    # A requester cannot read the sender's Inbox history.

    assert_empty(
        client.get(
            ENDPOINT,
            headers=requester_headers(
                client, runtime
            ),
        )
    )

    assert snapshot() == before

    # Account switching must restore the correct record.

    restored = client.get(
        ENDPOINT,
        headers=sender_headers(
            client, runtime
        ),
    )

    assert restored.status_code == 200
    assert restored.json() == result
    assert snapshot() == before
