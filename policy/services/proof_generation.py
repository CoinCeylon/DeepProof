"""Internal authenticated Midnight proof generation."""

from contextlib import closing
from copy import deepcopy
from datetime import datetime
from threading import BoundedSemaphore

from policy.midnight.authoritative_context import build_context
from policy.midnight.native_verifier import NativeMidnightVerifier


class ProofGenerationError(RuntimeError):
    pass


class ProofGenerationService:

    def __init__(
        self,
        *,
        engine,
        store,
        memberships,
        devices,
        requests,
        credential_registry,
        get_connection,
        now,
        authorize,
        max_concurrent=2,
    ):
        self._engine = engine
        self._store = store
        self._memberships = memberships
        self._devices = devices
        self._requests = requests
        self._get_connection = get_connection
        self._now = now
        self._authorize = authorize

        self._credentials = NativeMidnightVerifier(
            engine=engine,
            credential_registry=credential_registry,
        )

        self._slots = BoundedSemaphore(max_concurrent)

    def _snapshot(
        self,
        *,
        authenticated_user_id,
        authenticated_device_id,
        request_id,
        response,
        load_witness,
        session_validator=None,
        policy_only=False,
    ):
        if policy_only and load_witness:
            raise ProofGenerationError("INVALID_READINESS_MODE")

        with closing(self._get_connection()) as conn:
            if policy_only:
                if conn.in_transaction:
                    raise ProofGenerationError(
                        "READINESS_TRANSACTION_UNAVAILABLE"
                    )

                conn.execute("PRAGMA query_only = ON")

                if conn.execute(
                    "PRAGMA query_only"
                ).fetchone()[0] != 1:
                    raise ProofGenerationError(
                        "READINESS_TRANSACTION_UNAVAILABLE"
                    )

            if not conn.in_transaction:
                conn.execute("BEGIN")

            try:
                checked_at = self._now()

                if (
                    not isinstance(checked_at, datetime)
                    or checked_at.utcoffset() is None
                ):
                    raise ProofGenerationError(
                        "INVALID_CLOCK"
                    )

                request = self._requests.get_request_context(
                    request_id,
                    connection=conn,
                )

                if (
                    request is None
                    or request["requestId"] != request_id
                ):
                    raise ProofGenerationError(
                        "REQUEST_UNAVAILABLE"
                    )

                if session_validator is not None:
                    session_validator(
                        connection=conn,
                        circle_id=request["circleId"],
                    )

                member = self._memberships.get_circle_member(
                    request["circleId"],
                    authenticated_user_id,
                    connection=conn,
                )

                if (
                    member is None
                    or member["userId"] != authenticated_user_id
                    or member["circleId"] != request["circleId"]
                    or member["status"] != "ACTIVE"
                ):
                    raise ProofGenerationError(
                        "MEMBERSHIP_INELIGIBLE"
                    )

                if not self._devices.device_belongs_to_user(
                    authenticated_device_id,
                    authenticated_user_id,
                    connection=conn,
                ):
                    raise ProofGenerationError(
                        "DEVICE_INELIGIBLE"
                    )

                if self._devices.is_circle_device_trusted_now(
                    device_id=authenticated_device_id,
                    circle_id=request["circleId"],
                    connection=conn,
                ) is not True:
                    raise ProofGenerationError(
                        "DEVICE_INELIGIBLE"
                    )

                expiry = request["expiresAt"]

                if isinstance(expiry, str):
                    expiry = datetime.fromisoformat(
                        expiry.replace("Z", "+00:00")
                    )

                if (
                    expiry.utcoffset() is None
                    or checked_at >= expiry
                ):
                    raise ProofGenerationError(
                        "REQUEST_EXPIRED"
                    )

                # Mandatory authoritative policy gate.
                # Must check lifecycle, timing, direct decisions,
                # finalisation, role and circle-specific trust.
                allowed = self._authorize(
                    connection=conn,
                    request=request,
                    member=member,
                    device_id=authenticated_device_id,
                    response=response,
                    checked_at=checked_at,
                )

                if allowed is not True:
                    raise ProofGenerationError(
                        "CORROBORATION_INELIGIBLE"
                    )

                if policy_only:
                    if not conn.in_transaction:
                        raise ProofGenerationError(
                            "READINESS_TRANSACTION_UNAVAILABLE"
                        )

                    if conn.execute(
                        "PRAGMA query_only"
                    ).fetchone()[0] != 1:
                        raise ProofGenerationError(
                            "READINESS_TRANSACTION_UNAVAILABLE"
                        )

                    return deepcopy(request), None, None

                credential = self._credentials.load_credential(
                    member_id=member["memberId"],
                    checked_at=checked_at,
                    connection=conn,
                )

                context = build_context(
                    request=request,
                    member=member,
                    device_id=authenticated_device_id,
                    credential=credential,
                    response=response,
                )

                secret = None

                if load_witness:
                    secret = self._store.load(
                        conn, credential
                    )

                return context, credential, secret

            finally:
                if conn.in_transaction:
                    conn.rollback()

    def get_authorized_policy_context(
        self,
        *,
        authenticated_user_id,
        authenticated_device_id,
        request_id,
        response,
        session_validator,
    ):
        """Retrieve internal request context after policy authorization.

        Eligibility is not proof readiness, proof verification,
        response acceptance, or permission to bypass later checks.
        """
        if response not in (
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        ):
            raise ProofGenerationError("INVALID_RESPONSE")

        for value in (
            authenticated_user_id,
            authenticated_device_id,
            request_id,
        ):
            if not isinstance(value, str) or not value.strip():
                raise ProofGenerationError("INVALID_IDENTITY")

        if not callable(session_validator):
            raise ProofGenerationError("ACCESS_DENIED")

        request, _, _ = self._snapshot(
            authenticated_user_id=authenticated_user_id,
            authenticated_device_id=authenticated_device_id,
            request_id=request_id,
            response=response,
            session_validator=session_validator,
            load_witness=False,
            policy_only=True,
        )

        if (
            not isinstance(request, dict)
            or request.get("requestId") != request_id
        ):
            raise ProofGenerationError(
                "REQUEST_UNAVAILABLE"
            )

        return request

    def check_policy_eligibility(
        self,
        *,
        authenticated_user_id,
        authenticated_device_id,
        request_id,
        response,
        session_validator,
    ):
        """Check eligibility without exposing internal context."""
        self.get_authorized_policy_context(
            authenticated_user_id=authenticated_user_id,
            authenticated_device_id=authenticated_device_id,
            request_id=request_id,
            response=response,
            session_validator=session_validator,
        )

        return True

    def check_readiness(
        self,
        *,
        authenticated_user_id,
        authenticated_device_id,
        request_id,
        response,
        session_validator,
    ):
        """Check proof readiness without generating a proof.

        This is not proof verification or response acceptance.
        Submission must independently revalidate eligibility.
        """
        if response not in (
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        ):
            raise ProofGenerationError("INVALID_RESPONSE")

        for value in (
            authenticated_user_id,
            authenticated_device_id,
            request_id,
        ):
            if not isinstance(value, str) or not value.strip():
                raise ProofGenerationError("INVALID_IDENTITY")

        if not callable(session_validator):
            raise ProofGenerationError("ACCESS_DENIED")

        self._snapshot(
            authenticated_user_id=authenticated_user_id,
            authenticated_device_id=authenticated_device_id,
            request_id=request_id,
            response=response,
            session_validator=session_validator,
            load_witness=False,
        )

        return True


    def generate(
        self,
        *,
        authenticated_user_id,
        authenticated_device_id,
        request_id,
        response,
        session_validator=None,
    ):
        if response not in (
            "SUPPORTS_REQUEST",
            "RAISES_CONCERN",
        ):
            raise ProofGenerationError("INVALID_RESPONSE")

        for value in (
            authenticated_user_id,
            authenticated_device_id,
            request_id,
        ):
            if not isinstance(value, str) or not value.strip():
                raise ProofGenerationError(
                    "INVALID_IDENTITY"
                )

        if not self._slots.acquire(blocking=False):
            raise ProofGenerationError("PROVER_BUSY")

        args = {
            "authenticated_user_id": authenticated_user_id,
            "authenticated_device_id": authenticated_device_id,
            "request_id": request_id,
            "response": response,
            "session_validator": session_validator,
        }

        secret = None

        try:
            context, credential, secret = self._snapshot(
                **args,
                load_witness=True,
            )

            # No database transaction remains open during proving.
            generated = self._engine.generate(
                context=context,
                credential=credential,
                secret=secret,
            )

            secret = None

            # Revalidate after the potentially expensive operation.
            current_context, current_credential, _ = (
                self._snapshot(
                    **args,
                    load_witness=False,
                )
            )

            if (
                current_context != context
                or current_credential != credential
            ):
                raise ProofGenerationError(
                    "PROOF_CONTEXT_CHANGED"
                )

            return {
                "proof": generated["proof"],
                "circle_id": context["circleId"],
                "action": context["action"],
                "request_id": context["requestId"],
                "request_hash": context["requestHash"],
                "challenge_id": context["challengeId"],
                "challenge_commitment": (
                    context["challengeCommitment"]
                ),
                "policy_version": context["policyVersion"],
                "response": context["response"],
            }

        except ProofGenerationError:
            raise

        except Exception:
            raise ProofGenerationError(
                "PROOF_GENERATION_UNAVAILABLE"
            ) from None

        finally:
            secret = None
            self._slots.release()
