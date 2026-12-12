"""Read-only corroboration opportunity and review retrieval."""

from contextlib import closing
from datetime import datetime

from policy.services.proof_generation import ProofGenerationError


class CorroborationQueryService:
    """Return allowlisted display data after authoritative authorization."""

    def __init__(
        self,
        *,
        get_connection,
        now,
        get_request,
        get_request_context,
        memberships,
        authorize,
        validate_session,
    ):
        self._get_connection = get_connection
        self._now = now
        self._get_request = get_request
        self._get_request_context = get_request_context
        self._memberships = memberships
        self._authorize = authorize
        self._validate_session = validate_session

    @staticmethod
    def _unavailable():
        return ProofGenerationError("CORROBORATION_INELIGIBLE")

    @staticmethod
    def _verify_transaction(conn):
        if (
            not conn.in_transaction
            or conn.execute("PRAGMA query_only").fetchone()[0] != 1
        ):
            raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

    def _validate_principal(self, principal, conn):
        if getattr(principal, "simulated", None) is not False:
            raise ProofGenerationError("UNAUTHENTICATED")

        for name in ("user_id", "device_id", "circle_id"):
            value = getattr(principal, name, None)

            if not isinstance(value, str) or not value.strip():
                raise ProofGenerationError("UNAUTHENTICATED")

        self._validate_session(
            principal=principal,
            circle_id=principal.circle_id,
            connection=conn,
        )

        self._verify_transaction(conn)

        member = self._memberships.get_circle_member(
            principal.circle_id,
            principal.user_id,
            connection=conn,
        )

        if (
            member is None
            or member["userId"] != principal.user_id
            or member["circleId"] != principal.circle_id
            or member["status"] != "ACTIVE"
        ):
            raise ProofGenerationError("ACCESS_DENIED")

        return member

    def _retrieve(
        self,
        *,
        principal,
        member,
        request_id,
        conn,
        include_review_details=False,
    ):
        self._verify_transaction(conn)

        request = self._get_request(
            request_id,
            connection=conn,
        )

        if request is None:
            return None

        if (
            request["requestId"] != request_id
            or request["circleId"] != principal.circle_id
            or request["requesterId"] == principal.user_id
            or request["expectedSenderId"] == principal.user_id
            or request["status"] != "delivered"
        ):
            return None

        context = self._get_request_context(
            request_id,
            connection=conn,
        )

        if context is None:
            raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

        for key in (
            "requestId",
            "circleId",
            "requesterId",
            "expectedSenderId",
            "requestHash",
            "policyVersion",
        ):
            if context[key] != request[key]:
                raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

        checked_at = self._now()

        if (
            not isinstance(checked_at, datetime)
            or checked_at.utcoffset() is None
        ):
            raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

        expiry = context["expiresAt"]

        if isinstance(expiry, str):
            expiry = datetime.fromisoformat(
                expiry.replace("Z", "+00:00")
            )

        if (
            not isinstance(expiry, datetime)
            or expiry.utcoffset() is None
        ):
            raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

        if checked_at >= expiry:
            return None

        for response in (
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        ):
            allowed = self._authorize(
                connection=conn,
                request=context,
                member=member,
                device_id=principal.device_id,
                response=response,
                checked_at=checked_at,
            )

            self._verify_transaction(conn)

            if allowed is not True:
                return None

        # Never serialize the complete request or proof context.
        result = {
            "requestId": request["requestId"],
            "requesterId": request["requesterId"],
            "expectedSenderId": request["expectedSenderId"],
            "requestType": request["requestType"],
            "amountMinor": request["amountMinor"],
            "currency": request["currency"],
            "createdAt": request["createdAt"],
            "expiresAt": context["expiresAt"],
            "policyVersion": request["policyVersion"],
            "eligible": True,
        }

        if include_review_details:
            try:
                channel = request["channel"]
                recipient = request["recipientName"]
                description = request["description"]
            except KeyError as exc:
                raise ProofGenerationError(
                    "DEPENDENCY_UNAVAILABLE"
                ) from exc

            if (
                not isinstance(channel, str)
                or not channel.strip()
                or (
                    recipient is not None
                    and not isinstance(recipient, str)
                )
                or not isinstance(description, str)
            ):
                raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

            result["reviewDetails"] = {
                "channel": channel,
                "recipientName": recipient,
                "description": description,
            }

        self._verify_transaction(conn)

        return result

    def _query(self, principal, request_id=None):
        with closing(self._get_connection()) as conn:
            if conn.in_transaction:
                raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")

            try:
                self._verify_transaction(conn)

                member = self._validate_principal(
                    principal,
                    conn,
                )

                if request_id is not None:
                    result = self._retrieve(
                        principal=principal,
                        member=member,
                        request_id=request_id,
                        conn=conn,
                        include_review_details=True,
                    )

                    if result is None:
                        raise self._unavailable()

                    return result

                rows = conn.execute(
                    """
                    SELECT requestId
                    FROM requests
                    WHERE circleId = ?
                      AND requesterId != ?
                      AND expectedSenderId != ?
                      AND status = 'delivered'
                    ORDER BY createdAt DESC, requestId DESC
                    """,
                    (
                        principal.circle_id,
                        principal.user_id,
                        principal.user_id,
                    ),
                ).fetchall()

                results = []

                for row in rows:
                    result = self._retrieve(
                        principal=principal,
                        member=member,
                        request_id=row[0],
                        conn=conn,
                    )

                    if result is not None:
                        results.append(result)

                self._verify_transaction(conn)

                return results

            finally:
                if conn.in_transaction:
                    conn.rollback()

    def list_opportunities(self, principal):
        return self._query(principal)

    def retrieve_review(self, principal, request_id):
        if not isinstance(request_id, str) or not request_id.strip():
            raise self._unavailable()

        return self._query(principal, request_id)

    def list_completed(self, principal):
        """Return the authenticated member's own accepted responses.

        Historical acceptance is independent of current request expiry,
        finalisation and credential readiness.
        """
        from app.corroboration_store import (
            get_corroboration_by_policy_decision_id,
        )
        from app.corroboration_history_store import (
            get_corroboration_history,
            validate_corroboration_history,
        )

        with closing(self._get_connection()) as conn:
            if conn.in_transaction:
                raise ProofGenerationError("DEPENDENCY_UNAVAILABLE")

            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")

            try:
                self._verify_transaction(conn)

                member = self._validate_principal(
                    principal,
                    conn,
                )

                rows = conn.execute(
                    """
                    SELECT evidence.policy_decision_id,
                           evidence.request_id
                    FROM corroborations AS evidence
                    JOIN requests AS request
                      ON request.requestId = evidence.request_id
                    WHERE evidence.corroborator_member_id = ?
                      AND request.circleId = ?
                      AND request.requesterId != ?
                      AND request.expectedSenderId != ?
                    ORDER BY evidence.policy_decision_id
                    """,
                    (
                        member["memberId"],
                        principal.circle_id,
                        principal.user_id,
                        principal.user_id,
                    ),
                ).fetchall()

                results = []
                seen = set()

                for policy_decision_id, request_id in rows:
                    self._verify_transaction(conn)

                    evidence = get_corroboration_by_policy_decision_id(
                        policy_decision_id,
                        connection=conn,
                    )

                    if evidence is None:
                        raise ProofGenerationError(
                            "DEPENDENCY_UNAVAILABLE"
                        )

                    payload = evidence["signedPayload"]

                    if (
                        evidence["verified"] is not True
                        or evidence["eligible"] is not True
                        or evidence["policyDecisionId"] != policy_decision_id
                        or payload["requestId"] != request_id
                        or payload["corroboratorId"] != member["memberId"]
                        or payload["decision"] != "CORROBORATED"
                        or payload["response"] not in {
                            "SUPPORTS_REQUEST",
                            "RAISES_CONCERN",
                        }
                        or request_id in seen
                    ):
                        raise ProofGenerationError(
                            "DEPENDENCY_UNAVAILABLE"
                        )

                    history = get_corroboration_history(
                        policy_decision_id=policy_decision_id,
                        connection=conn,
                    )

                    if history is None:
                        raise ProofGenerationError(
                            "DEPENDENCY_UNAVAILABLE"
                        )

                    if validate_corroboration_history(
                        policy_decision_id=policy_decision_id,
                        signing_reference=history["signingReference"],
                        acceptance_reference=history["acceptanceReference"],
                        credential_reference=history["credentialReference"],
                        connection=conn,
                    ) is not True:
                        raise ProofGenerationError(
                            "DEPENDENCY_UNAVAILABLE"
                        )

                    request = self._get_request(
                        request_id,
                        connection=conn,
                    )

                    if (
                        request is None
                        or request["requestId"] != request_id
                        or request["circleId"] != principal.circle_id
                        or request["requesterId"] == principal.user_id
                        or request["expectedSenderId"] == principal.user_id
                    ):
                        raise ProofGenerationError(
                            "DEPENDENCY_UNAVAILABLE"
                        )

                    seen.add(request_id)

                    results.append({
                        "requestId": request_id,
                        "requesterId": request["requesterId"],
                        "expectedSenderId": request["expectedSenderId"],
                        "requestType": request["requestType"],
                        "amountMinor": request["amountMinor"],
                        "currency": request["currency"],
                        "requestStatus": request["status"],
                        "policyVersion": payload["policyVersion"],
                        "response": payload["response"],
                        "acceptedAt": evidence["acceptedAt"],
                        "policyDecisionId": policy_decision_id,
                        "proofStatus": "VERIFIED",
                    })

                current_member = self._validate_principal(
                    principal,
                    conn,
                )

                if current_member["memberId"] != member["memberId"]:
                    raise ProofGenerationError("ACCESS_DENIED")

                self._verify_transaction(conn)

                results.sort(
                    key=lambda item: (
                        item["acceptedAt"],
                        item["requestId"],
                    ),
                    reverse=True,
                )

                return results

            finally:
                if conn.in_transaction:
                    conn.rollback()
