from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from shared.canonical import sha256_hash

from shared.signatures import (
    sign_with_test_key,
    verify_signature,
)

from decisions.acceptance_workflow import (
    accept_sender_decision,
)

from decisions.decision_store import (
    initialise_store,
    save_challenge,
    get_decision,
    get_challenge,
    get_accepted_sender_decision,
    write_connection,
    read_connection,
)

from decisions.finalisation_store import (
    initialise_finalisation_store,
    get_finalisation_record,
)

from decisions.policy_service import (
    EligibilityResult,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

CHALLENGE_ID = (
    "ch_550e8400-e29b-41d4-a716-446655440001"
)

CIRCLE_ID = "circle_perera"
REQUESTER_ID = "alex"
SENDER_ID = "mum"
DEVICE_ID = "device_mum"

ISSUED_AT = "2026-11-25T12:00:00Z"
EXPIRES_AT = "2026-11-25T12:10:00Z"
CURRENT_AT = "2026-11-25T12:05:00Z"

POLICY_DECISION_ID = "policy_test_001"


def parse_time(value):

    return datetime.strptime(
        value,
        "%Y-%m-%dT%H:%M:%SZ",
    ).replace(tzinfo=timezone.utc)


def expect_error(code, callback):

    try:
        callback()

    except Exception as exc:

        actual = getattr(exc, "reason_code", None)

        if actual is None:
            actual = getattr(exc, "code", None)

        if actual is not None:
            actual = getattr(actual, "value", actual)
        else:
            actual = str(exc)

        assert actual == code, (
            f"Expected {code}, received {actual}"
        )

    else:
        raise AssertionError(
            f"Expected {code}"
        )


class TestEnvironment:

    def __init__(self, db_path):

        self.db_path = db_path

        self.private_key = (
            Ed25519PrivateKey.generate()
        )

        self.public_key = (
            self.private_key.public_key()
        )

        self.details = {
            "schemaVersion": "1.1",
            "requestId": REQUEST_ID,
            "circleId": CIRCLE_ID,
            "requesterId": REQUESTER_ID,
            "expectedSenderId": SENDER_ID,
            "channel": "email",
            "requestType": "money",
            "amountMinor": 485000,
            "currency": "USD",
            "recipientName": "Northbridge Supplies",
            "destinationAccount": "example-account",
            "description": (
                "Please confirm the payment request."
            ),
            "policyVersion": 1,
            "createdAt": ISSUED_AT,
        }

        self.request_hash = sha256_hash(
            self.details
        )

        self.request_service = Mock()
        self.membership_service = Mock()
        self.identity_service = Mock()
        self.policy_service = Mock()
        self.clock_service = Mock()
        self.corroboration_service = Mock()
        self.receipt_service = Mock()

        self.prepare_database()
        self.configure_services()


    def prepare_database(self):

        initialise_store(self.db_path)

        initialise_finalisation_store(
            self.db_path
        )

        save_challenge(
            challenge_id=CHALLENGE_ID,
            request_id=REQUEST_ID,
            db_path=self.db_path,
        )

        with write_connection(
            db_path=self.db_path
        ) as conn:

            conn.execute("""
                CREATE TABLE test_requests (
                    request_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL
                )
            """)

            conn.execute(
                """
                INSERT INTO test_requests
                VALUES (?, 'delivered')
                """,
                (REQUEST_ID,),
            )

            conn.execute("""
                CREATE TABLE test_policy_records (
                    policy_decision_id TEXT PRIMARY KEY,
                    received_at TEXT,
                    accepted_at TEXT
                )
            """)


    def configure_services(self):

        self.request_service.get_request.side_effect = (
            self.get_request
        )

        self.request_service.get_challenge.side_effect = (
            self.get_challenge
        )

        self.request_service.get_challenge_for_request.side_effect = (
            self.get_challenge_for_request
        )

        self.request_service.consume_challenge.side_effect = (
            self.consume_challenge
        )

        self.request_service.expire_challenge.side_effect = (
            self.expire_challenge
        )

        self.request_service.update_request_status.side_effect = (
            self.update_request_status
        )

        self.membership_service.get_membership.side_effect = (
            self.get_membership
        )

        self.membership_service.get_device.return_value = {
            "deviceId": DEVICE_ID,
            "ownerId": SENDER_ID,
            "status": "ACTIVE",
            "registeredAt": ISSUED_AT,
            "suspendedAt": None,
        }

        self.identity_service.get_device_public_key.return_value = (
            self.public_key
        )

        self.identity_service.is_circle_device_trusted_now.return_value = (
            True
        )

        self.identity_service.is_circle_device_trusted_at.return_value = (
            True
        )

        self.identity_service.capture_historical_trust_reference.side_effect = (
            self.capture_test_historical_trust
        )

        self.identity_service.sign_as_device.side_effect = (
            self.sign_as_device
        )

        self.policy_service.check_eligibility.side_effect = (
            self.check_eligibility
        )

        self.policy_service.get_policy_decision.side_effect = (
            self.get_policy_decision
        )

        self.policy_service.record_accepted_policy_decision.side_effect = (
            self.record_accepted_policy_decision
        )

        self.policy_service.get_request_policy_snapshot.return_value = {
            "circleId": CIRCLE_ID,
            "policyVersion": 1,
            "requiredCorroborations": 2,
            "corroborationUnlockMinutes": 5,
            "earlyCorroborationAllowed": True,
        }

        self.clock_service.now.return_value = (
            parse_time(CURRENT_AT)
        )

        self.corroboration_service.get_verified_corroborations.return_value = []

        self.receipt_service.create_receipt_for_request.side_effect = (
            self.create_receipt
        )


    def get_request(
        self,
        request_id,
        connection=None,
    ):

        row = connection.execute(
            """
            SELECT status
            FROM test_requests
            WHERE request_id = ?
            """,
            (request_id,),
        ).fetchone()

        if row is None:
            return None

        return {
            **self.details,
            "requestHash": self.request_hash,
            "status": row[0],
            "expiresAt": EXPIRES_AT,
            "earlyCorroborationRequestedAt": None,
        }


    def get_challenge(
        self,
        challenge_id,
        connection=None,
    ):

        row = connection.execute(
            """
            SELECT challenge_id, request_id, state
            FROM challenges
            WHERE challenge_id = ?
            """,
            (challenge_id,),
        ).fetchone()

        if row is None:
            return None

        return {
            "challengeId": row[0],
            "requestId": row[1],
            "state": row[2],
            "requestHash": self.request_hash,
            "requesterId": REQUESTER_ID,
            "expectedSenderId": SENDER_ID,
            "challengeCommitment": "b" * 64,
            "issuedAt": ISSUED_AT,
            "expiresAt": EXPIRES_AT,
        }


    def get_challenge_for_request(
        self,
        request_id,
        connection=None,
    ):

        if request_id != REQUEST_ID:
            return None

        return self.get_challenge(
            CHALLENGE_ID,
            connection=connection,
        )


    def consume_challenge(
        self,
        *,
        challenge_id,
        connection,
    ):

        assert connection.in_transaction

        cursor = connection.execute(
            """
            UPDATE challenges
            SET state = 'used'
            WHERE challenge_id = ?
              AND state = 'issued'
            """,
            (challenge_id,),
        )

        return cursor.rowcount == 1


    def expire_challenge(
        self,
        *,
        challenge_id,
        connection,
    ):

        assert connection.in_transaction

        cursor = connection.execute(
            """
            UPDATE challenges
            SET state = 'expired'
            WHERE challenge_id = ?
              AND state = 'issued'
            """,
            (challenge_id,),
        )

        return cursor.rowcount == 1


    def update_request_status(
        self,
        *,
        request_id,
        status,
        connection,
    ):

        assert connection.in_transaction

        cursor = connection.execute(
            """
            UPDATE test_requests
            SET status = ?
            WHERE request_id = ?
              AND status = 'delivered'
            """,
            (status, request_id),
        )

        return cursor.rowcount == 1


    def get_membership(
        self,
        *,
        circle_id,
        user_id,
        connection=None,
    ):

        return {
            "circleId": circle_id,
            "userId": user_id,
            "memberId": (
                f"member_perera_{user_id}"
            ),
            "status": "ACTIVE",
        }


    def capture_test_historical_trust(
        self,
        *,
        user_id,
        member_id,
        circle_id,
        device_id,
        connection,
    ):
        from app.clock import format_internal_timestamp

        assert connection.in_transaction
        assert user_id == SENDER_ID
        assert member_id == f"member_perera_{SENDER_ID}"
        assert circle_id == CIRCLE_ID
        assert device_id == DEVICE_ID

        return {
            "schemaVersion": 1,
            "userId": user_id,
            "memberId": member_id,
            "circleId": circle_id,
            "deviceId": device_id,
            "deviceTrustEventId": 1,
            "circleTrustEventId": 1,
            "membershipEventId": 1,
            "observedAt": format_internal_timestamp(
                self.clock_service.now()
            ),
        }


    def sign_as_device(
        self,
        *,
        authenticated_user_id,
        device_id,
        circle_id,
        payload,
        connection=None,
    ):

        assert connection.in_transaction
        assert authenticated_user_id == SENDER_ID
        assert device_id == DEVICE_ID
        assert circle_id == self.details["circleId"]

        return sign_with_test_key(
            payload,
            self.private_key,
        )


    def check_eligibility(self, **kwargs):

        conn = kwargs["connection"]

        assert conn.in_transaction

        from policy.models.policy_models import EligibilityResult as PolicyResult
        return PolicyResult(
            eligible=True, reason_code="ELIGIBLE_SENDER", policy_version=1,
            action=kwargs["action"], request_id=kwargs["request_id"],
            circle_id=kwargs["circle_id"], member_id=kwargs["member_id"],
            device_id=kwargs["device_id"], submission_id=kwargs["submission_id"],
            decision=kwargs["decision"], received_at=kwargs["received_at"],
            evaluated_at=kwargs["received_at"],
            request_hash=self.request_service.get_request(kwargs["request_id"], connection=conn)["requestHash"],
        )

    def get_policy_decision(self, policy_decision_id, connection=None):
        import json
        row = connection.execute(
            "SELECT received_at, accepted_at FROM test_policy_records WHERE policy_decision_id = ?",
            (policy_decision_id,),
        ).fetchone()
        if row is None:
            return None
        fields = json.loads(row[0])
        for name in ("received_at", "evaluated_at"):
            fields[name] = parse_time(fields[name])
        return SimpleNamespace(**fields, accepted_at=parse_time(row[1]))

    def record_accepted_policy_decision(self, *, result, received_at, accepted_at, connection):
        import json
        assert connection.in_transaction
        assert result.received_at == received_at
        fields = {name: getattr(result, name) for name in (
            "request_id", "circle_id", "member_id", "device_id", "action", "eligible",
            "reason_code", "policy_version", "proof_status", "verification_mode",
            "submission_id", "decision", "request_hash", "response", "proof_ref", "proof_digest",
        )}
        fields.update(policy_decision_id=POLICY_DECISION_ID,
                      evaluated_at=result.evaluated_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      received_at=received_at.strftime("%Y-%m-%dT%H:%M:%SZ"))
        connection.execute(
            "INSERT INTO test_policy_records (policy_decision_id, received_at, accepted_at) VALUES (?, ?, ?)",
            (POLICY_DECISION_ID, json.dumps(fields), accepted_at.strftime("%Y-%m-%dT%H:%M:%SZ")),
        )
        return self.get_policy_decision(POLICY_DECISION_ID, connection=connection)


    def create_receipt(self, request_id):

        # Independent connection must be able to
        # see the committed finalisation.

        with read_connection(
            db_path=self.db_path
        ) as conn:

            record = get_finalisation_record(
                request_id,
                connection=conn,
            )

            assert record is not None
            assert record["isFinal"] is True

        return {
            "requestId": request_id,
            "status": "TEST_RECEIPT",
        }


    def accept(self, **overrides):

        arguments = {
            "request_service": self.request_service,
            "membership_service": self.membership_service,
            "identity_service": self.identity_service,
            "policy_service": self.policy_service,
            "clock_service": self.clock_service,
            "authenticated_user_id": SENDER_ID,
            "challenge_id": CHALLENGE_ID,
            "device_id": DEVICE_ID,
            "decision": "CONFIRMED",
            "submitted_at": parse_time(CURRENT_AT),
            "submission_id": __import__("request_management.app.services.submission_service", fromlist=["generate_submission_id"]).generate_submission_id(),
        }

        arguments.update(overrides)

        with write_connection(
            db_path=self.db_path
        ) as conn:

            with patch(
                "decisions.historical_trust_store.validate_historical_trust_reference",
                side_effect=self.validate_test_historical_trust,
            ):
                return accept_sender_decision(
                    **arguments,
                    connection=conn,
                )


    def validate_test_historical_trust(
        self,
        *,
        reference,
        user_id,
        member_id,
        circle_id,
        device_id,
        connection,
    ):
        assert connection.in_transaction

        return reference == self.capture_test_historical_trust(
            user_id=user_id,
            member_id=member_id,
            circle_id=circle_id,
            device_id=device_id,
            connection=connection,
        )


    def finalisation(self):

        with read_connection(
            db_path=self.db_path
        ) as conn:

            return get_finalisation_record(
                REQUEST_ID,
                connection=conn,
            )


    def evidence(self):

        with read_connection(
            db_path=self.db_path
        ) as conn:

            return get_accepted_sender_decision(
                REQUEST_ID,
                connection=conn,
            )


    def status(self):

        with read_connection(
            db_path=self.db_path
        ) as conn:

            return conn.execute(
                """
                SELECT status
                FROM test_requests
                WHERE request_id = ?
                """,
                (REQUEST_ID,),
            ).fetchone()[0]


    def policy_count(self):

        with read_connection(
            db_path=self.db_path
        ) as conn:

            return conn.execute(
                """
                SELECT COUNT(*)
                FROM test_policy_records
                """
            ).fetchone()[0]


    def assert_rolled_back(self):

        assert get_decision(
            self.db_path,
            REQUEST_ID,
        ) is None

        assert get_challenge(
            self.db_path,
            CHALLENGE_ID,
        )["state"] == "issued"

        assert self.status() == "delivered"
        assert self.finalisation() is None
        assert self.policy_count() == 0


# ==========================================
# DIRECT ACCEPTANCE TESTS
# ==========================================


def run_tests():

    # Test 1: Successful confirmation

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        result = env.accept()

        assert result["success"] is True
        assert result["decision"] == "CONFIRMED"
        assert env.status() == "confirmed"

        assert env.finalisation()["outcome"] == (
            "DIRECTLY_AUTHORISED"
        )

        assert get_challenge(
            env.db_path,
            CHALLENGE_ID,
        )["state"] == "used"

        assert env.policy_count() == 1

        evidence = env.evidence()

        assert verify_signature(
            evidence["signedPayload"],
            evidence["signature"],
            env.public_key,
        ) is True

        assert evidence["policyDecisionId"] == (
            POLICY_DECISION_ID
        )

        assert evidence["acceptedAt"] == (
            env.finalisation()["finalisedAt"]
        )

    print("Test 1 passed: Direct confirmation")


    # Test 2: Successful rejection

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        result = env.accept(
            decision="REJECTED"
        )

        assert result["success"] is True
        assert env.status() == "rejected"

        assert env.finalisation()["outcome"] == (
            "REJECTED"
        )

        assert get_challenge(
            env.db_path,
            CHALLENGE_ID,
        )["state"] == "used"

    print("Test 2 passed: Direct rejection")


    # Test 3: Unauthorized sender

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        expect_error(
            "UNAUTHORISED_SENDER",
            lambda: env.accept(
                authenticated_user_id="alex"
            ),
        )

        env.assert_rolled_back()

    print("Test 3 passed: Unauthorized sender rejected")


    # Test 4: Untrusted device

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.identity_service.is_circle_device_trusted_now.return_value = (
            False
        )

        expect_error(
            "DEVICE_NOT_TRUSTED",
            env.accept,
        )

        env.assert_rolled_back()

    print("Test 4 passed: Untrusted device rejected")


    # Test 5: Invalid signature

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.identity_service.sign_as_device.side_effect = (
            None
        )

        env.identity_service.sign_as_device.return_value = (
            "invalid-signature"
        )

        expect_error(
            "INVALID_SIGNATURE",
            env.accept,
        )

        env.assert_rolled_back()

    print("Test 5 passed: Invalid signature rejected")


    # Test 6: Expired direct submission

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.clock_service.now.return_value = (
            parse_time(EXPIRES_AT)
        )

        expect_error(
            "CHALLENGE_EXPIRED",
            lambda: env.accept(
                submitted_at=parse_time(EXPIRES_AT)
            ),
        )

        env.assert_rolled_back()

    print("Test 6 passed: Expired submission rejected")


    # Test 7: Duplicate direct decision

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.accept()

        original = env.finalisation()

        expect_error(
            "DECISION_ALREADY_ACCEPTED",
            env.accept,
        )

        assert env.finalisation() == original

        assert (
            env.request_service.consume_challenge.call_count
            == 1
        )

    print("Test 7 passed: Duplicate decision rejected")


    # Test 8: Refused challenge consumption

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.request_service.consume_challenge.side_effect = (
            None
        )

        env.request_service.consume_challenge.return_value = (
            False
        )

        expect_error(
            "CHALLENGE_NOT_AVAILABLE",
            env.accept,
        )

        env.assert_rolled_back()

    print("Test 8 passed: Consumption refusal rolled back")


    # Test 9: Refused request status update

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.request_service.update_request_status.side_effect = (
            None
        )

        env.request_service.update_request_status.return_value = (
            False
        )

        expect_error(
            "INVALID_REQUEST_STATUS",
            env.accept,
        )

        env.assert_rolled_back()

    print("Test 9 passed: Status refusal rolled back")


    # Test 10: Finalisation persistence failure

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        with patch(
            "decisions.acceptance_workflow.save_finalisation",
            side_effect=RuntimeError(
                "SIMULATED_FINALISATION_FAILURE"
            ),
        ):

            expect_error(
                "SIMULATED_FINALISATION_FAILURE",
                env.accept,
            )

        env.assert_rolled_back()

    print("Test 10 passed: Finalisation failure rolled back")


    # Test 11: Policy persistence failure

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.policy_service.record_accepted_policy_decision.side_effect = (
            RuntimeError(
                "SIMULATED_POLICY_FAILURE"
            )
        )

        expect_error(
            "SIMULATED_POLICY_FAILURE",
            env.accept,
        )

        env.assert_rolled_back()

        print("Test 11 passed: Policy failure rolled back")


    # Test 12: Suspended sender membership

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.membership_service.get_membership.side_effect = None

        env.membership_service.get_membership.return_value = {
            "circleId": CIRCLE_ID,
            "userId": SENDER_ID,
            "memberId": "member_perera_mum",
            "status": "SUSPENDED",
        }

        expect_error(
            "MEMBER_NOT_ACTIVE",
            env.accept,
        )

        env.assert_rolled_back()

        env.policy_service.check_eligibility.assert_not_called()

        env.identity_service.sign_as_device.assert_not_called()

        env.request_service.consume_challenge.assert_not_called()

        env.request_service.update_request_status.assert_not_called()

    print("Test 12 passed: Suspended sender rejected")


    # Test 13: Removed sender membership

    with TemporaryDirectory() as folder:

        env = TestEnvironment(
            str(Path(folder) / "test.db")
        )

        env.membership_service.get_membership.side_effect = None

        env.membership_service.get_membership.return_value = {
            "circleId": CIRCLE_ID,
            "userId": SENDER_ID,
            "memberId": "member_perera_mum",
            "status": "REMOVED",
        }

        expect_error(
            "MEMBER_NOT_ACTIVE",
            env.accept,
        )

        env.assert_rolled_back()

        env.policy_service.check_eligibility.assert_not_called()

        env.identity_service.sign_as_device.assert_not_called()

        env.request_service.consume_challenge.assert_not_called()

        env.request_service.update_request_status.assert_not_called()

    print("Test 13 passed: Removed sender rejected")


    print(
        "\nAll 13 direct acceptance tests passed!"
    )


if __name__ == "__main__":

    run_tests()
