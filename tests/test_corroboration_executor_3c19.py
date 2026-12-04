
import base64
import hashlib
import sqlite3
import pytest

from app import corroboration_service as stage_one_service

from test_corroboration_acceptance import (
    StageOneProof,
    StageOneDatetime,
    stage_one_timezone,
)

@pytest.fixture
def stage_one_context():
    request = {
        "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
        "circleId": "circle_test",
        "requestHash": "a" * 64,
        "requesterId": "alex",
        "expectedSenderId": "mum",
        "policyVersion": 1,
        "createdAt": "2026-11-26T10:00:00Z",
        "status": "delivered",
        "earlyCorroborationRequestedAt": None,
    }

    challenge = {
        "challengeId": 'ch_550e8400-e29b-41d4-a716-446655440001',
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "challengeCommitment": "b" * 64,
        "issuedAt": request["createdAt"],
        "expiresAt": "2026-11-26T10:10:00Z",
        "state": "issued",
    }

    proof = StageOneProof(
        proof="test-opaque-proof",
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge["challengeCommitment"],
        policy_version=request["policyVersion"],
        response="SUPPORTS_REQUEST",
    )

    lifecycle = {
        "requestId": request["requestId"],
        "requestStatus": "delivered",
        "challengeState": "issued",
        "serverTime": "2026-11-26T10:06:00Z",
        "expiresAt": challenge["expiresAt"],
        "corroborationAvailableAt": "2026-11-26T10:05:00Z",
        "corroborationAvailable": True,
        "earlyCorroborationRequestedAt": None,
        "policyVersion": 1,
    }

    inputs = {
        "submission_id":
            "sub_550e8400-e29b-41d4-a716-446655440000",
        "received_at": StageOneDatetime(
            2026, 11, 26, 10, 6,
            tzinfo=stage_one_timezone.utc,
        ),
        "authenticated_user_id": "dilini",
        "authenticated_device_id": "device_dilini_01",
        "request_id": request["requestId"],
        "response": "SUPPORTS_REQUEST",
        "proof": proof,
    }

    return request, challenge, proof, lifecycle, inputs

