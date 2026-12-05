from datetime import datetime, timezone
from decisions.membership_service import resolve_member_id
from decisions.receipt_trigger import trigger_receipt_after_commit

from decisions.decision_store import (
    write_connection,
    get_accepted_sender_decision,
)

from decisions.finalisation_store import (
    get_finalisation_record,
    save_finalisation,
)

from decisions.outcome_engine import (
    evaluate_outcome,
)

from decisions.corroboration_collection import (
    collect_verified_corroborations,
)

from decisions.clock_service import (
    get_authoritative_time,
    format_timestamp,
)

from decisions.integrity import (
    build_canonical_request_payload,
    verify_request_integrity,
)

from decisions.challenge import (
    verify_request_challenge_timing,
)

from decisions.device_access import (
    verify_authenticated_device,
)

def _normalise_policy_snapshot(snapshot) -> dict:
    """Adapt the authoritative historical policy without changing its values."""
    from policy.services.policy_config_service import Policy

    if isinstance(snapshot, Policy):
        result = {
            "policyVersion": snapshot.policy_version,
            "circleId": snapshot.circle_id,
            "requiredCorroborations": snapshot.required_corroborations,
            "corroborationUnlockMinutes": snapshot.unlock_minutes,
            "earlyCorroborationAllowed": snapshot.early_corroboration_allowed,
        }

    elif isinstance(snapshot, dict):
        required_fields = (
            "policyVersion",
            "circleId",
            "requiredCorroborations",
            "corroborationUnlockMinutes",
            "earlyCorroborationAllowed",
        )

        if any(field not in snapshot for field in required_fields):
            raise ValueError("INVALID_POLICY_SNAPSHOT")

        result = {
            field: snapshot[field]
            for field in required_fields
        }

    else:
        raise ValueError("INVALID_POLICY_SNAPSHOT")

    if (
        type(result["policyVersion"]) is not int
        or result["policyVersion"] <= 0
        or not isinstance(result["circleId"], str)
        or not result["circleId"].strip()
        or result["circleId"] != result["circleId"].strip()
        or type(result["requiredCorroborations"]) is not int
        or result["requiredCorroborations"] <= 0
        or type(result["corroborationUnlockMinutes"]) is not int
        or result["corroborationUnlockMinutes"] < 0
        or type(result["earlyCorroborationAllowed"]) is not bool
    ):
        raise ValueError("INVALID_POLICY_SNAPSHOT")

    return result


def parse_timestamp(value):

    return datetime.strptime(
        value,
        "%Y-%m-%dT%H:%M:%SZ",
    ).replace(tzinfo=timezone.utc)


