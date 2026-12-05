"""Internal credential readiness service.

The caller must authenticate the user and authorize access
to the requested membership before calling this service.
"""

from datetime import datetime

from app import credential_registry, membership_service


class CredentialStatusService:

    def __init__(self, store):
        self._store = store

    def get_status(self, *, connection, member_id, checked_at):
        if not connection.in_transaction:
            raise RuntimeError("Active transaction required")

        if (
            not isinstance(checked_at, datetime)
            or checked_at.utcoffset() is None
        ):
            raise ValueError("Timezone-aware timestamp required")

        result = {
            "memberId": member_id,
            "status": "NOT_PROVISIONED",
            "ready": False,
            "credentialId": None,
            "credentialVersion": None,
            "commitmentVersion": None,
            "expiresAt": None,
        }

        member = membership_service.get_member_by_id(
            member_id,
            connection=connection,
        )

        if member is None or member["status"] != "ACTIVE":
            result["status"] = "INELIGIBLE"
            return result

        credential = credential_registry.get_member_credential(
            member_id,
            connection=connection,
        )

        if credential is None:
            return result

        for field in (
            "credentialId",
            "credentialVersion",
            "commitmentVersion",
            "expiresAt",
        ):
            result[field] = credential[field]

        if credential["status"] == "REVOKED":
            result["status"] = "REVOKED"
            return result

        if credential["commitmentVersion"] != 1:
            result["status"] = "FAILED"
            return result

        if not credential_registry.is_credential_valid_at(
            credential["credentialId"],
            checked_at,
            connection=connection,
        ):
            expiry = datetime.fromisoformat(
                credential["expiresAt"].replace("Z", "+00:00")
            )

            result["status"] = (
                "EXPIRED" if checked_at >= expiry else "FAILED"
            )
            return result

        try:
            secret = self._store.load(connection, credential)
            del secret
        except Exception:
            result["status"] = "FAILED"
            return result

        result["status"] = "READY"
        result["ready"] = True

        return result
