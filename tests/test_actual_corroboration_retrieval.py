"""Actual account-authenticated corroboration retrieval tests."""

import pytest

from app import database

from tests.test_consolidated_midnight_runtime import (
    consolidated_midnight,
)

from tests.test_consolidated_midnight_http import (
    midnight_http,
)


OPPORTUNITIES = "/api/corroboration/opportunities"

REVIEW = "/api/corroboration/requests/unknown/review"

PATHS = [OPPORTUNITIES, REVIEW]


def snapshot():
    with database.transaction() as conn:
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' ORDER BY name"
            )
            if not row[0].startswith("sqlite_")
        ]

        result = {}

        for table in tables:
            quoted = '"' + table.replace('"', '""') + '"'

            result[table] = sorted(
                repr(tuple(row))
                for row in conn.execute(
                    f"SELECT * FROM {quoted}"
                )
            )

        return result


def assert_unchanged(before):
    after = snapshot()

    assert before.keys() == after.keys()

    changed = [
        table
        for table in before
        if before[table] != after[table]
    ]

    assert not changed, changed


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("token", [None, "invalid-token"])
def test_actual_authentication_required(
    midnight_http,
    path,
    token,
):
    _, _, client, _, _ = midnight_http

    headers = (
        {}
        if token is None
        else {"Authorization": "Bearer " + token}
    )

    before = snapshot()

    response = client.get(path, headers=headers)

    assert response.status_code == 401, response.text

    assert response.json() == {
        "detail": {"code": "UNAUTHENTICATED"}
    }

    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["WWW-Authenticate"] == "Bearer"

    assert_unchanged(before)


def test_actual_empty_opportunities(midnight_http):
    _, _, client, headers, _ = midnight_http

    before = snapshot()

    response = client.get(
        OPPORTUNITIES,
        headers=headers,
    )

    assert response.status_code == 200, response.text

    assert response.json() == {
        "opportunities": []
    }

    assert response.headers["Cache-Control"] == "no-store"

    assert_unchanged(before)


def test_actual_unknown_request_refused(midnight_http):
    _, _, client, headers, _ = midnight_http

    before = snapshot()

    response = client.get(
        REVIEW,
        headers=headers,
    )

    assert response.status_code == 403, response.text

    assert response.json() == {
        "detail": {"code": "CORROBORATION_INELIGIBLE"}
    }

    assert response.headers["Cache-Control"] == "no-store"

    assert_unchanged(before)


def test_actual_identity_override_cannot_change_scope(
    midnight_http,
):
    _, _, client, headers, _ = midnight_http

    before = snapshot()

    response = client.get(
        OPPORTUNITIES,
        headers=headers,
        params={
            "userId": "foreign-user",
            "deviceId": "foreign-device",
            "circleId": "foreign-circle",
        },
    )

    assert response.status_code == 200, response.text

    assert response.json() == {
        "opportunities": []
    }

    assert response.headers["Cache-Control"] == "no-store"

    assert_unchanged(before)


def test_actual_repeated_retrieval_is_read_only(
    midnight_http,
):
    _, _, client, headers, _ = midnight_http

    before = snapshot()

    for _ in range(3):
        listing = client.get(
            OPPORTUNITIES,
            headers=headers,
        )

        review = client.get(
            REVIEW,
            headers=headers,
        )

        assert listing.status_code == 200, listing.text
        assert review.status_code == 403, review.text

        assert listing.json() == {
            "opportunities": []
        }

        assert review.json() == {
            "detail": {
                "code": "CORROBORATION_INELIGIBLE"
            }
        }

    assert_unchanged(before)
