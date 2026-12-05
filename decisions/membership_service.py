import sqlite3

from typing import Protocol


class MembershipService(Protocol):

    def get_membership(
        self,
        *,
        circle_id: str,
        user_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> dict | None:
        ...

    def get_device(
        self,
        device_id: str,
        connection: sqlite3.Connection | None = None,
    ) -> dict | None:
        ...


def resolve_member_id(
    *,
    membership_service: MembershipService,
    circle_id: str,
    user_id: str,
    connection: sqlite3.Connection,
    require_active: bool = False,
) -> str:
    """
    Resolve an authoritative circle membership ID.

    Current active membership is required only
    when explicitly requested by the caller.

    Historical identity resolution must not depend
    on current membership eligibility.
    """

    membership = membership_service.get_membership(
        circle_id=circle_id,
        user_id=user_id,
        connection=connection,
    )

    if membership is None:
        raise ValueError("MEMBERSHIP_NOT_FOUND")

    if (
        membership.get("circleId") != circle_id
        or membership.get("userId") != user_id
    ):
        raise ValueError(
            "MEMBERSHIP_CONTEXT_MISMATCH"
        )

    member_id = membership.get("memberId")

    if (
        not isinstance(member_id, str)
        or not member_id.strip()
    ):
        raise ValueError(
            "INVALID_MEMBERSHIP_ID"
        )

    if require_active:
        if membership.get("status") != "ACTIVE":
            raise ValueError("MEMBER_NOT_ACTIVE")

    return member_id

    membership = membership_service.get_membership(
        circle_id=circle_id,
        user_id=user_id,
        connection=connection,
    )

    if membership is None:
        raise ValueError("MEMBERSHIP_NOT_FOUND")

    if (
        membership.get("circleId") != circle_id
        or membership.get("userId") != user_id
    ):
        raise ValueError(
            "MEMBERSHIP_CONTEXT_MISMATCH"
        )

    member_id = membership.get("memberId")

    if (
        not isinstance(member_id, str)
        or not member_id.strip()
    ):
        raise ValueError(
            "INVALID_MEMBERSHIP_ID"
        )

    return member_id