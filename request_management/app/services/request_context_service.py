"""Person 2 authoritative request context; caller owns supplied transactions."""
import sqlite3
from contextlib import closing
from collections.abc import Callable
from typing import Any
from request_management.app.repositories import request_repository, challenge_repository


class AuthoritativeRequestContextService:
    def __init__(self, connection_factory: Callable[[], sqlite3.Connection] | None = None):
        self.connection_factory = connection_factory

    def get_request_context(self, request_id: str, connection: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        if connection is None:
            if self.connection_factory is None:
                raise request_repository.RequestRepositoryConfigurationError("Request context connection factory is not configured")
            with closing(self.connection_factory()) as owned:
                owned.execute("PRAGMA query_only = ON")
                owned.execute("BEGIN")
                return self.get_request_context(request_id, connection=owned)
        if not connection.in_transaction:
            raise ValueError("An active caller transaction is required")
        request = request_repository.get_request(request_id, connection=connection)
        if request is None:
            return None
        challenge = challenge_repository.get_challenge_for_request(request_id, connection=connection)
        if challenge is None:
            raise request_repository.RequestIntegrityError("CHALLENGE_NOT_FOUND")
        if request["requestId"] != request_id or any(challenge[key] != request[key] for key in ("requestId", "requestHash", "requesterId", "expectedSenderId")) or challenge["issuedAt"] != request["createdAt"]:
            raise request_repository.RequestIntegrityError("REQUEST_CONTEXT_MISMATCH")
        return {
            "circleId": request["circleId"],
            "requestId": request_id,
            "requestHash": request["requestHash"],
            "requesterId": request["requesterId"],
            "expectedSenderId": request["expectedSenderId"],
            "policyVersion": request["policyVersion"],
            "challengeId": challenge["challengeId"],
            "challengeCommitment": challenge["challengeCommitment"],
            "expiresAt": challenge["expiresAt"],
            "createdAt": request["createdAt"],
            "earlyCorroborationRequestedAt": request["earlyCorroborationRequestedAt"],
        }
