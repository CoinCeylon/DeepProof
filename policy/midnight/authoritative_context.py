"""Build the final proof context from trusted backend records."""

from datetime import datetime, timezone

from policy.midnight.context import canonical_context


def build_context(
    *,
    request,
    member,
    device_id,
    credential,
    response,
):
    member_id = member["memberId"]

    if member["status"] != "ACTIVE":
        raise ValueError("Inactive membership")

    if member["circleId"] != request["circleId"]:
        raise ValueError("Membership circle mismatch")

    if credential["memberId"] != member_id:
        raise ValueError("Credential owner mismatch")

    if credential["status"] != "ACTIVE":
        raise ValueError("Inactive credential")

    user_id = member.get("userId")

    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("Missing authoritative user identity")

    if user_id in (
        request["requesterId"],
        request["expectedSenderId"],
    ):
        raise ValueError("Ineligible corroborator")

    expiry = request["expiresAt"]

    if isinstance(expiry, datetime):
        if expiry.tzinfo is None:
            raise ValueError("Timezone required")

        if expiry.microsecond:
            raise ValueError("Noncanonical expiry precision")

        expiry = expiry.astimezone(
            timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

    context = {
        "circleId": request["circleId"],
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": member_id,
        "deviceId": device_id,
        "action": "CORROBORATE",
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": request["challengeId"],
        "challengeCommitment": request["challengeCommitment"],
        "policyVersion": request["policyVersion"],
        "expiresAt": expiry,
        "credentialId": credential["credentialId"],
        "commitmentVersion": credential["commitmentVersion"],
        "credentialVersion": credential["credentialVersion"],
    }

    canonical_context(context)

    return context
