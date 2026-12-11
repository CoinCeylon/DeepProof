"""Account-backed populated sender history integration tests."""

import pytest

from app import database

from decisions.decision_store import (
    get_accepted_sender_decision,
)

from decisions.finalisation_store import (
    get_finalisation_record,
)

from request_management.app.repositories.request_repository import (
    get_request,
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


@pytest.mark.parametrize(
    "decision,status,outcome",
    [
        (
            "CONFIRMED",
            "confirmed",
            "DIRECTLY_AUTHORISED",
        ),
        (
            "REJECTED",
            "rejected",
            "REJECTED",
        ),
    ],
)
def test_populated_authoritative_history(
    client,
    creation_http_runtime,
    tmp_path,
    decision,
    status,
    outcome,
):
    runtime, _, _, _ = creation_http_runtime

    assert_isolated_runtime(runtime, tmp_path)

    request_id = runtime.request["requestId"]

    with database.transaction() as connection:
        challenge = get_challenge_for_request(
            request_id,
            connection=connection,
        )

        assert challenge is not None

        challenge_id = challenge["challengeId"]

    request_headers = sender_headers(
        client,
        runtime,
    )

    assert_empty(
        client.get(
            ENDPOINT,
            headers=request_headers,
        )
    )

    response = client.post(
        f"/api/challenges/{challenge_id}/decision",
        headers=request_headers,
        json={"decision": decision},
    )

    assert response.status_code == 200, response.text
    assert response.json()["success"] is True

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

        assert request["status"] == status
        assert challenge["state"] == "used"
        assert direct is not None
        assert finalisation is not None
        assert finalisation["outcome"] == outcome

        assert (
            direct["signedPayload"]["decision"]
            == decision
        )

        assert finalisation["isFinal"] is True

    before = snapshot()

    first = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert first.status_code == 200, first.text
    assert_no_store(first)

    result = first.json()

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
    assert row["challengeId"] == challenge_id
    assert row["requestStatus"] == status
    assert row["challengeState"] == "used"
    assert row["senderResponse"] == decision
    assert row["outcome"] == outcome
    assert row["cancelledAt"] is None

    assert row["requesterName"]
    assert row["requestType"] == request["requestType"]
    assert row["amountMinor"] == request["amountMinor"]
    assert row["currency"] == request["currency"]
    assert row["issuedAt"] == challenge["issuedAt"]
    assert row["expiresAt"] == challenge["expiresAt"]
    assert row["policyVersion"] == request["policyVersion"]

    assert (
        row["reasonCode"]
        == finalisation["reasonCode"]
    )

    assert (
        row["finalisedAt"]
        == finalisation["finalisedAt"]
    )

    second = client.get(
        ENDPOINT,
        headers=request_headers,
    )

    assert second.status_code == 200
    assert_no_store(second)
    assert second.json() == result
    assert snapshot() == before

    # The original requester cannot access the sender's
    # historical Inbox record.

    assert_empty(
        client.get(
            ENDPOINT,
            headers=requester_headers(
                client,
                runtime,
            ),
        )
    )

    assert snapshot() == before

    # Switching back restores only the authenticated
    # sender's own historical record.

    restored = client.get(
        ENDPOINT,
        headers=sender_headers(
            client,
            runtime,
        ),
    )

    assert restored.status_code == 200
    assert restored.json() == result
    assert snapshot() == before
