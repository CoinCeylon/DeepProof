"""Persistent onboarding acknowledgement.

Completion is not an authorization grant.
Current account eligibility remains authoritative.
"""

from contextlib import closing

from app import account_service as accounts
from app import account_identity_service as identities
from app import database
from app import clock


def _ready(identity):
    return (
        identity.get("simulated") is False
        and identity.get("verificationAccessGranted") is True
        and identity.get("membershipStatus") == "ACTIVE"
        and identity.get("deviceStatus") == "ACTIVE"
        and identity.get("circleTrustStatus") == "TRUSTED"
        and all(
            isinstance(identity.get(key), str)
            and bool(identity[key])
            for key in (
                "userId",
                "memberId",
                "circleId",
                "deviceId",
            )
        )
    )


def _binding(identity):
    return (
        identity["userId"],
        identity["circleId"],
        identity["memberId"],
    )


def _result(conn, identity):
    if not _ready(identity):
        return {
            "completed": False,
            "completedAt": None,
            "eligible": False,
        }

    row = conn.execute(
        """
        SELECT completed_at
        FROM account_onboarding_completion
        WHERE user_id = ?
          AND circle_id = ?
          AND member_id = ?
        """,
        _binding(identity),
    ).fetchone()

    return {
        "completed": row is not None,
        "completedAt": row["completed_at"] if row else None,
        "eligible": True,
    }


def get_completion(*, token):
    accounts._require_account_mode()

    with closing(database.get_connection()) as conn:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        try:
            identity = identities.resolve_account_identity(
                token=token,
                connection=conn,
            )

            return _result(conn, identity)
        finally:
            conn.rollback()


def complete_onboarding(*, token):
    accounts._require_account_mode()

    with database.transaction() as conn:
        identity = identities.resolve_account_identity(
            token=token,
            connection=conn,
        )

        if not _ready(identity):
            raise accounts.AccountError(
                "ONBOARDING_NOT_READY",
                "Active membership and trusted device required.",
                403,
            )

        stamp = clock.format_internal_timestamp(clock.now())

        conn.execute(
            """
            INSERT INTO account_onboarding_completion (
                user_id,
                circle_id,
                member_id,
                completed_at
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT (
                user_id,
                circle_id,
                member_id
            ) DO NOTHING
            """,
            (*_binding(identity), stamp),
        )

        return _result(conn, identity)