def finalise_request(
    *,
    request: dict,
    challenge: dict,
    request_details: dict,
    policy_snapshot: dict,
    requester_member_id: str,
    expected_sender_member_id: str,
    corroboration_service,
    clock_service,
    connection=None,
) -> dict:

    with write_connection(
        connection=connection
    ) as conn:

        request_id = request["requestId"]

        existing = get_finalisation_record(
            request_id,
            connection=conn,
        )

        if existing is not None:
            return existing

        if request.get("status") not in (
            "delivered",
            "expired",
        ):
            raise ValueError(
                "INVALID_REQUEST_STATUS"
            )

        if not verify_request_integrity(
            request_details,
            request["requestHash"],
        ):
            raise ValueError(
                "REQUEST_HASH_MISMATCH"
            )

        for field in (
            "requestId",
            "circleId",
            "requesterId",
            "expectedSenderId",
            "policyVersion",
        ):

            if request.get(field) != (
                request_details.get(field)
            ):
                raise ValueError(
                    "REQUEST_CONTEXT_MISMATCH"
                )

        if (
            policy_snapshot["policyVersion"]
            != request["policyVersion"]
        ):
            raise ValueError(
                "POLICY_VERSION_MISMATCH"
            )

        if (
            policy_snapshot["circleId"]
            != request["circleId"]
        ):
            raise ValueError(
                "POLICY_CIRCLE_MISMATCH"
            )

        verify_request_challenge_timing(
            request,
            challenge,
        )

        current_time = get_authoritative_time(
            clock_service
        )

        early_at = request.get(
            "earlyCorroborationRequestedAt"
        )

        sender = get_accepted_sender_decision(
            request_id,
            connection=conn,
        )

        evidence = collect_verified_corroborations(
            corroboration_service=(
                corroboration_service
            ),
            request=request,
            challenge=challenge,
            requester_member_id=requester_member_id,
            expected_sender_member_id=(
                expected_sender_member_id
            ),
            corroboration_unlock_minutes=(
                policy_snapshot[
                    "corroborationUnlockMinutes"
                ]
            ),
            early_corroboration_allowed=(
                policy_snapshot[
                    "earlyCorroborationAllowed"
                ]
            ),
            current_time=current_time,
            early_corroboration_requested_at=(
                parse_timestamp(early_at)
                if early_at is not None
                else None
            ),
            connection=conn,
        )

        if sender is not None:

            sender_accepted_at = parse_timestamp(
                sender["acceptedAt"]
            )

            for item in evidence:

                if parse_timestamp(
                    item["acceptedAt"]
                ) > sender_accepted_at:

                    raise ValueError(
                        "CORROBORATION_AFTER_DIRECT_DECISION"
                    )

        result = evaluate_outcome(
            sender_decision=sender,
            corroborations=evidence,
            issued_at=parse_timestamp(
                challenge["issuedAt"]
            ),
            expires_at=parse_timestamp(
                challenge["expiresAt"]
            ),
            current_time=current_time,
            requester_member_id=requester_member_id,
            expected_sender_member_id=(
                expected_sender_member_id
            ),
            policy_version=request["policyVersion"],
            required_corroborations=(
                policy_snapshot[
                    "requiredCorroborations"
                ]
            ),
            corroboration_unlock_minutes=(
                policy_snapshot[
                    "corroborationUnlockMinutes"
                ]
            ),
            early_corroboration_allowed=(
                policy_snapshot[
                    "earlyCorroborationAllowed"
                ]
            ),
            early_corroboration_requested_at=(
                parse_timestamp(early_at)
                if early_at is not None
                else None
            ),
        )

        if result["isFinal"] is not True:

            return {
                "requestId": request_id,
                **result,
            }

        return save_finalisation(
            request_id=request_id,
            request_hash=request["requestHash"],
            outcome=result["outcome"],
            reason_code=result["reasonCode"],
            policy_version=result["policyVersion"],
            finalised_at=format_timestamp(
                current_time
            ),
            connection=conn,
        )

