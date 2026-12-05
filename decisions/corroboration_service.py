import sqlite3

from typing import Protocol


class CorroborationService(Protocol):

    def get_verified_corroborations(
        self,
        request_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> list[dict]:
        """
        Retrieve accepted corroboration evidence
        for the specified request.

        Evidence must have passed signature verification,
        device trust validation, request binding and
        family policy eligibility checks.

        Return an empty list if no accepted
        corroborations exist.

        Database and infrastructure failures
        must propagate to the caller.
        """
        ...

class AuthoritativeCorroborationService:
    """Read accepted P4 evidence using the caller's snapshot."""

    @staticmethod
    def get_verified_corroborations(request_id, connection=None):
        from app.corroboration_store import get_verified_corroborations
        return get_verified_corroborations(request_id, connection=connection)
