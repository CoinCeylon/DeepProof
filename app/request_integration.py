"""Configure Person 2 repositories with shared dependencies."""

from app import database, clock

from request_management.app.repositories.request_repository import (
    configure_request_repository,
)

from request_management.app.repositories.challenge_repository import (
    configure_challenge_repository,
)

from request_management.app.services.lifecycle_clock import (
    configure_lifecycle_clock,
)

from request_management.app.services.request_lifecycle_service import (
    configure_accepted_decision_lookup,
)

from decisions.decision_store import (
    has_accepted_sender_decision,
)


def configure_request_dependencies():

    configure_request_repository(
        database.get_connection
    )

    configure_challenge_repository(
        database.get_connection
    )

    configure_lifecycle_clock(
        clock.now
    )

    configure_accepted_decision_lookup(
        has_accepted_sender_decision
    )