def finalise_authoritative_request(
    *,
    request_id: str,
    request_service,
    membership_service,
    identity_service,
    policy_service,
    corroboration_service,
    clock_service,
    receipt_service,
    authenticated_user_id: str,
    authenticated_device_id: str,
    authenticated_identity=None,
) -> dict:
    """
    Retrieve authoritative information within one
    transaction and evaluate the request outcome.

    Receipt processing occurs only after commit.
    """

    with write_connection() as conn:

        from app.account_authentication import (
            AccountAuthenticatedIdentity,
            revalidate_authenticated_identity,
        )
        from app.account_service import AccountError

        if isinstance(
            authenticated_identity,
            AccountAuthenticatedIdentity,
        ):
            if (
                authenticated_identity.simulated is not False
                or authenticated_identity.user_id != authenticated_user_id
                or authenticated_identity.device_id != authenticated_device_id
            ):
                raise AccountError(
                    "UNAUTHENTICATED",
                    "Authenticated identity binding mismatch.",
                    401,
                )

            revalidate_authenticated_identity(
                identity=authenticated_identity,
                circle_id=authenticated_identity.circle_id,
                connection=conn,
            )

        request = request_service.get_request(
            request_id,
            connection=conn,
        )

        if request is None:
            raise ValueError("REQUEST_NOT_FOUND")

        if request.get("requestId") != request_id:
            raise ValueError(
                "REQUEST_CONTEXT_MISMATCH"
            )

        if authenticated_user_id not in (
            request["requesterId"],
            request["expectedSenderId"],
        ):
            raise ValueError("ACCESS_DENIED")

        def revalidate_account_session():
            if not isinstance(
                authenticated_identity,
                AccountAuthenticatedIdentity,
            ):
                return

            if (
                authenticated_identity.simulated is not False
                or authenticated_identity.user_id != authenticated_user_id
                or authenticated_identity.device_id != authenticated_device_id
            ):
                raise AccountError(
                    "UNAUTHENTICATED",
                    "Authenticated identity binding mismatch.",
                    401,
                )

            if authenticated_identity.circle_id != request["circleId"]:
                raise AccountError(
                    "ACCESS_DENIED",
                    "Authenticated circle binding mismatch.",
                    403,
                )

            if (
                not conn.in_transaction
                or conn.execute("PRAGMA query_only").fetchone()[0] != 0
            ):
                raise ValueError("DEPENDENCY_UNAVAILABLE")

            current = revalidate_authenticated_identity(
                identity=authenticated_identity,
                circle_id=request["circleId"],
                connection=conn,
            )

            if (
                not isinstance(current, AccountAuthenticatedIdentity)
                or current.simulated is not False
                or current.user_id != authenticated_identity.user_id
                or current.device_id != authenticated_identity.device_id
                or current.member_id != authenticated_identity.member_id
                or current.circle_id != authenticated_identity.circle_id
                or current.membership_status != "ACTIVE"
                or current.device_status != "ACTIVE"
                or current.circle_trust_status != "TRUSTED"
                or current.verification_access_granted is not True
                or current._session_reference
                    != authenticated_identity._session_reference
            ):
                raise AccountError(
                    "ACCESS_DENIED",
                    "Account verification access is unavailable.",
                    403,
                )

            if not conn.in_transaction:
                raise ValueError("DEPENDENCY_UNAVAILABLE")

        revalidate_account_session()

        verify_authenticated_device(
            membership_service=membership_service,
            identity_service=identity_service,
            authenticated_user_id=authenticated_user_id,
            device_id=authenticated_device_id,
            circle_id=request["circleId"],
            connection=conn,
        )

        resolve_member_id(
            membership_service=membership_service,
            circle_id=request["circleId"],
            user_id=authenticated_user_id,
            connection=conn,
        )

        existing = get_finalisation_record(
            request_id,
            connection=conn,
        )

        if existing is not None:

            if (
                existing["requestHash"]
                != request["requestHash"]
                or existing["policyVersion"]
                != request["policyVersion"]
            ):
                raise ValueError(
                    "FINALISATION_CONTEXT_MISMATCH"
                )

            result = existing

        else:

            challenge = (
                request_service.get_challenge_for_request(
                    request_id,
                    connection=conn,
                )
            )

            if challenge is None:
                raise ValueError("CHALLENGE_NOT_FOUND")

            # Use the original canonical fields from
            # the authoritative request record.

            details = build_canonical_request_payload(
                request
            )

            policy_snapshot = (
                policy_service.get_request_policy_snapshot(
                    request_id,
                    connection=conn,
                )
            )

            if policy_snapshot is None:
                raise ValueError("POLICY_NOT_FOUND")

            policy_snapshot = _normalise_policy_snapshot(
                policy_snapshot
            )

            requester_member_id = resolve_member_id(
                membership_service=membership_service,
                circle_id=request["circleId"],
                user_id=request["requesterId"],
                connection=conn,
            )

            expected_sender_member_id = resolve_member_id(
                membership_service=membership_service,
                circle_id=request["circleId"],
                user_id=request["expectedSenderId"],
                connection=conn,
            )

            result = finalise_request(
                request=request,
                challenge=challenge,
                request_details=details,
                policy_snapshot=policy_snapshot,
                requester_member_id=requester_member_id,
                expected_sender_member_id=(
                    expected_sender_member_id
                ),
                corroboration_service=(
                    corroboration_service
                ),
                clock_service=clock_service,
                connection=conn,
            )

            if result["isFinal"] is True:

                if result["outcome"] not in (
                    "DIRECTLY_AUTHORISED",
                    "REJECTED",
                ):

                    # Validate the authoritative challenge ID.

                    challenge_id = challenge.get(
                        "challengeId"
                    )

                    if (
                        not isinstance(challenge_id, str)
                        or not challenge_id
                    ):
                        raise ValueError(
                            "INVALID_REQUEST"
                        )

                    # Expire the authoritative challenge.

                    challenge_state = challenge.get(
                        "state"
                    )

                    if challenge_state == "issued":

                        challenge_expired = (
                            request_service.expire_challenge(
                                challenge_id=challenge_id,
                                connection=conn,
                            )
                        )

                        if challenge_expired is not True:
                            raise ValueError(
                                "CHALLENGE_NOT_AVAILABLE"
                            )

                    elif challenge_state != "expired":

                        raise ValueError(
                            "CHALLENGE_NOT_AVAILABLE"
                        )

                    # Expire the authoritative request.

                    if request["status"] == "delivered":

                        status_updated = (
                            request_service.update_request_status(
                                request_id=request_id,
                                status="expired",
                                connection=conn,
                            )
                        )

                        if status_updated is not True:
                            raise ValueError(
                                "INVALID_REQUEST_STATUS"
                            )

                    elif request["status"] != "expired":

                        raise ValueError(
                            "INVALID_REQUEST_STATUS"
                        )

        # Revalidate before committing any finalisation or
        # returning an existing authoritative outcome.
        revalidate_account_session()

    # The owned transaction has committed.
    if result["isFinal"] is True:

        trigger_receipt_after_commit(
            request_id=request_id,
            receipt_service=receipt_service,
        )

    return result