
"""Internal transactional authentication boundary.

No session registry, credential storage or public endpoint.
The supplied validator must be bound to the authenticated
session by the authoritative authentication provider.
"""

from . import corroboration_service as service


def require_transactional_session(
    *,
    connection,
    validate_session,
    authenticated_user_id,
    authenticated_device_id,
):
    """Require authoritative validation in the caller's transaction."""

    if not callable(validate_session):
        raise service.CorroborationDependencyError(
            "Authoritative session validator unavailable"
        )

    if not all(
        isinstance(value, str)
        and value.strip()
        and value == value.strip()
        for value in (
            authenticated_user_id,
            authenticated_device_id,
        )
    ):
        raise service.CorroborationError(
            "UNAUTHENTICATED",
            "Invalid authenticated session context",
        )

    if not connection.in_transaction:
        raise service.CorroborationDependencyError(
            "Active session validation transaction required"
        )

    def validate():
        try:
            result = validate_session(
                connection=connection,
                authenticated_user_id=authenticated_user_id,
                authenticated_device_id=authenticated_device_id,
            )

        except (
            service.CorroborationError,
            service.CorroborationDependencyError,
        ):
            raise

        except Exception as exc:
            raise service.CorroborationDependencyError(
                "Authoritative session validation unavailable"
            ) from exc

        if result is False:
            raise service.CorroborationError(
                "UNAUTHENTICATED",
                "Authenticated session no longer valid",
            )

        if result is not True:
            raise service.CorroborationDependencyError(
                "Invalid authoritative session validation result"
            )

        if not connection.in_transaction:
            raise service.CorroborationDependencyError(
                "Session validator ended transaction"
            )

        return True

    return service._call_in_uninterrupted_corroboration_transaction(
        connection=connection,
        operation=validate,
    )
