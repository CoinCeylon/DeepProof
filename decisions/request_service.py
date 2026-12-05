import sqlite3

from typing import Protocol


class RequestService(Protocol):

    def get_request(
        self,
        request_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> dict | None:
        """
        Return the authoritative request record.

        Includes all 14 immutable canonical fields,
        requestHash and required lifecycle metadata.

        None represents a genuinely missing request.
        Database failures must propagate.
        """
        ...

    def get_challenge(
        self,
        challenge_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> dict | None:
        ...

    def get_challenge_for_request(
        self,
        request_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> dict | None:
        ...

    def get_request_context(
        self,
        request_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> dict | None:
        """
        Authoritative request context:

        requestId
        circleId
        requesterId
        expectedSenderId
        createdAt
        expiresAt
        policyVersion
        requestHash
        challengeId
        challengeCommitment
        earlyCorroborationRequestedAt
        """
        ...

    def update_request_status(
        self,
        *,
        request_id: str,
        status: str,
        connection: sqlite3.Connection,
    ) -> bool:
        """
        Update the authoritative request status.

        True: Required transition succeeded.
        False: Required transition did not succeed.

        Infrastructure failures must propagate.
        The supplied transaction remains caller-owned.
        """
        ...

    def consume_challenge(
        self,
        *,
        challenge_id: str,
        connection: sqlite3.Connection,
    ) -> bool:
        """
        Atomically transition an issued challenge to used.

        True: Challenge successfully consumed.
        False: Required transition did not succeed.

        Must not independently commit, roll back
        or close the supplied connection.
        """
        ...

    def expire_challenge(
        self,
        *,
        challenge_id: str,
        connection: sqlite3.Connection,
    ) -> bool:
        """
        Atomically transition an issued challenge to expired.

        True: Challenge successfully expired.
        False: Required transition did not succeed.

        Must not independently commit, roll back
        or close the supplied connection.
        """
        ...