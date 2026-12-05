"""Read-only direct sender decision reconciliation."""
from decisions.challenge import verify_challenge_binding, verify_request_challenge_timing
from decisions.clock_service import get_authoritative_time
from decisions.decision_pipeline import parse_utc_timestamp
from decisions.decision_store import get_accepted_sender_decision
from decisions.device_access import verify_authenticated_device
from decisions.finalisation_store import get_finalisation_record
from decisions.integrity import verify_request_integrity
from decisions.membership_service import resolve_member_id


def get_decision_status(*, services, identity, challenge_id, connection):
    challenge = services.request_service.get_challenge(challenge_id, connection=connection)
    if challenge is None:
        raise ValueError("CHALLENGE_NOT_FOUND")
    request_id = challenge["requestId"]
    request = services.request_service.get_request(request_id, connection=connection)
    if request is None:
        raise ValueError("REQUEST_NOT_FOUND")
    if request["expectedSenderId"] != identity.user_id:
        raise ValueError("ACCESS_DENIED")
    verify_authenticated_device(
        membership_service=services.membership_service,
        identity_service=services.identity_service,
        authenticated_user_id=identity.user_id,
        device_id=identity.device_id,
        circle_id=request["circleId"],
        connection=connection,
    )
    resolve_member_id(membership_service=services.membership_service,
        circle_id=request["circleId"], user_id=identity.user_id,
        connection=connection, require_active=True)
    if (challenge["challengeId"] != challenge_id or request["requestId"] != request_id
        or any(challenge.get(k) != request.get(k) for k in
               ("requestId", "requestHash", "requesterId", "expectedSenderId"))):
        raise ValueError("REQUEST_CHALLENGE_MISMATCH")
    verify_request_integrity(request, request["requestHash"])
    verify_request_challenge_timing(request, challenge)
    evidence = get_accepted_sender_decision(request_id, connection=connection)
    result = {"requestId": request_id, "challengeId": challenge_id, "decision": None}
    status, state = request["status"], challenge["state"]
    if evidence is not None:
        p = evidence["signedPayload"]
        verify_challenge_binding(request, challenge, p)
        value = p["decision"]
        signed, received, accepted = map(parse_utc_timestamp,
            (p["signedAt"], evidence["receivedAt"], evidence["acceptedAt"]))
        if (value not in ("CONFIRMED", "REJECTED") or status != value.lower()
            or state != "used" or p["policyVersion"] != request["policyVersion"]
            or not isinstance(p["deviceId"], str) or not p["deviceId"].strip()
            or not parse_utc_timestamp(challenge["issuedAt"]) <= signed <= received <= accepted < parse_utc_timestamp(challenge["expiresAt"])):
            raise RuntimeError("Inconsistent accepted decision")
        return {**result, "state": "ACCEPTED", "decision": {"value": value,
            "deviceId": p["deviceId"], "signedAt": p["signedAt"],
            "receivedAt": evidence["receivedAt"], "acceptedAt": evidence["acceptedAt"]}}
    if status in ("confirmed", "rejected"):
        raise RuntimeError("Missing accepted decision")
    if status == "cancelled" and state == "cancelled":
        label = "CANCELLED"
    elif status == "expired" and state == "expired":
        label = "EXPIRED"
    elif get_finalisation_record(request_id, connection=connection) is not None:
        label = "CLOSED"
    elif status in ("created", "delivered") and state == "issued":
        label = ("EXPIRED" if get_authoritative_time(services.clock_service) >=
                 parse_utc_timestamp(challenge["expiresAt"]) else
                 "PENDING" if status == "delivered" else "CLOSED")
    else:
        raise RuntimeError("Inconsistent request lifecycle")
    return {**result, "state": label}
