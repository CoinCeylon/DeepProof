"""Foundation-to-policy interface adapters."""

from policy.models.policy_models import MemberRecord


class PolicyMembershipAdapter:
    """Convert authoritative foundation records to policy records."""

    def __init__(self, source):
        self._source = source

    @staticmethod
    def _convert(record):
        if record is None:
            return None

        if isinstance(record, MemberRecord):
            return record

        if not isinstance(record, dict):
            raise ValueError("Invalid membership record")

        for field in ("roles", "permissions"):
            values = record[field]

            if not isinstance(
                values, (list, tuple, set, frozenset)
            ):
                raise ValueError(
                    f"Invalid membership {field}"
                )

            if any(
                not isinstance(value, str)
                or not value.strip()
                for value in values
            ):
                raise ValueError(
                    f"Invalid membership {field}"
                )

        return MemberRecord(
            member_id=record["memberId"],
            circle_id=record["circleId"],
            user_id=record["userId"],
            status=record["status"],
            roles=frozenset(record["roles"]),
            permissions=frozenset(record["permissions"]),
        )

    def get_member_by_id(
        self, member_id, connection=None
    ):
        return self._convert(
            self._source.get_member_by_id(
                member_id,
                connection=connection,
            )
        )

    def get_circle_member(
        self, circle_id, user_id, connection=None
    ):
        return self._convert(
            self._source.get_circle_member(
                circle_id,
                user_id,
                connection=connection,
            )
        )