@pytest.fixture
def authoritative_executor_runtime_3c19(
    tmp_path,
    monkeypatch,
    stage_one_context,
):
    import dataclasses
    import importlib
    import sqlite3

    from collections.abc import Mapping
    from contextlib import contextmanager

    from person5.services import eligibility_service as policy
    from person5.services.wiring import init_policy_service
    from person5.services.verifier import UnconfiguredVerifier

    from person5.models.policy_models import MemberRecord

    from person5.repositories import policy_repository as repository

    request, challenge, _, lifecycle, inputs = (
        stage_one_context
    )

    received = inputs["received_at"]

    db_path = tmp_path / "3c10-authoritative-policy.sqlite3"

    assert not db_path.exists()

    original_deps = policy._deps
    original_executor = policy._executor
    original_slots = policy._slots

    monkeypatch.setattr(policy, "_deps", None)
    monkeypatch.setattr(policy, "_executor", None)
    monkeypatch.setattr(policy, "_slots", None)

    opened = []
    events = []
    verification_calls = []

    controls = {
        "trusted": True,
        "accepted_ids": frozenset(),
    }

    def connect():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

        opened.append(conn)

        return conn

    @contextmanager
    def transaction():
        conn = connect()

        try:
            conn.execute("BEGIN IMMEDIATE")

            yield conn

            conn.commit()

        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise

        finally:
            conn.close()

    def check_connection(conn):
        assert conn is not None
        assert conn.in_transaction

        assert any(
            conn is item for item in opened
        )

    def check_request(request_id, connection):
        check_connection(connection)

        assert request_id == request["requestId"]

    class Requests:

        def get_request(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("request")

            return dict(request)

        def get_challenge_for_request(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("challenge")

            return dict(challenge)

        def get_waiting_timing_status(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("timing")

            return dict(lifecycle)

        def get_accepted_corroborator_ids(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("accepted_corroborators")

            return controls["accepted_ids"]

        def has_accepted_sender_decision(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("sender_decision")

            return False

    class Memberships:

        def get_member_by_id(
            self, member_id, connection=None
        ):
            check_connection(connection)

            assert member_id == "member_dilini"

            events.append("membership")

            return member_record

    class Devices:

        def device_belongs_to_user(
            self, device_id, user_id, connection=None
        ):
            check_connection(connection)

            assert device_id == inputs[
                "authenticated_device_id"
            ]

            assert user_id == inputs[
                "authenticated_user_id"
            ]

            events.append("device_ownership")

            return True

        def is_device_trusted_now(
            self, device_id, connection=None
        ):
            check_connection(connection)

            assert device_id == inputs[
                "authenticated_device_id"
            ]

            events.append("device_trust")

            return controls["trusted"]

    class Finalisations:

        def get_finalisation_record(
            self, request_id, connection=None
        ):
            check_request(request_id, connection)

            events.append("finalisation")

            return None

    def snapshot():
        conn = connect()

        try:
            conn.execute("BEGIN")

            return tuple(
                (
                    table,
                    tuple(
                        tuple(row)
                        for row in conn.execute(
                            "SELECT * FROM " + table
                            + " ORDER BY rowid"
                        ).fetchall()
                    ),
                )
                for table in (
                    "policy_snapshots",
                    "policy_audit",
                    "stored_proofs",
                    "policy_decisions",
                )
            )

        finally:
            conn.rollback()
            conn.close()

    try:
        init_policy_service(
            memberships=Memberships(),
            devices=Devices(),
            requests=Requests(),
            finalisations=Finalisations(),
            now=lambda: received,
            get_connection=connect,
            transaction=transaction,
            verifier_mode="real",
        )

        deps = policy.get_dependencies()

        assert type(deps.verifier) is UnconfiguredVerifier

        assert deps.allowed_verification_modes == (
            frozenset({"REAL_MIDNIGHT"})
        )

        # Use the actual frozen policy factory.

        module = importlib.import_module(
            'person5.services.policy_config_service'
        )

        factory = getattr(
            module,
            'default_policy',
        )

        settings = factory(request["circleId"])

        if not isinstance(settings, Mapping):
            settings = settings.settings

        settings = dict(settings)

        assert settings["circle_id"] == request["circleId"]
        assert settings["policy_version"] == 1

        # Persist through the actual repository.
        # Do not replace policy lookup with a mock.

        with transaction() as conn:
            persisted = repository.save_policy_snapshot(
                conn,
                settings,
                received,
                changed_by="system",
            )

        with transaction() as conn:
            loaded = repository.get_policy_version(
                conn,
                request["circleId"],
                request["policyVersion"],
            )

            assert loaded is not None
            assert loaded.policy_version == 1
            assert loaded.settings == persisted.settings

        # Construct the actual membership model using
        # the requirements of the persisted policy.

        member_values = {
            "member_id": "member_dilini",
            "user_id": inputs["authenticated_user_id"],
            "circle_id": request["circleId"],
            "status": loaded.eligible_status,
            "roles": frozenset({loaded.required_role}),
            "permissions": frozenset({
                loaded.required_permission
            }),
        }

        required_fields = {
            field.name
            for field in dataclasses.fields(MemberRecord)
            if (
                field.init
                and field.default is dataclasses.MISSING
                and field.default_factory is dataclasses.MISSING
            )
        }

        assert required_fields.issubset(member_values), (
            "Unexpected required membership fields",
            required_fields - member_values.keys(),
        )

        member_record = MemberRecord(**member_values)

        original_verify = deps.verifier.verify

        # Observe the actual verifier without replacing
        # its result or changing its verification mode.

        def observe_verify(submission, binding):
            result = original_verify(
                submission,
                binding,
            )

            verification_calls.append(
                (submission, binding, result)
            )

            return result

        monkeypatch.setattr(
            deps.verifier,
            "verify",
            observe_verify,
        )

        initial = snapshot()

        assert initial[2:] == (
            ("stored_proofs", ()),
            ("policy_decisions", ()),
        )

        print("Actual persisted policy snapshot: VALIDATED")
        print("Actual membership model: VALIDATED")
        print("Native verifier: UNCONFIGURED")
        print("Simulated fallback: DISABLED")

        from app import corroboration_store as evidence_store
        with transaction() as evidence_connection:
            evidence_store.initialize_corroboration_tables(evidence_connection)
            assert evidence_connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0] == 1

            parents = (
                (
                    "requests",
                    "requestId",
                    request["requestId"],
                ),
                (
                    "circle_members",
                    "member_id",
                    "member_dilini",
                ),
                (
                    "devices",
                    "id",
                    inputs["authenticated_device_id"],
                ),
            )

            for table, column, identity in parents:
                exists = evidence_connection.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = ?",
                    (table,),
                ).fetchone()

                if exists is None:
                    evidence_connection.execute(
                        f"CREATE TABLE {table} "
                        f"({column} TEXT PRIMARY KEY)"
                    )

                    evidence_connection.execute(
                        f"INSERT INTO {table} ({column}) VALUES (?)",
                        (identity,),
                    )

                else:
                    existing = evidence_connection.execute(
                        f"SELECT 1 FROM {table} WHERE {column} = ?",
                        (identity,),
                    ).fetchone()

                    assert existing is not None, (
                        "Existing foundation table lacks fixture parent",
                        table,
                        identity,
                    )


            # 3C21E: preserve the existing controlled version-2
            # binding and establish its actual registry history.
            from app import credential_registry
            from datetime import timedelta

            credential_registry.initialize_credential_tables(
                evidence_connection
            )

            previous_created = received - timedelta(days=2)
            replacement_time = received - timedelta(days=1)
            credential_expiry = received + timedelta(days=1)

            credential_rows = (
                (
                    "credential_3c21e_predecessor",
                    "member_dilini",
                    "d" * 64,
                    1,
                    1,
                    "REVOKED",
                    stage_one_service.format_timestamp(
                        previous_created
                    ),
                    stage_one_service.format_timestamp(
                        credential_expiry
                    ),
                    stage_one_service.format_timestamp(
                        replacement_time
                    ),
                ),
                (
                    "credential_3c11_controlled",
                    "member_dilini",
                    "c" * 64,
                    1,
                    2,
                    "ACTIVE",
                    stage_one_service.format_timestamp(
                        replacement_time
                    ),
                    stage_one_service.format_timestamp(
                        credential_expiry
                    ),
                    None,
                ),
            )

            evidence_connection.executemany(
                """
                INSERT INTO member_credentials (
                    credential_id,
                    member_id,
                    credential_commitment,
                    commitment_version,
                    credential_version,
                    status,
                    created_at,
                    expires_at,
                    revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                credential_rows,
            )

            original_credential = (
                credential_registry.get_member_credential_at(
                    "member_dilini",
                    received,
                    connection=evidence_connection,
                )
            )

            assert original_credential is not None

            assert original_credential["credentialId"] == (
                "credential_3c11_controlled"
            )

            assert original_credential["credentialVersion"] == 2

            assert original_credential["credentialCommitment"] == (
                "c" * 64
            )

            assert credential_registry.is_credential_valid_at(
                "credential_3c11_controlled",
                received,
                connection=evidence_connection,
            ) is True

            assert credential_registry.is_credential_valid_at(
                "credential_3c21e_predecessor",
                received,
                connection=evidence_connection,
            ) is False

            assert evidence_connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

            print("3C16 controlled foreign-key parents: VALIDATED")
            print("3C16 foreign-key enforcement: ENABLED")
        atomic_outcome = {'committed': False}
        yield {
            "events": events,
            "controls": controls,
            "verification_calls": verification_calls,
            "snapshot": snapshot,
            "initial_snapshot": initial,
            "policy": loaded,
            "connect": connect,
            "transaction": transaction,
            "atomic_outcome": atomic_outcome,
        }

        before_tables = dict(initial)
        after_tables = dict(snapshot())

        assert set(before_tables) == set(after_tables)

        assert "stored_proofs" in before_tables
        assert before_tables["stored_proofs"] == ()

        assert len(after_tables["stored_proofs"]) == 1

        excluded = {"stored_proofs"}

        if atomic_outcome["committed"]:
            excluded.add("policy_decisions")
            assert len(after_tables["policy_decisions"]) == 1

        assert {
            key: value
            for key, value in after_tables.items()
            if key not in excluded
        } == {
            key: value
            for key, value in before_tables.items()
            if key not in excluded
        }

        with transaction() as evidence_connection:
            count = evidence_connection.execute(
                "SELECT COUNT(*) FROM corroborations"
            ).fetchone()[0]

        assert count == int(atomic_outcome["committed"])

        print(
            "3C12 immutable fixture teardown:",
            "ONE DURABLE PROOF PRESERVED",
        )

    finally:
        executor = policy._executor

        try:
            if executor is not None:
                executor.shutdown(wait=True)

        finally:
            policy._deps = original_deps
            policy._executor = original_executor
            policy._slots = original_slots

            for conn in opened:
                conn.close()


@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
@pytest.mark.parametrize(
    "atomic_case",
    ["success", "evidence_failure"],
)
def test_3c19_complete_authoritative_executor(
    authoritative_executor_runtime_3c19,
    stage_one_context,
    monkeypatch,
    response,
    atomic_case,
):
    import rfc8785

    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    from person5.services import eligibility_service as policy

    from person5.midnight.policy_verifier import (
        NativePolicyVerifier,
    )

    from person5.models.proof import MidnightProofSubmission

    from person5.repositories import (
        policy_repository as repository,
    )

    from app import corroboration_store as evidence_store

    service = stage_one_service

    runtime = authoritative_executor_runtime_3c19

    request, challenge, _, lifecycle, original_inputs = (
        stage_one_context
    )

    inputs = dict(original_inputs)

    received = inputs["received_at"]

    scenario = "valid"

    member = {
        "memberId": "member_dilini",
        "userId": inputs["authenticated_user_id"],
        "circleId": request["circleId"],
    }

    raw_proof = b"3c19-controlled-engine-not-genuine-proof"

    encoded_proof = base64.b64encode(
        raw_proof
    ).decode("ascii")

    expected_digest = hashlib.sha256(
        raw_proof
    ).hexdigest()

    proof = MidnightProofSubmission(
        proof=encoded_proof,
        circle_id=request["circleId"],
        action="CORROBORATE",
        request_id=request["requestId"],
        request_hash=request["requestHash"],
        challenge_id=challenge["challengeId"],
        challenge_commitment=challenge["challengeCommitment"],
        policy_version=request["policyVersion"],
        response=response,
    )

    inputs["response"] = response
    inputs["proof"] = proof

    # Actual application payload validation.
    # No signing or persistence occurs during preflight.

    payload_preflight = service.build_corroboration_payload(
        request_context=request,
        challenge_context=challenge,
        corroborator_member_id=member["memberId"],
        device_id=inputs["authenticated_device_id"],
        response=response,
        signed_at=service.format_timestamp(received),
    )

    assert payload_preflight["challengeId"] == (
        challenge["challengeId"]
    )

    assert payload_preflight["challengeId"] == (
        proof.challenge_id
    )

    assert payload_preflight["response"] == response

    assert payload_preflight["decision"] == "CORROBORATED"

    assert len(payload_preflight) == 14

    print("Actual signed-payload builder preflight: PASS")


    credential = {
        "credentialId": "credential_3c11_controlled",
        "memberId": member["memberId"],
        "credentialCommitment": "c" * 64,
        "commitmentVersion": 1,
        "credentialVersion": 2,
        "status": "ACTIVE",
    }

    if scenario == "inactive":
        credential["status"] = "REVOKED"

    if scenario == "unsupported_version":
        credential["commitmentVersion"] = 99

    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(
            self,
            member_id,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert member_id == member["memberId"]

            credential_calls.append(
                ("lookup", connection)
            )

            if scenario == "missing":
                return None

            return dict(credential)

        def is_credential_valid_at(
            self,
            credential_id,
            checked_at,
            connection=None,
        ):
            assert connection is not None
            assert connection.in_transaction

            assert credential_id == credential[
                "credentialId"
            ]

            assert checked_at == received

            assert credential_calls[-1][0] == "lookup"
            assert credential_calls[-1][1] is connection

            credential_calls.append(
                ("validity", connection)
            )

            return scenario != "invalid"

    expected_context = {
        "circleId": request["circleId"],
        "requestId": request["requestId"],
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": member["memberId"],
        "deviceId": inputs["authenticated_device_id"],
        "action": "CORROBORATE",
        "decision": "CORROBORATED",
        "response": response,
        "challengeId": challenge["challengeId"],
        "challengeCommitment": challenge[
            "challengeCommitment"
        ],
        "policyVersion": request["policyVersion"],
        "expiresAt": challenge["expiresAt"],
        "credentialId": credential["credentialId"],
        "commitmentVersion": 1,
        "credentialVersion": 2,
    }

    controlled_reference = (
        "proof_3c11_controlled_" + response.lower()
    )

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(
            self,
            *,
            context,
            commitment,
            proof,
        ):
            assert scenario == "valid"

            assert context == expected_context

            assert commitment == credential[
                "credentialCommitment"
            ]

            assert proof == encoded_proof

            engine_calls.append(
                (dict(context), commitment, proof)
            )

            return controlled_reference

    deps = policy.get_dependencies()

    native = NativePolicyVerifier(
        engine=ControlledEngine(),
        now=lambda: received,
        credential_registry=ControlledRegistry(),
    )

    # Reuse the configured actual policy service.
    # Replace only its test verifier dependency.
    # Do not manufacture EligibilityResult or
    # ProofVerificationResult objects.

    monkeypatch.setattr(
        deps,
        "verifier",
        native,
    )

    assert policy.get_dependencies().verifier is native

    assert deps.allowed_verification_modes == (
        frozenset({"REAL_MIDNIGHT"})
    )


    # Controlled foundation boundaries only.
    # Actual P4 orchestration and P5 policy services
    # remain in execution.

    monkeypatch.setattr(
        service.database,
        "get_connection",
        runtime["connect"],
    )

    monkeypatch.setattr(
        service.database,
        "transaction",
        runtime["transaction"],
    )

    monkeypatch.setattr(
        service, "now", lambda: received
    )

    def require_connection(connection):
        assert connection is not None
        assert connection.in_transaction

    def get_request(*, request_id, connection):
        require_connection(connection)
        assert request_id == request["requestId"]
        return dict(request)

    def get_challenge(*, request_id, connection):
        require_connection(connection)
        assert request_id == request["requestId"]
        return dict(challenge)

    def availability(**kwargs):
        require_connection(kwargs["connection"])
        assert kwargs["request_id"] == request["requestId"]
        return dict(lifecycle)

    def membership(**kwargs):
        require_connection(kwargs["connection"])
        assert kwargs["request_context"] == request
        assert kwargs["authenticated_user_id"] == member["userId"]
        assert kwargs["authenticated_device_id"] == (
            inputs["authenticated_device_id"]
        )
        return dict(member)

    monkeypatch.setattr(service, "get_request", get_request)

    monkeypatch.setattr(
        service, "get_challenge_for_request", get_challenge
    )

    monkeypatch.setattr(
        service, "require_corroboration_available", availability
    )

    monkeypatch.setattr(
        service, "require_eligible_corroborator", membership
    )

    private_key = Ed25519PrivateKey.generate()

    signing_calls = []

    def sign_as_device(**kwargs):
        require_connection(kwargs["connection"])

        assert kwargs["authenticated_user_id"] == member["userId"]
        assert kwargs["device_id"] == inputs["authenticated_device_id"]
        assert kwargs["circle_id"] == request["circleId"]

        payload = kwargs["payload"]

        assert payload["response"] == response
        assert payload["decision"] == "CORROBORATED"

        signing_calls.append(dict(payload))

        return base64.b64encode(
            private_key.sign(rfc8785.dumps(payload))
        ).decode("ascii")

    def get_public_key(*, device_id, connection):
        require_connection(connection)
        assert device_id == inputs["authenticated_device_id"]
        return private_key.public_key()

    def historical_trust(**kwargs):
        require_connection(kwargs["connection"])
        assert kwargs["device_id"] == inputs["authenticated_device_id"]
        return True

    def historical_membership(**kwargs):
        require_connection(kwargs["connection"])

        assert kwargs["circle_id"] == request["circleId"]

        if kwargs["user_id"] != member["userId"]:
            return None

        return {
            **member,
            "status": "ACTIVE",
            "roles": ["CORROBORATOR"],
            "permissions": ["CORROBORATE_REQUEST"],
        }

    monkeypatch.setattr(
        service, "sign_as_device", sign_as_device
    )

    monkeypatch.setattr(
        service, "get_device_public_key", get_public_key
    )

    monkeypatch.setattr(
        service, "is_device_trusted_at", historical_trust
    )

    monkeypatch.setattr(
        service, "get_membership_at", historical_membership
    )

    # Observe actual signature verification.
    # Never replace the verification result.

    original_verify = service.verify_signature

    signature_checks = []

    def observe_signature(**kwargs):
        result = original_verify(**kwargs)
        signature_checks.append(result)
        return result

    monkeypatch.setattr(
        service, "verify_signature", observe_signature
    )

    # Observe actual evidence persistence and inject
    # failure only after both repositories have written.

    original_persist = (
        service._persist_accepted_corroboration_stage_two
    )

    inserted_evidence = []

    class ControlledEvidenceFailure(Exception):
        pass

    def observe_persistence(**kwargs):
        evidence = original_persist(**kwargs)

        connection = kwargs["connection"]

        require_connection(connection)

        record = (
            repository.get_accepted_policy_decision_by_submission_id(
                inputs["submission_id"],
                connection=connection,
            )
        )

        assert record is not None

        assert record.policy_decision_id == (
            evidence["policyDecisionId"]
        )

        assert evidence_store.get_verified_corroborations(
            request["requestId"],
            connection=connection,
        ) == [evidence]

        inserted_evidence.append(evidence)

        if atomic_case == "evidence_failure":
            raise ControlledEvidenceFailure(
                "Failure after actual policy and evidence insertion"
            )

        return evidence

    monkeypatch.setattr(
        service,
        "_persist_accepted_corroboration_stage_two",
        observe_persistence,
    )

    assert runtime["snapshot"]() == runtime["initial_snapshot"]

    execute = service._execute_authoritative_corroboration_acceptance

    if atomic_case == "evidence_failure":
        with pytest.raises(
            ControlledEvidenceFailure,
            match="after actual policy and evidence insertion",
        ):
            execute(**inputs)

        result = None

    else:
        result = execute(**inputs)

        runtime["atomic_outcome"]["committed"] = True

        assert set(result) == {
            "success",
            "submissionId",
            "requestId",
            "decision",
            "response",
            "evidence",
        }

        assert result["success"] is True
        assert result["submissionId"] == inputs["submission_id"]
        assert result["requestId"] == request["requestId"]
        assert result["decision"] == "CORROBORATED"
        assert result["response"] == response

        evidence = result["evidence"]

        assert set(evidence) == {
            "signedPayload",
            "signature",
            "verified",
            "eligible",
            "receivedAt",
            "acceptedAt",
            "policyDecisionId",
        }

        assert evidence["verified"] is True
        assert evidence["eligible"] is True
        assert evidence == inserted_evidence[0]

        private_key.public_key().verify(
            base64.b64decode(
                evidence["signature"], validate=True
            ),
            rfc8785.dumps(evidence["signedPayload"]),
        )

    assert len(inserted_evidence) == 1
    assert len(signing_calls) == 1
    assert signature_checks == [True]
    assert len(engine_calls) == 1

    # Independent read after transaction exit.

    with runtime["transaction"]() as connection:
        record = (
            repository.get_accepted_policy_decision_by_submission_id(
                inputs["submission_id"],
                connection=connection,
            )
        )

        rows = evidence_store.get_verified_corroborations(
            request["requestId"],
            connection=connection,
        )

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        if atomic_case == "success":
            assert record is not None
            assert rows == [result["evidence"]]
            assert record.response == response
            assert record.received_at == received
            assert record.accepted_at == received

        else:
            assert record is None
            assert rows == []

    stored = repository.get_proof_by_submission_id(
        inputs["submission_id"],
        connection=None,
    )

    assert stored is not None
    assert stored.proof == encoded_proof
    assert stored.proof_digest == expected_digest
    assert stored.received_at == received
    assert stored.context_binding.response == response

    assert repository.get_proof_by_ref(
        stored.proof_ref,
        connection=None,
    ) == stored

    if atomic_case == "success":
        assert record.proof_ref == stored.proof_ref
        assert record.proof_digest == stored.proof_digest

        before_retry = runtime["snapshot"]()

        def forbidden(*args, **kwargs):
            raise AssertionError(
                "Historical retry attempted new acceptance"
            )

        monkeypatch.setattr(
            service,
            "_prepare_corroboration_stage_one",
            forbidden,
        )

        monkeypatch.setattr(
            service, "sign_as_device", forbidden
        )

        monkeypatch.setattr(
            service, "require_eligible_corroborator", forbidden
        )

        retry = execute(**inputs)

        assert retry == result
        assert runtime["snapshot"]() == before_retry

        assert len(engine_calls) == 1
        assert len(signing_calls) == 1

        assert repository.get_proof_by_submission_id(
            inputs["submission_id"],
            connection=None,
        ) == stored

    print(
        "3C19 complete authoritative executor:",
        response,
        atomic_case,
        "PASS",
    )

    print("Original durable proof: PRESERVED")
    print("Genuine Midnight verification: NOT CLAIMED")


@pytest.mark.parametrize('response', ['SUPPORTS_REQUEST', 'RAISES_CONCERN'])
@pytest.mark.parametrize('session_case', ['valid', 'revoked_before_acceptance', 'revoked_retry'])
def test_3c20d3c_actual_session_bound_executor(authoritative_executor_runtime_3c19, stage_one_context, monkeypatch, response, session_case):
    atomic_case = 'success'
    import rfc8785
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from person5.services import eligibility_service as policy
    from person5.midnight.policy_verifier import NativePolicyVerifier
    from person5.models.proof import MidnightProofSubmission
    from person5.repositories import policy_repository as repository
    from app import corroboration_store as evidence_store
    service = stage_one_service
    runtime = authoritative_executor_runtime_3c19
    request, challenge, _, lifecycle, original_inputs = stage_one_context
    inputs = dict(original_inputs)
    received = inputs['received_at']
    scenario = 'valid'
    member = {'memberId': 'member_dilini', 'userId': inputs['authenticated_user_id'], 'circleId': request['circleId']}
    raw_proof = b'3c19-controlled-engine-not-genuine-proof'
    encoded_proof = base64.b64encode(raw_proof).decode('ascii')
    expected_digest = hashlib.sha256(raw_proof).hexdigest()
    proof = MidnightProofSubmission(proof=encoded_proof, circle_id=request['circleId'], action='CORROBORATE', request_id=request['requestId'], request_hash=request['requestHash'], challenge_id=challenge['challengeId'], challenge_commitment=challenge['challengeCommitment'], policy_version=request['policyVersion'], response=response)
    inputs['response'] = response
    inputs['proof'] = proof
    payload_preflight = service.build_corroboration_payload(request_context=request, challenge_context=challenge, corroborator_member_id=member['memberId'], device_id=inputs['authenticated_device_id'], response=response, signed_at=service.format_timestamp(received))
    assert payload_preflight['challengeId'] == challenge['challengeId']
    assert payload_preflight['challengeId'] == proof.challenge_id
    assert payload_preflight['response'] == response
    assert payload_preflight['decision'] == 'CORROBORATED'
    assert len(payload_preflight) == 14
    print('Actual signed-payload builder preflight: PASS')
    credential = {'credentialId': 'credential_3c11_controlled', 'memberId': member['memberId'], 'credentialCommitment': 'c' * 64, 'commitmentVersion': 1, 'credentialVersion': 2, 'status': 'ACTIVE'}
    if scenario == 'inactive':
        credential['status'] = 'REVOKED'
    if scenario == 'unsupported_version':
        credential['commitmentVersion'] = 99
    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(self, member_id, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert member_id == member['memberId']
            credential_calls.append(('lookup', connection))
            if scenario == 'missing':
                return None
            return dict(credential)

        def is_credential_valid_at(self, credential_id, checked_at, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert credential_id == credential['credentialId']
            assert checked_at == received
            assert credential_calls[-1][0] == 'lookup'
            assert credential_calls[-1][1] is connection
            credential_calls.append(('validity', connection))
            return scenario != 'invalid'
    expected_context = {'circleId': request['circleId'], 'requestId': request['requestId'], 'requestHash': request['requestHash'], 'requesterId': request['requesterId'], 'expectedSenderId': request['expectedSenderId'], 'corroboratorId': member['memberId'], 'deviceId': inputs['authenticated_device_id'], 'action': 'CORROBORATE', 'decision': 'CORROBORATED', 'response': response, 'challengeId': challenge['challengeId'], 'challengeCommitment': challenge['challengeCommitment'], 'policyVersion': request['policyVersion'], 'expiresAt': challenge['expiresAt'], 'credentialId': credential['credentialId'], 'commitmentVersion': 1, 'credentialVersion': 2}
    controlled_reference = 'proof_3c11_controlled_' + response.lower()

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(self, *, context, commitment, proof):
            assert scenario == 'valid'
            assert context == expected_context
            assert commitment == credential['credentialCommitment']
            assert proof == encoded_proof
            engine_calls.append((dict(context), commitment, proof))
            return controlled_reference
    deps = policy.get_dependencies()
    native = NativePolicyVerifier(engine=ControlledEngine(), now=lambda: received, credential_registry=ControlledRegistry())
    monkeypatch.setattr(deps, 'verifier', native)
    assert policy.get_dependencies().verifier is native
    assert deps.allowed_verification_modes == frozenset({'REAL_MIDNIGHT'})
    monkeypatch.setattr(service.database, 'get_connection', runtime['connect'])
    monkeypatch.setattr(service.database, 'transaction', runtime['transaction'])
    monkeypatch.setattr(service, 'now', lambda: received)

    def require_connection(connection):
        assert connection is not None
        assert connection.in_transaction

    def get_request(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(request)

    def get_challenge(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(challenge)

    def availability(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_id'] == request['requestId']
        return dict(lifecycle)

    def membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_context'] == request
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        return dict(member)
    monkeypatch.setattr(service, 'get_request', get_request)
    monkeypatch.setattr(service, 'get_challenge_for_request', get_challenge)
    monkeypatch.setattr(service, 'require_corroboration_available', availability)
    monkeypatch.setattr(service, 'require_eligible_corroborator', membership)
    private_key = Ed25519PrivateKey.generate()
    signing_calls = []

    def sign_as_device(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        assert kwargs['circle_id'] == request['circleId']
        payload = kwargs['payload']
        assert payload['response'] == response
        assert payload['decision'] == 'CORROBORATED'
        signing_calls.append(dict(payload))
        return base64.b64encode(private_key.sign(rfc8785.dumps(payload))).decode('ascii')

    def get_public_key(*, device_id, connection):
        require_connection(connection)
        assert device_id == inputs['authenticated_device_id']
        return private_key.public_key()

    def historical_trust(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        return True

    def historical_membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['circle_id'] == request['circleId']
        if kwargs['user_id'] != member['userId']:
            return None
        return {**member, 'status': 'ACTIVE', 'roles': ['CORROBORATOR'], 'permissions': ['CORROBORATE_REQUEST']}
    monkeypatch.setattr(service, 'sign_as_device', sign_as_device)
    monkeypatch.setattr(service, 'get_device_public_key', get_public_key)
    monkeypatch.setattr(service, 'is_device_trusted_at', historical_trust)
    monkeypatch.setattr(service, 'get_membership_at', historical_membership)
    original_verify = service.verify_signature
    signature_checks = []

    def observe_signature(**kwargs):
        result = original_verify(**kwargs)
        signature_checks.append(result)
        return result
    monkeypatch.setattr(service, 'verify_signature', observe_signature)
    original_persist = service._persist_accepted_corroboration_stage_two
    inserted_evidence = []

    class ControlledEvidenceFailure(Exception):
        pass

    def observe_persistence(**kwargs):
        evidence = original_persist(**kwargs)
        connection = kwargs['connection']
        require_connection(connection)
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        assert record is not None
        assert record.policy_decision_id == evidence['policyDecisionId']
        assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [evidence]
        inserted_evidence.append(evidence)
        if atomic_case == 'evidence_failure':
            raise ControlledEvidenceFailure('Failure after actual policy and evidence insertion')
        return evidence
    monkeypatch.setattr(service, '_persist_accepted_corroboration_stage_two', observe_persistence)
    assert runtime['snapshot']() == runtime['initial_snapshot']
    session_state = {'active': True}
    session_checks = []
    proof_at_revocation = []

    def validate_session(**kwargs):
        connection = kwargs['connection']
        require_connection(connection)
        assert kwargs['authenticated_user_id'] == inputs['authenticated_user_id']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        session_checks.append(session_state['active'])
        return session_state['active']

    def execute(**kwargs):
        return service._execute_session_bound_authoritative_corroboration_acceptance(validate_session=validate_session, **kwargs)
    original_prepare_durable = service._prepare_durable_corroboration_proof

    def prepare_durable_then_revoke(**kwargs):
        result = original_prepare_durable(**kwargs)
        stored_before = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
        assert stored_before is not None
        proof_at_revocation.append(stored_before)
        session_state['active'] = False
        return result
    if session_case == 'revoked_before_acceptance':
        monkeypatch.setattr(service, '_prepare_durable_corroboration_proof', prepare_durable_then_revoke)
        with pytest.raises(service.CorroborationError) as refusal:
            execute(**inputs)
        assert refusal.value.code == 'UNAUTHENTICATED'
        assert session_checks == [True, False]
        assert inserted_evidence == []
        assert signing_calls == []
        assert signature_checks == []
        assert len(engine_calls) == 1
        with runtime['transaction']() as connection:
            assert repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection) is None
            assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == []
            assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        retained = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
        assert len(proof_at_revocation) == 1
        assert retained == proof_at_revocation[0]
        assert retained.proof == encoded_proof
        assert retained.proof_digest == expected_digest
        assert retained.received_at == received
        assert retained.context_binding.response == response
        assert repository.get_proof_by_ref(retained.proof_ref, connection=None) == retained
        print('3C20D.3C revoked after durable proof:', response, 'PASS')
        return
    if atomic_case == 'evidence_failure':
        with pytest.raises(ControlledEvidenceFailure, match='after actual policy and evidence insertion'):
            execute(**inputs)
        result = None
    else:
        result = execute(**inputs)
        runtime['atomic_outcome']['committed'] = True
        assert set(result) == {'success', 'submissionId', 'requestId', 'decision', 'response', 'evidence'}
        assert result['success'] is True
        assert result['submissionId'] == inputs['submission_id']
        assert result['requestId'] == request['requestId']
        assert result['decision'] == 'CORROBORATED'
        assert result['response'] == response
        evidence = result['evidence']
        assert set(evidence) == {'signedPayload', 'signature', 'verified', 'eligible', 'receivedAt', 'acceptedAt', 'policyDecisionId'}
        assert evidence['verified'] is True
        assert evidence['eligible'] is True
        assert evidence == inserted_evidence[0]
        private_key.public_key().verify(base64.b64decode(evidence['signature'], validate=True), rfc8785.dumps(evidence['signedPayload']))
    assert len(inserted_evidence) == 1
    assert len(signing_calls) == 1
    assert signature_checks == [True]
    assert len(engine_calls) == 1
    with runtime['transaction']() as connection:
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        rows = evidence_store.get_verified_corroborations(request['requestId'], connection=connection)
        assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        if atomic_case == 'success':
            assert record is not None
            assert rows == [result['evidence']]
            assert record.response == response
            assert record.received_at == received
            assert record.accepted_at == received
        else:
            assert record is None
            assert rows == []
    stored = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
    assert stored is not None
    assert stored.proof == encoded_proof
    assert stored.proof_digest == expected_digest
    assert stored.received_at == received
    assert stored.context_binding.response == response
    assert repository.get_proof_by_ref(stored.proof_ref, connection=None) == stored
    if atomic_case == 'success':
        assert record.proof_ref == stored.proof_ref
        assert record.proof_digest == stored.proof_digest
        before_retry = runtime['snapshot']()

        def forbidden(*args, **kwargs):
            raise AssertionError('Historical retry attempted new acceptance')
        monkeypatch.setattr(service, '_prepare_corroboration_stage_one', forbidden)
        monkeypatch.setattr(service, 'sign_as_device', forbidden)
        monkeypatch.setattr(service, 'require_eligible_corroborator', forbidden)
        retry = execute(**inputs)
        assert retry == result
        assert runtime['snapshot']() == before_retry
        assert len(engine_calls) == 1
        assert len(signing_calls) == 1
        assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) == stored
        assert session_checks == [True, True, True]
        if session_case == 'revoked_retry':
            session_state['active'] = False
            with pytest.raises(service.CorroborationError) as refusal:
                execute(**inputs)
            assert refusal.value.code == 'UNAUTHENTICATED'
            assert session_checks == [True, True, True, False]
            assert runtime['snapshot']() == before_retry
            assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) == stored
            assert len(engine_calls) == 1
            assert len(signing_calls) == 1
            with runtime['transaction']() as connection:
                retained_decision = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
                assert retained_decision == record
                assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [result['evidence']]
        print('3C20D.3C session-bound authoritative executor:', response, session_case, 'PASS')
    print('3C19 complete authoritative executor:', response, atomic_case, 'PASS')
    print('Original durable proof: PRESERVED')
    print('Genuine Midnight verification: NOT CLAIMED')


@pytest.mark.parametrize('response', ['SUPPORTS_REQUEST', 'RAISES_CONCERN'])
@pytest.mark.parametrize('reconciliation_case', ['lost_response', 'changed_payload', 'revoked_session'])
def test_3c20e3_actual_accepted_reconciliation(authoritative_executor_runtime_3c19, stage_one_context, monkeypatch, response, reconciliation_case):
    atomic_case = 'success'
    import rfc8785
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from person5.services import eligibility_service as policy
    from person5.midnight.policy_verifier import NativePolicyVerifier
    from person5.models.proof import MidnightProofSubmission
    from person5.repositories import policy_repository as repository
    from app import corroboration_store as evidence_store
    service = stage_one_service
    runtime = authoritative_executor_runtime_3c19
    request, challenge, _, lifecycle, original_inputs = stage_one_context
    inputs = dict(original_inputs)
    received = inputs['received_at']
    scenario = 'valid'
    member = {'memberId': 'member_dilini', 'userId': inputs['authenticated_user_id'], 'circleId': request['circleId']}
    raw_proof = b'3c19-controlled-engine-not-genuine-proof'
    encoded_proof = base64.b64encode(raw_proof).decode('ascii')
    expected_digest = hashlib.sha256(raw_proof).hexdigest()
    proof = MidnightProofSubmission(proof=encoded_proof, circle_id=request['circleId'], action='CORROBORATE', request_id=request['requestId'], request_hash=request['requestHash'], challenge_id=challenge['challengeId'], challenge_commitment=challenge['challengeCommitment'], policy_version=request['policyVersion'], response=response)
    inputs['response'] = response
    inputs['proof'] = proof
    payload_preflight = service.build_corroboration_payload(request_context=request, challenge_context=challenge, corroborator_member_id=member['memberId'], device_id=inputs['authenticated_device_id'], response=response, signed_at=service.format_timestamp(received))
    assert payload_preflight['challengeId'] == challenge['challengeId']
    assert payload_preflight['challengeId'] == proof.challenge_id
    assert payload_preflight['response'] == response
    assert payload_preflight['decision'] == 'CORROBORATED'
    assert len(payload_preflight) == 14
    print('Actual signed-payload builder preflight: PASS')
    credential = {'credentialId': 'credential_3c11_controlled', 'memberId': member['memberId'], 'credentialCommitment': 'c' * 64, 'commitmentVersion': 1, 'credentialVersion': 2, 'status': 'ACTIVE'}
    if scenario == 'inactive':
        credential['status'] = 'REVOKED'
    if scenario == 'unsupported_version':
        credential['commitmentVersion'] = 99
    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(self, member_id, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert member_id == member['memberId']
            credential_calls.append(('lookup', connection))
            if scenario == 'missing':
                return None
            return dict(credential)

        def is_credential_valid_at(self, credential_id, checked_at, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert credential_id == credential['credentialId']
            assert checked_at == received
            assert credential_calls[-1][0] == 'lookup'
            assert credential_calls[-1][1] is connection
            credential_calls.append(('validity', connection))
            return scenario != 'invalid'
    expected_context = {'circleId': request['circleId'], 'requestId': request['requestId'], 'requestHash': request['requestHash'], 'requesterId': request['requesterId'], 'expectedSenderId': request['expectedSenderId'], 'corroboratorId': member['memberId'], 'deviceId': inputs['authenticated_device_id'], 'action': 'CORROBORATE', 'decision': 'CORROBORATED', 'response': response, 'challengeId': challenge['challengeId'], 'challengeCommitment': challenge['challengeCommitment'], 'policyVersion': request['policyVersion'], 'expiresAt': challenge['expiresAt'], 'credentialId': credential['credentialId'], 'commitmentVersion': 1, 'credentialVersion': 2}
    controlled_reference = 'proof_3c11_controlled_' + response.lower()

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(self, *, context, commitment, proof):
            assert scenario == 'valid'
            assert context == expected_context
            assert commitment == credential['credentialCommitment']
            assert proof == encoded_proof
            engine_calls.append((dict(context), commitment, proof))
            return controlled_reference
    deps = policy.get_dependencies()
    native = NativePolicyVerifier(engine=ControlledEngine(), now=lambda: received, credential_registry=ControlledRegistry())
    monkeypatch.setattr(deps, 'verifier', native)
    assert policy.get_dependencies().verifier is native
    assert deps.allowed_verification_modes == frozenset({'REAL_MIDNIGHT'})
    monkeypatch.setattr(service.database, 'get_connection', runtime['connect'])
    monkeypatch.setattr(service.database, 'transaction', runtime['transaction'])
    monkeypatch.setattr(service, 'now', lambda: received)

    def require_connection(connection):
        assert connection is not None
        assert connection.in_transaction

    def get_request(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(request)

    def get_challenge(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(challenge)

    def availability(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_id'] == request['requestId']
        return dict(lifecycle)

    def membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_context'] == request
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        return dict(member)
    monkeypatch.setattr(service, 'get_request', get_request)
    monkeypatch.setattr(service, 'get_challenge_for_request', get_challenge)
    monkeypatch.setattr(service, 'require_corroboration_available', availability)
    monkeypatch.setattr(service, 'require_eligible_corroborator', membership)
    private_key = Ed25519PrivateKey.generate()
    signing_calls = []

    def sign_as_device(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        assert kwargs['circle_id'] == request['circleId']
        payload = kwargs['payload']
        assert payload['response'] == response
        assert payload['decision'] == 'CORROBORATED'
        signing_calls.append(dict(payload))
        return base64.b64encode(private_key.sign(rfc8785.dumps(payload))).decode('ascii')

    def get_public_key(*, device_id, connection):
        require_connection(connection)
        assert device_id == inputs['authenticated_device_id']
        return private_key.public_key()

    def historical_trust(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        return True

    def historical_membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['circle_id'] == request['circleId']
        if kwargs['user_id'] != member['userId']:
            return None
        return {**member, 'status': 'ACTIVE', 'roles': ['CORROBORATOR'], 'permissions': ['CORROBORATE_REQUEST']}
    monkeypatch.setattr(service, 'sign_as_device', sign_as_device)
    monkeypatch.setattr(service, 'get_device_public_key', get_public_key)
    monkeypatch.setattr(service, 'is_device_trusted_at', historical_trust)
    monkeypatch.setattr(service, 'get_membership_at', historical_membership)
    original_verify = service.verify_signature
    signature_checks = []

    def observe_signature(**kwargs):
        result = original_verify(**kwargs)
        signature_checks.append(result)
        return result
    monkeypatch.setattr(service, 'verify_signature', observe_signature)
    original_persist = service._persist_accepted_corroboration_stage_two
    inserted_evidence = []

    class ControlledEvidenceFailure(Exception):
        pass

    def observe_persistence(**kwargs):
        evidence = original_persist(**kwargs)
        connection = kwargs['connection']
        require_connection(connection)
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        assert record is not None
        assert record.policy_decision_id == evidence['policyDecisionId']
        assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [evidence]
        inserted_evidence.append(evidence)
        if atomic_case == 'evidence_failure':
            raise ControlledEvidenceFailure('Failure after actual policy and evidence insertion')
        return evidence
    monkeypatch.setattr(service, '_persist_accepted_corroboration_stage_two', observe_persistence)
    assert runtime['snapshot']() == runtime['initial_snapshot']
    from dataclasses import replace
    from datetime import timedelta
    from uuid import uuid4
    from app import corroboration_idempotency as idem
    from app import corroboration_idempotent_acceptance as orchestration
    session_state = {'active': True}
    session_checks = []
    idempotency_key = 'controlled-reconciliation-0001'
    with runtime['transaction']() as connection:
        idem.initialize_idempotency_table(connection=connection)

    def validate_session(**kwargs):
        assert kwargs['connection'].in_transaction
        assert kwargs['authenticated_user_id'] == inputs['authenticated_user_id']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        session_checks.append(session_state['active'])
        return session_state['active']

    def execute(**kwargs):
        return orchestration.execute_idempotent_corroboration(validate_session=validate_session, idempotency_key=idempotency_key, **kwargs)

    def reservation_rows():
        with runtime['transaction']() as connection:
            rows = connection.execute('\n            SELECT\n                submission_id,\n                received_at,\n                submission_digest\n            FROM corroboration_submission_identities\n            ').fetchall()
            return [tuple(row) for row in rows]
    if atomic_case == 'evidence_failure':
        with pytest.raises(ControlledEvidenceFailure, match='after actual policy and evidence insertion'):
            execute(**inputs)
        result = None
    else:
        result = execute(**inputs)
        runtime['atomic_outcome']['committed'] = True
        assert set(result) == {'success', 'submissionId', 'requestId', 'decision', 'response', 'evidence'}
        assert result['success'] is True
        assert result['submissionId'] == inputs['submission_id']
        assert result['requestId'] == request['requestId']
        assert result['decision'] == 'CORROBORATED'
        assert result['response'] == response
        evidence = result['evidence']
        assert set(evidence) == {'signedPayload', 'signature', 'verified', 'eligible', 'receivedAt', 'acceptedAt', 'policyDecisionId'}
        assert evidence['verified'] is True
        assert evidence['eligible'] is True
        assert evidence == inserted_evidence[0]
        private_key.public_key().verify(base64.b64decode(evidence['signature'], validate=True), rfc8785.dumps(evidence['signedPayload']))
    assert len(inserted_evidence) == 1
    assert len(signing_calls) == 1
    assert signature_checks == [True]
    assert len(engine_calls) == 1
    with runtime['transaction']() as connection:
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        rows = evidence_store.get_verified_corroborations(request['requestId'], connection=connection)
        assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        if atomic_case == 'success':
            assert record is not None
            assert rows == [result['evidence']]
            assert record.response == response
            assert record.received_at == received
            assert record.accepted_at == received
        else:
            assert record is None
            assert rows == []
    stored = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
    assert stored is not None
    assert stored.proof == encoded_proof
    assert stored.proof_digest == expected_digest
    assert stored.received_at == received
    assert stored.context_binding.response == response
    assert repository.get_proof_by_ref(stored.proof_ref, connection=None) == stored
    if atomic_case == 'success':
        assert record.proof_ref == stored.proof_ref
        assert record.proof_digest == stored.proof_digest
        before_retry = runtime['snapshot']()

        def forbidden(*args, **kwargs):
            raise AssertionError('Historical retry attempted new acceptance')
        monkeypatch.setattr(service, '_prepare_corroboration_stage_one', forbidden)
        monkeypatch.setattr(service, 'sign_as_device', forbidden)
        monkeypatch.setattr(service, 'require_eligible_corroborator', forbidden)
        original_reservations = reservation_rows()
        assert len(original_reservations) == 1
        assert original_reservations[0][0] == inputs['submission_id']
        assert original_reservations[0][1] == service.format_timestamp(received)
        assert len(original_reservations[0][2]) == 64
        new_inputs = {**inputs, 'submission_id': 'sub_' + str(uuid4()), 'received_at': received + timedelta(seconds=10)}
        assert new_inputs['submission_id'] != inputs['submission_id']
        assert new_inputs['received_at'] != received
        if reconciliation_case == 'changed_payload':
            changed_inputs = {**new_inputs, 'proof': replace(proof, proof='ZGVm')}
            with pytest.raises(idem.IdempotencyConflict):
                execute(**changed_inputs)
            assert reservation_rows() == original_reservations
            assert runtime['snapshot']() == before_retry
            assert len(engine_calls) == 1
            assert len(signing_calls) == 1
        elif reconciliation_case == 'revoked_session':
            session_state['active'] = False
            with pytest.raises(service.CorroborationError) as refusal:
                execute(**new_inputs)
            assert refusal.value.code == 'UNAUTHENTICATED'
            assert session_checks[-1] is False
            assert reservation_rows() == original_reservations
            assert runtime['snapshot']() == before_retry
            assert len(engine_calls) == 1
            assert len(signing_calls) == 1
            session_state['active'] = True
        retry = execute(**new_inputs)
        assert retry['submissionId'] == inputs['submission_id']
        assert retry['submissionId'] != new_inputs['submission_id']
        assert reservation_rows() == original_reservations
        assert len(inserted_evidence) == 1
        assert repository.get_proof_by_submission_id(new_inputs['submission_id'], connection=None) is None
        with runtime['transaction']() as connection:
            assert repository.get_accepted_policy_decision_by_submission_id(new_inputs['submission_id'], connection=connection) is None
            assert repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection) == record
            assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [result['evidence']]
            assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        print('3C20E.3 reconciliation:', response, reconciliation_case, 'PASS')
        assert retry == result
        assert runtime['snapshot']() == before_retry
        assert len(engine_calls) == 1
        assert len(signing_calls) == 1
        assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) == stored
    print('3C19 complete authoritative executor:', response, atomic_case, 'PASS')
    print('Original durable proof: PRESERVED')
    print('Genuine Midnight verification: NOT CLAIMED')


@pytest.mark.parametrize('response', ['SUPPORTS_REQUEST', 'RAISES_CONCERN'])
@pytest.mark.parametrize('reconciliation_case', ['lost_response'])
def test_3c20f_interrupted_reservation_recovery(authoritative_executor_runtime_3c19, stage_one_context, monkeypatch, response, reconciliation_case):
    atomic_case = 'success'
    import rfc8785
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from person5.services import eligibility_service as policy
    from person5.midnight.policy_verifier import NativePolicyVerifier
    from person5.models.proof import MidnightProofSubmission
    from person5.repositories import policy_repository as repository
    from app import corroboration_store as evidence_store
    service = stage_one_service
    runtime = authoritative_executor_runtime_3c19
    request, challenge, _, lifecycle, original_inputs = stage_one_context
    inputs = dict(original_inputs)
    received = inputs['received_at']
    scenario = 'valid'
    member = {'memberId': 'member_dilini', 'userId': inputs['authenticated_user_id'], 'circleId': request['circleId']}
    raw_proof = b'3c19-controlled-engine-not-genuine-proof'
    encoded_proof = base64.b64encode(raw_proof).decode('ascii')
    expected_digest = hashlib.sha256(raw_proof).hexdigest()
    proof = MidnightProofSubmission(proof=encoded_proof, circle_id=request['circleId'], action='CORROBORATE', request_id=request['requestId'], request_hash=request['requestHash'], challenge_id=challenge['challengeId'], challenge_commitment=challenge['challengeCommitment'], policy_version=request['policyVersion'], response=response)
    inputs['response'] = response
    inputs['proof'] = proof
    payload_preflight = service.build_corroboration_payload(request_context=request, challenge_context=challenge, corroborator_member_id=member['memberId'], device_id=inputs['authenticated_device_id'], response=response, signed_at=service.format_timestamp(received))
    assert payload_preflight['challengeId'] == challenge['challengeId']
    assert payload_preflight['challengeId'] == proof.challenge_id
    assert payload_preflight['response'] == response
    assert payload_preflight['decision'] == 'CORROBORATED'
    assert len(payload_preflight) == 14
    print('Actual signed-payload builder preflight: PASS')
    credential = {'credentialId': 'credential_3c11_controlled', 'memberId': member['memberId'], 'credentialCommitment': 'c' * 64, 'commitmentVersion': 1, 'credentialVersion': 2, 'status': 'ACTIVE'}
    if scenario == 'inactive':
        credential['status'] = 'REVOKED'
    if scenario == 'unsupported_version':
        credential['commitmentVersion'] = 99
    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(self, member_id, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert member_id == member['memberId']
            credential_calls.append(('lookup', connection))
            if scenario == 'missing':
                return None
            return dict(credential)

        def is_credential_valid_at(self, credential_id, checked_at, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert credential_id == credential['credentialId']
            assert checked_at == received
            assert credential_calls[-1][0] == 'lookup'
            assert credential_calls[-1][1] is connection
            credential_calls.append(('validity', connection))
            return scenario != 'invalid'
    expected_context = {'circleId': request['circleId'], 'requestId': request['requestId'], 'requestHash': request['requestHash'], 'requesterId': request['requesterId'], 'expectedSenderId': request['expectedSenderId'], 'corroboratorId': member['memberId'], 'deviceId': inputs['authenticated_device_id'], 'action': 'CORROBORATE', 'decision': 'CORROBORATED', 'response': response, 'challengeId': challenge['challengeId'], 'challengeCommitment': challenge['challengeCommitment'], 'policyVersion': request['policyVersion'], 'expiresAt': challenge['expiresAt'], 'credentialId': credential['credentialId'], 'commitmentVersion': 1, 'credentialVersion': 2}
    controlled_reference = 'proof_3c11_controlled_' + response.lower()

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(self, *, context, commitment, proof):
            assert scenario == 'valid'
            assert context == expected_context
            assert commitment == credential['credentialCommitment']
            assert proof == encoded_proof
            engine_calls.append((dict(context), commitment, proof))
            return controlled_reference
    deps = policy.get_dependencies()
    native = NativePolicyVerifier(engine=ControlledEngine(), now=lambda: received, credential_registry=ControlledRegistry())
    monkeypatch.setattr(deps, 'verifier', native)
    assert policy.get_dependencies().verifier is native
    assert deps.allowed_verification_modes == frozenset({'REAL_MIDNIGHT'})
    monkeypatch.setattr(service.database, 'get_connection', runtime['connect'])
    monkeypatch.setattr(service.database, 'transaction', runtime['transaction'])
    monkeypatch.setattr(service, 'now', lambda: received)

    def require_connection(connection):
        assert connection is not None
        assert connection.in_transaction

    def get_request(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(request)

    def get_challenge(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(challenge)

    def availability(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_id'] == request['requestId']
        return dict(lifecycle)

    def membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_context'] == request
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        return dict(member)
    monkeypatch.setattr(service, 'get_request', get_request)
    monkeypatch.setattr(service, 'get_challenge_for_request', get_challenge)
    monkeypatch.setattr(service, 'require_corroboration_available', availability)
    monkeypatch.setattr(service, 'require_eligible_corroborator', membership)
    private_key = Ed25519PrivateKey.generate()
    signing_calls = []

    def sign_as_device(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        assert kwargs['circle_id'] == request['circleId']
        payload = kwargs['payload']
        assert payload['response'] == response
        assert payload['decision'] == 'CORROBORATED'
        signing_calls.append(dict(payload))
        return base64.b64encode(private_key.sign(rfc8785.dumps(payload))).decode('ascii')

    def get_public_key(*, device_id, connection):
        require_connection(connection)
        assert device_id == inputs['authenticated_device_id']
        return private_key.public_key()

    def historical_trust(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        return True

    def historical_membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['circle_id'] == request['circleId']
        if kwargs['user_id'] != member['userId']:
            return None
        return {**member, 'status': 'ACTIVE', 'roles': ['CORROBORATOR'], 'permissions': ['CORROBORATE_REQUEST']}
    monkeypatch.setattr(service, 'sign_as_device', sign_as_device)
    monkeypatch.setattr(service, 'get_device_public_key', get_public_key)
    monkeypatch.setattr(service, 'is_device_trusted_at', historical_trust)
    monkeypatch.setattr(service, 'get_membership_at', historical_membership)
    original_verify = service.verify_signature
    signature_checks = []

    def observe_signature(**kwargs):
        result = original_verify(**kwargs)
        signature_checks.append(result)
        return result
    monkeypatch.setattr(service, 'verify_signature', observe_signature)
    original_persist = service._persist_accepted_corroboration_stage_two
    inserted_evidence = []

    class ControlledEvidenceFailure(Exception):
        pass

    def observe_persistence(**kwargs):
        evidence = original_persist(**kwargs)
        connection = kwargs['connection']
        require_connection(connection)
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        assert record is not None
        assert record.policy_decision_id == evidence['policyDecisionId']
        assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [evidence]
        inserted_evidence.append(evidence)
        if atomic_case == 'evidence_failure':
            raise ControlledEvidenceFailure('Failure after actual policy and evidence insertion')
        return evidence
    monkeypatch.setattr(service, '_persist_accepted_corroboration_stage_two', observe_persistence)
    assert runtime['snapshot']() == runtime['initial_snapshot']
    from dataclasses import replace
    from datetime import timedelta
    from uuid import uuid4
    from app import corroboration_idempotency as idem
    from app import corroboration_idempotent_acceptance as orchestration
    session_state = {'active': True}
    session_checks = []
    idempotency_key = 'controlled-reconciliation-0001'
    with runtime['transaction']() as connection:
        idem.initialize_idempotency_table(connection=connection)

    def validate_session(**kwargs):
        assert kwargs['connection'].in_transaction
        assert kwargs['authenticated_user_id'] == inputs['authenticated_user_id']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        session_checks.append(session_state['active'])
        return session_state['active']

    def execute(**kwargs):
        return orchestration.execute_idempotent_corroboration(validate_session=validate_session, idempotency_key=idempotency_key, **kwargs)

    def reservation_rows():
        with runtime['transaction']() as connection:
            rows = connection.execute('\n            SELECT\n                submission_id,\n                received_at,\n                submission_digest\n            FROM corroboration_submission_identities\n            ').fetchall()
            return [tuple(row) for row in rows]

    class ControlledExecutionInterruption(RuntimeError):
        pass
    before_interruption = runtime['snapshot']()
    authoritative_executor = service._execute_session_bound_authoritative_corroboration_acceptance
    interrupted_calls = []

    def interrupt_before_execution(**kwargs):
        interrupted_calls.append(dict(kwargs))
        assert kwargs['submission_id'] == inputs['submission_id']
        assert kwargs['received_at'] == received
        rows = reservation_rows()
        assert len(rows) == 1
        assert rows[0][0] == inputs['submission_id']
        assert rows[0][1] == service.format_timestamp(received)
        raise ControlledExecutionInterruption('Controlled interruption after reservation commit')
    with monkeypatch.context() as interruption:
        interruption.setattr(service, '_execute_session_bound_authoritative_corroboration_acceptance', interrupt_before_execution)
        with pytest.raises(ControlledExecutionInterruption, match='after reservation commit'):
            execute(**inputs)
    assert len(interrupted_calls) == 1
    assert service._execute_session_bound_authoritative_corroboration_acceptance is authoritative_executor
    original_reservation = reservation_rows()
    assert len(original_reservation) == 1
    assert engine_calls == []
    assert signing_calls == []
    assert inserted_evidence == []
    assert runtime['snapshot']() == before_interruption
    assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) is None
    with runtime['transaction']() as connection:
        assert repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection) is None
        assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == []
    recovery_candidate_id = 'sub_' + str(uuid4())
    recovery_candidate_time = received + timedelta(seconds=10)
    assert recovery_candidate_id != inputs['submission_id']
    original_execute = execute
    recovery_attempts = []

    def execute(**kwargs):
        if not recovery_attempts:
            recovery_attempts.append(True)
            result = original_execute(**{**kwargs, 'submission_id': recovery_candidate_id, 'received_at': recovery_candidate_time})
            assert result['submissionId'] == inputs['submission_id']
            assert reservation_rows() == original_reservation
            assert repository.get_proof_by_submission_id(recovery_candidate_id, connection=None) is None
            return result
        return original_execute(**kwargs)
    if atomic_case == 'evidence_failure':
        with pytest.raises(ControlledEvidenceFailure, match='after actual policy and evidence insertion'):
            execute(**inputs)
        result = None
    else:
        result = execute(**inputs)
        runtime['atomic_outcome']['committed'] = True
        assert set(result) == {'success', 'submissionId', 'requestId', 'decision', 'response', 'evidence'}
        assert result['success'] is True
        assert result['submissionId'] == inputs['submission_id']
        assert result['requestId'] == request['requestId']
        assert result['decision'] == 'CORROBORATED'
        assert result['response'] == response
        evidence = result['evidence']
        assert set(evidence) == {'signedPayload', 'signature', 'verified', 'eligible', 'receivedAt', 'acceptedAt', 'policyDecisionId'}
        assert evidence['verified'] is True
        assert evidence['eligible'] is True
        assert evidence == inserted_evidence[0]
        private_key.public_key().verify(base64.b64decode(evidence['signature'], validate=True), rfc8785.dumps(evidence['signedPayload']))
    assert len(inserted_evidence) == 1
    assert len(signing_calls) == 1
    assert signature_checks == [True]
    assert len(engine_calls) == 1
    with runtime['transaction']() as connection:
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        rows = evidence_store.get_verified_corroborations(request['requestId'], connection=connection)
        assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        if atomic_case == 'success':
            assert record is not None
            assert rows == [result['evidence']]
            assert record.response == response
            assert record.received_at == received
            assert record.accepted_at == received
        else:
            assert record is None
            assert rows == []
    stored = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
    assert stored is not None
    assert stored.proof == encoded_proof
    assert stored.proof_digest == expected_digest
    assert stored.received_at == received
    assert stored.context_binding.response == response
    assert repository.get_proof_by_ref(stored.proof_ref, connection=None) == stored
    if atomic_case == 'success':
        assert record.proof_ref == stored.proof_ref
        assert record.proof_digest == stored.proof_digest
        before_retry = runtime['snapshot']()

        def forbidden(*args, **kwargs):
            raise AssertionError('Historical retry attempted new acceptance')
        monkeypatch.setattr(service, '_prepare_corroboration_stage_one', forbidden)
        monkeypatch.setattr(service, 'sign_as_device', forbidden)
        monkeypatch.setattr(service, 'require_eligible_corroborator', forbidden)
        original_reservations = reservation_rows()
        assert len(original_reservations) == 1
        assert original_reservations[0][0] == inputs['submission_id']
        assert original_reservations[0][1] == service.format_timestamp(received)
        assert len(original_reservations[0][2]) == 64
        new_inputs = {**inputs, 'submission_id': 'sub_' + str(uuid4()), 'received_at': received + timedelta(seconds=10)}
        assert new_inputs['submission_id'] != inputs['submission_id']
        assert new_inputs['received_at'] != received
        if reconciliation_case == 'changed_payload':
            changed_inputs = {**new_inputs, 'proof': replace(proof, proof='ZGVm')}
            with pytest.raises(idem.IdempotencyConflict):
                execute(**changed_inputs)
            assert reservation_rows() == original_reservations
            assert runtime['snapshot']() == before_retry
            assert len(engine_calls) == 1
            assert len(signing_calls) == 1
        elif reconciliation_case == 'revoked_session':
            session_state['active'] = False
            with pytest.raises(service.CorroborationError) as refusal:
                execute(**new_inputs)
            assert refusal.value.code == 'UNAUTHENTICATED'
            assert session_checks[-1] is False
            assert reservation_rows() == original_reservations
            assert runtime['snapshot']() == before_retry
            assert len(engine_calls) == 1
            assert len(signing_calls) == 1
            session_state['active'] = True
        retry = execute(**new_inputs)
        assert retry['submissionId'] == inputs['submission_id']
        assert retry['submissionId'] != new_inputs['submission_id']
        assert reservation_rows() == original_reservations
        assert len(inserted_evidence) == 1
        assert repository.get_proof_by_submission_id(new_inputs['submission_id'], connection=None) is None
        with runtime['transaction']() as connection:
            assert repository.get_accepted_policy_decision_by_submission_id(new_inputs['submission_id'], connection=connection) is None
            assert repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection) == record
            assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [result['evidence']]
            assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        print('3C20E.3 reconciliation:', response, reconciliation_case, 'PASS')
        assert retry == result
        assert runtime['snapshot']() == before_retry
        assert len(engine_calls) == 1
        assert len(signing_calls) == 1
        assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) == stored
    print('3C19 complete authoritative executor:', response, atomic_case, 'PASS')
    print('Original durable proof: PRESERVED')
    print('Genuine Midnight verification: NOT CLAIMED')
    assert recovery_attempts == [True]
    assert reservation_rows() == original_reservation
    assert len(engine_calls) == 1
    assert len(signing_calls) == 1
    assert len(inserted_evidence) == 1
    assert repository.get_proof_by_submission_id(recovery_candidate_id, connection=None) is None
    with runtime['transaction']() as connection:
        assert repository.get_accepted_policy_decision_by_submission_id(recovery_candidate_id, connection=connection) is None
    print('3C20F interrupted reservation recovery:', response, 'PASS')


@pytest.mark.parametrize('response', ['SUPPORTS_REQUEST', 'RAISES_CONCERN'])
@pytest.mark.parametrize('reconciliation_case', ['lost_response'])
def test_3c22a2_interleaved_acceptance(authoritative_executor_runtime_3c19, stage_one_context, monkeypatch, response, reconciliation_case):
    atomic_case = 'success'
    import rfc8785
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from person5.services import eligibility_service as policy
    from person5.midnight.policy_verifier import NativePolicyVerifier
    from person5.models.proof import MidnightProofSubmission
    from person5.repositories import policy_repository as repository
    from app import corroboration_store as evidence_store
    service = stage_one_service
    runtime = authoritative_executor_runtime_3c19
    request, challenge, _, lifecycle, original_inputs = stage_one_context
    inputs = dict(original_inputs)
    received = inputs['received_at']
    scenario = 'valid'
    member = {'memberId': 'member_dilini', 'userId': inputs['authenticated_user_id'], 'circleId': request['circleId']}
    raw_proof = b'3c19-controlled-engine-not-genuine-proof'
    encoded_proof = base64.b64encode(raw_proof).decode('ascii')
    expected_digest = hashlib.sha256(raw_proof).hexdigest()
    proof = MidnightProofSubmission(proof=encoded_proof, circle_id=request['circleId'], action='CORROBORATE', request_id=request['requestId'], request_hash=request['requestHash'], challenge_id=challenge['challengeId'], challenge_commitment=challenge['challengeCommitment'], policy_version=request['policyVersion'], response=response)
    inputs['response'] = response
    inputs['proof'] = proof
    payload_preflight = service.build_corroboration_payload(request_context=request, challenge_context=challenge, corroborator_member_id=member['memberId'], device_id=inputs['authenticated_device_id'], response=response, signed_at=service.format_timestamp(received))
    assert payload_preflight['challengeId'] == challenge['challengeId']
    assert payload_preflight['challengeId'] == proof.challenge_id
    assert payload_preflight['response'] == response
    assert payload_preflight['decision'] == 'CORROBORATED'
    assert len(payload_preflight) == 14
    print('Actual signed-payload builder preflight: PASS')
    credential = {'credentialId': 'credential_3c11_controlled', 'memberId': member['memberId'], 'credentialCommitment': 'c' * 64, 'commitmentVersion': 1, 'credentialVersion': 2, 'status': 'ACTIVE'}
    if scenario == 'inactive':
        credential['status'] = 'REVOKED'
    if scenario == 'unsupported_version':
        credential['commitmentVersion'] = 99
    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(self, member_id, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert member_id == member['memberId']
            credential_calls.append(('lookup', connection))
            if scenario == 'missing':
                return None
            return dict(credential)

        def is_credential_valid_at(self, credential_id, checked_at, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert credential_id == credential['credentialId']
            assert checked_at == received
            assert credential_calls[-1][0] == 'lookup'
            assert credential_calls[-1][1] is connection
            credential_calls.append(('validity', connection))
            return scenario != 'invalid'
    expected_context = {'circleId': request['circleId'], 'requestId': request['requestId'], 'requestHash': request['requestHash'], 'requesterId': request['requesterId'], 'expectedSenderId': request['expectedSenderId'], 'corroboratorId': member['memberId'], 'deviceId': inputs['authenticated_device_id'], 'action': 'CORROBORATE', 'decision': 'CORROBORATED', 'response': response, 'challengeId': challenge['challengeId'], 'challengeCommitment': challenge['challengeCommitment'], 'policyVersion': request['policyVersion'], 'expiresAt': challenge['expiresAt'], 'credentialId': credential['credentialId'], 'commitmentVersion': 1, 'credentialVersion': 2}
    controlled_reference = 'proof_3c11_controlled_' + response.lower()

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(self, *, context, commitment, proof):
            assert scenario == 'valid'
            assert context == expected_context
            assert commitment == credential['credentialCommitment']
            assert proof == encoded_proof
            engine_calls.append((dict(context), commitment, proof))
            return controlled_reference
    deps = policy.get_dependencies()
    native = NativePolicyVerifier(engine=ControlledEngine(), now=lambda: received, credential_registry=ControlledRegistry())
    monkeypatch.setattr(deps, 'verifier', native)
    assert policy.get_dependencies().verifier is native
    assert deps.allowed_verification_modes == frozenset({'REAL_MIDNIGHT'})
    monkeypatch.setattr(service.database, 'get_connection', runtime['connect'])
    monkeypatch.setattr(service.database, 'transaction', runtime['transaction'])
    monkeypatch.setattr(service, 'now', lambda: received)

    def require_connection(connection):
        assert connection is not None
        assert connection.in_transaction

    def get_request(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(request)

    def get_challenge(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(challenge)

    def availability(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_id'] == request['requestId']
        return dict(lifecycle)

    def membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_context'] == request
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        return dict(member)
    monkeypatch.setattr(service, 'get_request', get_request)
    monkeypatch.setattr(service, 'get_challenge_for_request', get_challenge)
    monkeypatch.setattr(service, 'require_corroboration_available', availability)
    monkeypatch.setattr(service, 'require_eligible_corroborator', membership)
    private_key = Ed25519PrivateKey.generate()
    signing_calls = []

    def sign_as_device(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        assert kwargs['circle_id'] == request['circleId']
        payload = kwargs['payload']
        assert payload['response'] == response
        assert payload['decision'] == 'CORROBORATED'
        signing_calls.append(dict(payload))
        return base64.b64encode(private_key.sign(rfc8785.dumps(payload))).decode('ascii')

    def get_public_key(*, device_id, connection):
        require_connection(connection)
        assert device_id == inputs['authenticated_device_id']
        return private_key.public_key()

    def historical_trust(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        return True

    def historical_membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['circle_id'] == request['circleId']
        if kwargs['user_id'] != member['userId']:
            return None
        return {**member, 'status': 'ACTIVE', 'roles': ['CORROBORATOR'], 'permissions': ['CORROBORATE_REQUEST']}
    monkeypatch.setattr(service, 'sign_as_device', sign_as_device)
    monkeypatch.setattr(service, 'get_device_public_key', get_public_key)
    monkeypatch.setattr(service, 'is_device_trusted_at', historical_trust)
    monkeypatch.setattr(service, 'get_membership_at', historical_membership)
    original_verify = service.verify_signature
    signature_checks = []

    def observe_signature(**kwargs):
        result = original_verify(**kwargs)
        signature_checks.append(result)
        return result
    monkeypatch.setattr(service, 'verify_signature', observe_signature)
    original_persist = service._persist_accepted_corroboration_stage_two
    inserted_evidence = []

    class ControlledEvidenceFailure(Exception):
        pass

    def observe_persistence(**kwargs):
        evidence = original_persist(**kwargs)
        connection = kwargs['connection']
        require_connection(connection)
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        assert record is not None
        assert record.policy_decision_id == evidence['policyDecisionId']
        assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [evidence]
        inserted_evidence.append(evidence)
        if atomic_case == 'evidence_failure':
            raise ControlledEvidenceFailure('Failure after actual policy and evidence insertion')
        return evidence
    monkeypatch.setattr(service, '_persist_accepted_corroboration_stage_two', observe_persistence)
    assert runtime['snapshot']() == runtime['initial_snapshot']
    from dataclasses import replace
    from datetime import timedelta
    from uuid import uuid4
    from app import corroboration_idempotency as idem
    from app import corroboration_idempotent_acceptance as orchestration
    session_state = {'active': True}
    session_checks = []
    idempotency_key = 'controlled-reconciliation-0001'
    with runtime['transaction']() as connection:
        idem.initialize_idempotency_table(connection=connection)

    def validate_session(**kwargs):
        assert kwargs['connection'].in_transaction
        assert kwargs['authenticated_user_id'] == inputs['authenticated_user_id']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        session_checks.append(session_state['active'])
        return session_state['active']

    def execute(**kwargs):
        return orchestration.execute_idempotent_corroboration(validate_session=validate_session, idempotency_key=idempotency_key, **kwargs)

    def reservation_rows():
        with runtime['transaction']() as connection:
            rows = connection.execute('\n            SELECT\n                submission_id,\n                received_at,\n                submission_digest\n            FROM corroboration_submission_identities\n            ').fetchall()
            return [tuple(row) for row in rows]
    original_prepare = service._prepare_durable_corroboration_proof
    original_execute = execute
    interleaving = {'entered': False, 'nested_result': None, 'original_proof': None}
    competing_inputs = {**inputs, 'submission_id': 'sub_' + str(uuid4()), 'received_at': received + timedelta(seconds=10)}
    assert competing_inputs['submission_id'] != inputs['submission_id']

    def interleaved_prepare(**kwargs):
        prepared = original_prepare(**kwargs)
        if not interleaving['entered']:
            interleaving['entered'] = True
            durable = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
            assert durable is not None
            interleaving['original_proof'] = durable
            with runtime['transaction']() as connection:
                assert repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection) is None
                assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == []
            interleaving['nested_result'] = original_execute(**competing_inputs)
            assert interleaving['nested_result']['success'] is True
            assert interleaving['nested_result']['submissionId'] == inputs['submission_id']
        return prepared
    monkeypatch.setattr(service, '_prepare_durable_corroboration_proof', interleaved_prepare)
    if atomic_case == 'evidence_failure':
        with pytest.raises(ControlledEvidenceFailure, match='after actual policy and evidence insertion'):
            execute(**inputs)
        result = None
    else:
        result = execute(**inputs)
        runtime['atomic_outcome']['committed'] = True
        assert set(result) == {'success', 'submissionId', 'requestId', 'decision', 'response', 'evidence'}
        assert result['success'] is True
        assert result['submissionId'] == inputs['submission_id']
        assert result['requestId'] == request['requestId']
        assert result['decision'] == 'CORROBORATED'
        assert result['response'] == response
        evidence = result['evidence']
        assert set(evidence) == {'signedPayload', 'signature', 'verified', 'eligible', 'receivedAt', 'acceptedAt', 'policyDecisionId'}
        assert evidence['verified'] is True
        assert evidence['eligible'] is True
        assert evidence == inserted_evidence[0]
        private_key.public_key().verify(base64.b64decode(evidence['signature'], validate=True), rfc8785.dumps(evidence['signedPayload']))
    assert interleaving['entered'] is True
    assert interleaving['nested_result'] == result
    assert interleaving['original_proof'] is not None
    engine_count_after_overlap = len(engine_calls)
    assert 1 <= engine_count_after_overlap <= 2
    assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) == interleaving['original_proof']
    assert repository.get_proof_by_submission_id(competing_inputs['submission_id'], connection=None) is None
    with runtime['transaction']() as connection:
        assert repository.get_accepted_policy_decision_by_submission_id(competing_inputs['submission_id'], connection=connection) is None
        assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [result['evidence']]
    assert len(inserted_evidence) == 1
    assert len(signing_calls) == 1
    assert signature_checks == [True, True]
    assert len(engine_calls) == engine_count_after_overlap
    with runtime['transaction']() as connection:
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        rows = evidence_store.get_verified_corroborations(request['requestId'], connection=connection)
        assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        if atomic_case == 'success':
            assert record is not None
            assert rows == [result['evidence']]
            assert record.response == response
            assert record.received_at == received
            assert record.accepted_at == received
        else:
            assert record is None
            assert rows == []
    stored = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
    assert stored is not None
    assert stored.proof == encoded_proof
    assert stored.proof_digest == expected_digest
    assert stored.received_at == received
    assert stored.context_binding.response == response
    assert repository.get_proof_by_ref(stored.proof_ref, connection=None) == stored
    if atomic_case == 'success':
        assert record.proof_ref == stored.proof_ref
        assert record.proof_digest == stored.proof_digest
        before_retry = runtime['snapshot']()

        def forbidden(*args, **kwargs):
            raise AssertionError('Historical retry attempted new acceptance')
        monkeypatch.setattr(service, '_prepare_corroboration_stage_one', forbidden)
        monkeypatch.setattr(service, 'sign_as_device', forbidden)
        monkeypatch.setattr(service, 'require_eligible_corroborator', forbidden)
        original_reservations = reservation_rows()
        assert len(original_reservations) == 1
        assert original_reservations[0][0] == inputs['submission_id']
        assert original_reservations[0][1] == service.format_timestamp(received)
        assert len(original_reservations[0][2]) == 64
        new_inputs = {**inputs, 'submission_id': 'sub_' + str(uuid4()), 'received_at': received + timedelta(seconds=10)}
        assert new_inputs['submission_id'] != inputs['submission_id']
        assert new_inputs['received_at'] != received
        if reconciliation_case == 'changed_payload':
            changed_inputs = {**new_inputs, 'proof': replace(proof, proof='ZGVm')}
            with pytest.raises(idem.IdempotencyConflict):
                execute(**changed_inputs)
            assert reservation_rows() == original_reservations
            assert runtime['snapshot']() == before_retry
            assert len(engine_calls) == engine_count_after_overlap
            assert len(signing_calls) == 1
        elif reconciliation_case == 'revoked_session':
            session_state['active'] = False
            with pytest.raises(service.CorroborationError) as refusal:
                execute(**new_inputs)
            assert refusal.value.code == 'UNAUTHENTICATED'
            assert session_checks[-1] is False
            assert reservation_rows() == original_reservations
            assert runtime['snapshot']() == before_retry
            assert len(engine_calls) == engine_count_after_overlap
            assert len(signing_calls) == 1
            session_state['active'] = True
        retry = execute(**new_inputs)
        assert retry['submissionId'] == inputs['submission_id']
        assert retry['submissionId'] != new_inputs['submission_id']
        assert reservation_rows() == original_reservations
        assert len(inserted_evidence) == 1
        assert repository.get_proof_by_submission_id(new_inputs['submission_id'], connection=None) is None
        with runtime['transaction']() as connection:
            assert repository.get_accepted_policy_decision_by_submission_id(new_inputs['submission_id'], connection=connection) is None
            assert repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection) == record
            assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [result['evidence']]
            assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        print('3C20E.3 reconciliation:', response, reconciliation_case, 'PASS')
        assert retry == result
        assert runtime['snapshot']() == before_retry
        assert len(engine_calls) == engine_count_after_overlap
        assert len(signing_calls) == 1
        assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) == stored
    print('3C19 complete authoritative executor:', response, atomic_case, 'PASS')
    print('Original durable proof: PRESERVED')
    print('Genuine Midnight verification: NOT CLAIMED')
    assert len(signing_calls) == 1
    assert len(inserted_evidence) == 1
    assert len(engine_calls) == engine_count_after_overlap
    print('3C22A.2 overlapping acceptance:', response, 'PASS')


@pytest.mark.parametrize('response', ['SUPPORTS_REQUEST', 'RAISES_CONCERN'])
@pytest.mark.parametrize('reconciliation_case', ['lost_response'])
def test_3c22a3a_parallel_acceptance(authoritative_executor_runtime_3c19, stage_one_context, monkeypatch, response, reconciliation_case):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    primary_thread = threading.get_ident()
    worker_threads = []
    primary_waiting = threading.Event()
    worker_completed = threading.Event()
    atomic_case = 'success'
    import rfc8785
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from person5.services import eligibility_service as policy
    from person5.midnight.policy_verifier import NativePolicyVerifier
    from person5.models.proof import MidnightProofSubmission
    from person5.repositories import policy_repository as repository
    from app import corroboration_store as evidence_store
    service = stage_one_service
    runtime = authoritative_executor_runtime_3c19
    request, challenge, _, lifecycle, original_inputs = stage_one_context
    inputs = dict(original_inputs)
    received = inputs['received_at']
    scenario = 'valid'
    member = {'memberId': 'member_dilini', 'userId': inputs['authenticated_user_id'], 'circleId': request['circleId']}
    raw_proof = b'3c19-controlled-engine-not-genuine-proof'
    encoded_proof = base64.b64encode(raw_proof).decode('ascii')
    expected_digest = hashlib.sha256(raw_proof).hexdigest()
    proof = MidnightProofSubmission(proof=encoded_proof, circle_id=request['circleId'], action='CORROBORATE', request_id=request['requestId'], request_hash=request['requestHash'], challenge_id=challenge['challengeId'], challenge_commitment=challenge['challengeCommitment'], policy_version=request['policyVersion'], response=response)
    inputs['response'] = response
    inputs['proof'] = proof
    payload_preflight = service.build_corroboration_payload(request_context=request, challenge_context=challenge, corroborator_member_id=member['memberId'], device_id=inputs['authenticated_device_id'], response=response, signed_at=service.format_timestamp(received))
    assert payload_preflight['challengeId'] == challenge['challengeId']
    assert payload_preflight['challengeId'] == proof.challenge_id
    assert payload_preflight['response'] == response
    assert payload_preflight['decision'] == 'CORROBORATED'
    assert len(payload_preflight) == 14
    print('Actual signed-payload builder preflight: PASS')
    credential = {'credentialId': 'credential_3c11_controlled', 'memberId': member['memberId'], 'credentialCommitment': 'c' * 64, 'commitmentVersion': 1, 'credentialVersion': 2, 'status': 'ACTIVE'}
    if scenario == 'inactive':
        credential['status'] = 'REVOKED'
    if scenario == 'unsupported_version':
        credential['commitmentVersion'] = 99
    credential_calls = []
    engine_calls = []
    observed = []

    class ControlledRegistry:
        """Test-only foundation interface implementation."""

        def get_member_credential(self, member_id, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert member_id == member['memberId']
            credential_calls.append(('lookup', connection))
            if scenario == 'missing':
                return None
            return dict(credential)

        def is_credential_valid_at(self, credential_id, checked_at, connection=None):
            assert connection is not None
            assert connection.in_transaction
            assert credential_id == credential['credentialId']
            assert checked_at == received
            assert credential_calls[-1][0] == 'lookup'
            assert credential_calls[-1][1] is connection
            credential_calls.append(('validity', connection))
            return scenario != 'invalid'
    expected_context = {'circleId': request['circleId'], 'requestId': request['requestId'], 'requestHash': request['requestHash'], 'requesterId': request['requesterId'], 'expectedSenderId': request['expectedSenderId'], 'corroboratorId': member['memberId'], 'deviceId': inputs['authenticated_device_id'], 'action': 'CORROBORATE', 'decision': 'CORROBORATED', 'response': response, 'challengeId': challenge['challengeId'], 'challengeCommitment': challenge['challengeCommitment'], 'policyVersion': request['policyVersion'], 'expiresAt': challenge['expiresAt'], 'credentialId': credential['credentialId'], 'commitmentVersion': 1, 'credentialVersion': 2}
    controlled_reference = 'proof_3c11_controlled_' + response.lower()

    class ControlledEngine:
        """No cryptographic success is claimed."""

        def verify(self, *, context, commitment, proof):
            assert scenario == 'valid'
            assert context == expected_context
            assert commitment == credential['credentialCommitment']
            assert proof == encoded_proof
            engine_calls.append((dict(context), commitment, proof))
            return controlled_reference
    deps = policy.get_dependencies()
    native = NativePolicyVerifier(engine=ControlledEngine(), now=lambda: received, credential_registry=ControlledRegistry())
    monkeypatch.setattr(deps, 'verifier', native)
    assert policy.get_dependencies().verifier is native
    assert deps.allowed_verification_modes == frozenset({'REAL_MIDNIGHT'})
    monkeypatch.setattr(service.database, 'get_connection', runtime['connect'])
    monkeypatch.setattr(service.database, 'transaction', runtime['transaction'])
    monkeypatch.setattr(service, 'now', lambda: received)

    def require_connection(connection):
        assert connection is not None
        assert connection.in_transaction

    def get_request(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(request)

    def get_challenge(*, request_id, connection):
        require_connection(connection)
        assert request_id == request['requestId']
        return dict(challenge)

    def availability(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_id'] == request['requestId']
        return dict(lifecycle)

    def membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['request_context'] == request
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        return dict(member)
    monkeypatch.setattr(service, 'get_request', get_request)
    monkeypatch.setattr(service, 'get_challenge_for_request', get_challenge)
    monkeypatch.setattr(service, 'require_corroboration_available', availability)
    monkeypatch.setattr(service, 'require_eligible_corroborator', membership)
    private_key = Ed25519PrivateKey.generate()
    signing_calls = []

    def sign_as_device(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['authenticated_user_id'] == member['userId']
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        assert kwargs['circle_id'] == request['circleId']
        payload = kwargs['payload']
        assert payload['response'] == response
        assert payload['decision'] == 'CORROBORATED'
        signing_calls.append(dict(payload))
        return base64.b64encode(private_key.sign(rfc8785.dumps(payload))).decode('ascii')

    def get_public_key(*, device_id, connection):
        require_connection(connection)
        assert device_id == inputs['authenticated_device_id']
        return private_key.public_key()

    def historical_trust(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['device_id'] == inputs['authenticated_device_id']
        return True

    def historical_membership(**kwargs):
        require_connection(kwargs['connection'])
        assert kwargs['circle_id'] == request['circleId']
        if kwargs['user_id'] != member['userId']:
            return None
        return {**member, 'status': 'ACTIVE', 'roles': ['CORROBORATOR'], 'permissions': ['CORROBORATE_REQUEST']}
    monkeypatch.setattr(service, 'sign_as_device', sign_as_device)
    monkeypatch.setattr(service, 'get_device_public_key', get_public_key)
    monkeypatch.setattr(service, 'is_device_trusted_at', historical_trust)
    monkeypatch.setattr(service, 'get_membership_at', historical_membership)
    original_verify = service.verify_signature
    signature_checks = []

    def observe_signature(**kwargs):
        result = original_verify(**kwargs)
        signature_checks.append(result)
        return result
    monkeypatch.setattr(service, 'verify_signature', observe_signature)
    original_persist = service._persist_accepted_corroboration_stage_two
    inserted_evidence = []

    class ControlledEvidenceFailure(Exception):
        pass

    def observe_persistence(**kwargs):
        evidence = original_persist(**kwargs)
        connection = kwargs['connection']
        require_connection(connection)
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        assert record is not None
        assert record.policy_decision_id == evidence['policyDecisionId']
        assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [evidence]
        inserted_evidence.append(evidence)
        if atomic_case == 'evidence_failure':
            raise ControlledEvidenceFailure('Failure after actual policy and evidence insertion')
        return evidence
    monkeypatch.setattr(service, '_persist_accepted_corroboration_stage_two', observe_persistence)
    assert runtime['snapshot']() == runtime['initial_snapshot']
    from dataclasses import replace
    from datetime import timedelta
    from uuid import uuid4
    from app import corroboration_idempotency as idem
    from app import corroboration_idempotent_acceptance as orchestration
    session_state = {'active': True}
    session_checks = []
    idempotency_key = 'controlled-reconciliation-0001'
    with runtime['transaction']() as connection:
        idem.initialize_idempotency_table(connection=connection)

    def validate_session(**kwargs):
        assert kwargs['connection'].in_transaction
        assert kwargs['authenticated_user_id'] == inputs['authenticated_user_id']
        assert kwargs['authenticated_device_id'] == inputs['authenticated_device_id']
        session_checks.append(session_state['active'])
        return session_state['active']

    def execute(**kwargs):
        return orchestration.execute_idempotent_corroboration(validate_session=validate_session, idempotency_key=idempotency_key, **kwargs)

    def reservation_rows():
        with runtime['transaction']() as connection:
            rows = connection.execute('\n            SELECT\n                submission_id,\n                received_at,\n                submission_digest\n            FROM corroboration_submission_identities\n            ').fetchall()
            return [tuple(row) for row in rows]
    original_prepare = service._prepare_durable_corroboration_proof
    original_execute = execute
    interleaving = {'entered': False, 'nested_result': None, 'original_proof': None}
    competing_inputs = {**inputs, 'submission_id': 'sub_' + str(uuid4()), 'received_at': received + timedelta(seconds=10)}
    assert competing_inputs['submission_id'] != inputs['submission_id']

    def interleaved_prepare(**kwargs):
        prepared = original_prepare(**kwargs)
        if not interleaving['entered']:
            interleaving['entered'] = True
            durable = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
            assert durable is not None
            interleaving['original_proof'] = durable
            with runtime['transaction']() as connection:
                assert repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection) is None
                assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == []

            def run_competing_acceptance():
                worker_threads.append(threading.get_ident())
                assert worker_threads[-1] != primary_thread
                assert primary_waiting.is_set()
                connect_function = runtime['connect']
                closure = dict(zip(connect_function.__code__.co_freevars, connect_function.__closure__ or ()))
                assert 'opened' in closure
                tracked_connections = closure['opened'].cell_contents
                assert isinstance(tracked_connections, list)
                existing_connections = tuple(tracked_connections)
                try:
                    result = original_execute(**competing_inputs)
                finally:
                    worker_connections = [connection for connection in tracked_connections if not any((connection is existing for existing in existing_connections))]
                    assert worker_connections, 'No worker-owned connections were tracked'
                    for connection in worker_connections:
                        connection.close()
                        matching_indexes = [position for position, tracked in enumerate(tracked_connections) if tracked is connection]
                        assert len(matching_indexes) == 1
                        del tracked_connections[matching_indexes[0]]
                    assert len(tracked_connections) == len(existing_connections)
                    assert all((actual is expected for actual, expected in zip(tracked_connections, existing_connections)))
                    print('Worker-owned SQLite connections cleaned:', len(worker_connections))
                worker_completed.set()
                return result
            primary_waiting.set()
            try:
                with ThreadPoolExecutor(max_workers=1, thread_name_prefix='3c22a3a-acceptance') as pool:
                    future = pool.submit(run_competing_acceptance)
                    interleaving['nested_result'] = future.result(timeout=30)
            finally:
                primary_waiting.clear()
            assert worker_completed.is_set()
            assert interleaving['nested_result']['success'] is True
            assert interleaving['nested_result']['submissionId'] == inputs['submission_id']
        return prepared
    monkeypatch.setattr(service, '_prepare_durable_corroboration_proof', interleaved_prepare)
    if atomic_case == 'evidence_failure':
        with pytest.raises(ControlledEvidenceFailure, match='after actual policy and evidence insertion'):
            execute(**inputs)
        result = None
    else:
        result = execute(**inputs)
        runtime['atomic_outcome']['committed'] = True
        assert set(result) == {'success', 'submissionId', 'requestId', 'decision', 'response', 'evidence'}
        assert result['success'] is True
        assert result['submissionId'] == inputs['submission_id']
        assert result['requestId'] == request['requestId']
        assert result['decision'] == 'CORROBORATED'
        assert result['response'] == response
        evidence = result['evidence']
        assert set(evidence) == {'signedPayload', 'signature', 'verified', 'eligible', 'receivedAt', 'acceptedAt', 'policyDecisionId'}
        assert evidence['verified'] is True
        assert evidence['eligible'] is True
        assert evidence == inserted_evidence[0]
        private_key.public_key().verify(base64.b64decode(evidence['signature'], validate=True), rfc8785.dumps(evidence['signedPayload']))
    assert interleaving['entered'] is True
    assert interleaving['nested_result'] == result
    assert interleaving['original_proof'] is not None
    engine_count_after_overlap = len(engine_calls)
    assert 1 <= engine_count_after_overlap <= 2
    assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) == interleaving['original_proof']
    assert repository.get_proof_by_submission_id(competing_inputs['submission_id'], connection=None) is None
    with runtime['transaction']() as connection:
        assert repository.get_accepted_policy_decision_by_submission_id(competing_inputs['submission_id'], connection=connection) is None
        assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [result['evidence']]
    assert len(inserted_evidence) == 1
    assert len(signing_calls) == 1
    assert signature_checks == [True, True]
    assert len(engine_calls) == engine_count_after_overlap
    with runtime['transaction']() as connection:
        record = repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection)
        rows = evidence_store.get_verified_corroborations(request['requestId'], connection=connection)
        assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        if atomic_case == 'success':
            assert record is not None
            assert rows == [result['evidence']]
            assert record.response == response
            assert record.received_at == received
            assert record.accepted_at == received
        else:
            assert record is None
            assert rows == []
    stored = repository.get_proof_by_submission_id(inputs['submission_id'], connection=None)
    assert stored is not None
    assert stored.proof == encoded_proof
    assert stored.proof_digest == expected_digest
    assert stored.received_at == received
    assert stored.context_binding.response == response
    assert repository.get_proof_by_ref(stored.proof_ref, connection=None) == stored
    if atomic_case == 'success':
        assert record.proof_ref == stored.proof_ref
        assert record.proof_digest == stored.proof_digest
        before_retry = runtime['snapshot']()

        def forbidden(*args, **kwargs):
            raise AssertionError('Historical retry attempted new acceptance')
        monkeypatch.setattr(service, '_prepare_corroboration_stage_one', forbidden)
        monkeypatch.setattr(service, 'sign_as_device', forbidden)
        monkeypatch.setattr(service, 'require_eligible_corroborator', forbidden)
        original_reservations = reservation_rows()
        assert len(original_reservations) == 1
        assert original_reservations[0][0] == inputs['submission_id']
        assert original_reservations[0][1] == service.format_timestamp(received)
        assert len(original_reservations[0][2]) == 64
        new_inputs = {**inputs, 'submission_id': 'sub_' + str(uuid4()), 'received_at': received + timedelta(seconds=10)}
        assert new_inputs['submission_id'] != inputs['submission_id']
        assert new_inputs['received_at'] != received
        if reconciliation_case == 'changed_payload':
            changed_inputs = {**new_inputs, 'proof': replace(proof, proof='ZGVm')}
            with pytest.raises(idem.IdempotencyConflict):
                execute(**changed_inputs)
            assert reservation_rows() == original_reservations
            assert runtime['snapshot']() == before_retry
            assert len(engine_calls) == engine_count_after_overlap
            assert len(signing_calls) == 1
        elif reconciliation_case == 'revoked_session':
            session_state['active'] = False
            with pytest.raises(service.CorroborationError) as refusal:
                execute(**new_inputs)
            assert refusal.value.code == 'UNAUTHENTICATED'
            assert session_checks[-1] is False
            assert reservation_rows() == original_reservations
            assert runtime['snapshot']() == before_retry
            assert len(engine_calls) == engine_count_after_overlap
            assert len(signing_calls) == 1
            session_state['active'] = True
        retry = execute(**new_inputs)
        assert retry['submissionId'] == inputs['submission_id']
        assert retry['submissionId'] != new_inputs['submission_id']
        assert reservation_rows() == original_reservations
        assert len(inserted_evidence) == 1
        assert repository.get_proof_by_submission_id(new_inputs['submission_id'], connection=None) is None
        with runtime['transaction']() as connection:
            assert repository.get_accepted_policy_decision_by_submission_id(new_inputs['submission_id'], connection=connection) is None
            assert repository.get_accepted_policy_decision_by_submission_id(inputs['submission_id'], connection=connection) == record
            assert evidence_store.get_verified_corroborations(request['requestId'], connection=connection) == [result['evidence']]
            assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
        print('3C20E.3 reconciliation:', response, reconciliation_case, 'PASS')
        assert retry == result
        assert runtime['snapshot']() == before_retry
        assert len(engine_calls) == engine_count_after_overlap
        assert len(signing_calls) == 1
        assert repository.get_proof_by_submission_id(inputs['submission_id'], connection=None) == stored
    print('3C19 complete authoritative executor:', response, atomic_case, 'PASS')
    print('Original durable proof: PRESERVED')
    print('Genuine Midnight verification: NOT CLAIMED')
    assert len(signing_calls) == 1
    assert len(inserted_evidence) == 1
    assert len(engine_calls) == engine_count_after_overlap
    print('3C22A.2 overlapping acceptance:', response, 'PASS')
    assert len(worker_threads) == 1
    assert worker_threads[0] != primary_thread
    assert worker_completed.is_set()
    assert not primary_waiting.is_set()
    assert interleaving['nested_result'] == result
    assert len(signing_calls) == 1
    assert len(inserted_evidence) == 1
    print('3C22A.3A independent worker acceptance:', response, 'PASS')
