"""Person 3 adapter for Person 2 authoritative repositories."""

from request_management.app.repositories import (
    request_repository,
    challenge_repository,
)


class AuthoritativeRequestService:

    get_request = staticmethod(
        request_repository.get_request
    )

    get_challenge = staticmethod(
        challenge_repository.get_challenge
    )

    get_challenge_for_request = staticmethod(
        challenge_repository.get_challenge_for_request
    )

    update_request_status = staticmethod(
        request_repository.update_request_status
    )

    consume_challenge = staticmethod(
        challenge_repository.consume_challenge
    )

    expire_challenge = staticmethod(
        challenge_repository.expire_challenge
    )

    def get_request_context(
        self,
        request_id,
        connection=None,
    ):
        from decisions.decision_store import read_connection

        with read_connection(connection) as conn:

            if connection is None:
                conn.execute("PRAGMA query_only = ON")
                conn.execute("BEGIN")

            elif not conn.in_transaction:
                raise ValueError(
                    "An active caller transaction is required"
                )

            request = self.get_request(
                request_id,
                connection=conn,
            )

            if request is None:
                return None

            challenge = self.get_challenge_for_request(
                request_id,
                connection=conn,
            )

            if challenge is None:
                raise ValueError("CHALLENGE_NOT_FOUND")

            if (
                request["requestId"] != request_id
                or challenge["requestId"] != request_id
                or challenge["requestHash"] != request["requestHash"]
                or challenge["requesterId"] != request["requesterId"]
                or challenge["expectedSenderId"] != request["expectedSenderId"]
            ):
                raise ValueError("REQUEST_CONTEXT_MISMATCH")

            return {
                "requestId": request_id,
                "circleId": request["circleId"],
                "requesterId": request["requesterId"],
                "expectedSenderId": request["expectedSenderId"],
                "createdAt": request["createdAt"],
                "expiresAt": challenge["expiresAt"],
                "policyVersion": request["policyVersion"],
                "requestHash": request["requestHash"],
                "challengeId": challenge["challengeId"],
                "challengeCommitment": challenge["challengeCommitment"],
                "earlyCorroborationRequestedAt": request.get(
                    "earlyCorroborationRequestedAt"
                ),
            }
