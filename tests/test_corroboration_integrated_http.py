"""Database-backed account and corroboration HTTP integration."""

from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace

import pytest

from starlette.requests import Request

from app import database, clock
from app import account_service as accounts
from app import device_onboarding_service as onboarding
from app import circle_onboarding_service as circles
from app import device_approval_service as approvals
from app import membership_service
from app import device_registry

from app.account_authentication import (
    AccountAuthenticationService,
    AccountAuthenticatedIdentity,
)

from app.integrated_database import (
    initialize_integrated_database,
)


PASSWORD = "Synthetic-Integrated-HTTP-Test-Password"


@pytest.fixture
def authoritative_http_runtime(tmp_path, monkeypatch):
    db_path = tmp_path / "authoritative-http.sqlite3"

    assert not db_path.exists()

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        db_path,
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    current_time = [
        clock.now().replace(microsecond=0)
    ]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current_time[0],
    )

    # All corroboration stages must observe the same
    # controlled authoritative clock during this test.
    from app import corroboration_service

    monkeypatch.setattr(
        corroboration_service,
        "now",
        lambda: clock.now(),
    )

    assert corroboration_service.now() == clock.now()

    def advance(seconds=10):
        current_time[0] += timedelta(seconds=seconds)
        return current_time[0]

    initialize_integrated_database()

    def register_device(name):
        email = f"{name}@example.test"

        account = accounts.register_account(
            full_name=f"Synthetic {name}",
            email=email,
            password=PASSWORD,
            confirm_password=PASSWORD,
        )

        session = accounts.login_account(
            email=email,
            password=PASSWORD,
        )

        device = onboarding.register_account_device(
            token=session["accessToken"],
            device_name=f"{name} test device",
            device_type="mobile",
        )

        assert device["ownerId"] == account["userId"]

        return device

    requester = register_device("requester")

    advance()

    created = circles.create_circle(
        token=requester["accessToken"],
        circle_name="Integrated Test Family",
    )

    circle_id = created["circle"]["circleId"]

    def join_circle(name):
        device = register_device(name)

        advance()

        invitation = circles.create_circle_invitation(
            token=requester["accessToken"],
            circle_id=circle_id,
        )

        application = circles.accept_circle_invitation(
            token=device["accessToken"],
            invitation_code=invitation["invitationCode"],
        )["application"]

        advance()

        approved = circles.decide_membership_application(
            token=requester["accessToken"],
            circle_id=circle_id,
            application_id=application["applicationId"],
            decision="APPROVE",
            expected_updated_at=application["updatedAt"],
        )

        assert approved["application"]["status"] == "APPROVED"

        advance()

        pending = approvals.request_device_approval(
            token=device["accessToken"],
            circle_id=circle_id,
        )

        assert pending["status"] == "PENDING_APPROVAL"

        advance()

        accepted = approvals.decide_device_approval(
            token=requester["accessToken"],
            circle_id=circle_id,
            device_id=device["deviceId"],
            decision="APPROVE",
            expected_updated_at=pending["updatedAt"],
        )

        assert accepted["status"] == "TRUSTED"

        return device

    sender = join_circle("sender")
    corroborator = join_circle("corroborator")

    authentication = AccountAuthenticationService()

    def authenticate(device):
        request = Request({
            "type": "http",
            "method": "POST",
            "path": "/integration-test",
            "headers": [
                (
                    b"authorization",
                    (
                        "Bearer " + device["accessToken"]
                    ).encode("ascii"),
                )
            ],
        })

        result = authentication.authenticate(request)

        assert isinstance(
            result,
            AccountAuthenticatedIdentity,
        )

        assert result.user_id == device["ownerId"]
        assert result.device_id == device["deviceId"]
        assert result.circle_id == circle_id

        assert result.membership_status == "ACTIVE"
        assert result.device_status == "ACTIVE"
        assert result.circle_trust_status == "TRUSTED"
        assert result.verification_access_granted is True
        assert result.simulated is False

        return result

    identities = {
        "requester": authenticate(requester),
        "sender": authenticate(sender),
        "corroborator": authenticate(corroborator),
    }

    assert len({
        item.user_id for item in identities.values()
    }) == 3

    assert len({
        item.member_id for item in identities.values()
    }) == 3

    assert len({
        item.device_id for item in identities.values()
    }) == 3

    runtime = SimpleNamespace(
        db_path=db_path,
        circle_id=circle_id,
        requester=requester,
        sender=sender,
        corroborator=corroborator,
        identities=identities,
        authenticate=authenticate,
        advance=advance,
        authentication=authentication,
    )

    yield runtime

    with closing(database.get_connection()) as connection:
        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_integrated_http_real_account_foundation(
    authoritative_http_runtime,
):
    runtime = authoritative_http_runtime

    for actor in runtime.identities.values():
        member = membership_service.get_member_by_id(
            actor.member_id,
        )

        assert member["userId"] == actor.user_id
        assert member["circleId"] == runtime.circle_id
        assert member["status"] == "ACTIVE"

        device = device_registry.get_device_by_id(
            actor.device_id,
        )

        assert device["status"] == "ACTIVE"

    with closing(database.get_connection()) as connection:
        for table in (
            "users",
            "devices",
            "circle_members",
            "circle_device_trust",
        ):
            assert connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 3

        assert connection.execute(
            "SELECT COUNT(*) FROM requests"
        ).fetchone()[0] == 0

        assert connection.execute(
            "SELECT COUNT(*) FROM corroborations"
        ).fetchone()[0] == 0


def test_integrated_http_session_revalidation(
    authoritative_http_runtime,
):
    from app.account_authentication import (
        revalidate_authenticated_identity,
    )

    runtime = authoritative_http_runtime

    with database.transaction() as connection:
        for actor in runtime.identities.values():
            refreshed = revalidate_authenticated_identity(
                identity=actor,
                circle_id=runtime.circle_id,
                connection=connection,
            )

            assert refreshed == actor
            assert connection.in_transaction


def test_integrated_http_real_session_logout(
    authoritative_http_runtime,
):
    from app.account_authentication import (
        revalidate_authenticated_identity,
    )

    runtime = authoritative_http_runtime

    actor = runtime.identities["corroborator"]

    accounts.logout_account(
        runtime.corroborator["accessToken"]
    )

    with database.transaction() as connection:
        with pytest.raises(accounts.AccountError) as error:
            revalidate_authenticated_identity(
                identity=actor,
                circle_id=runtime.circle_id,
                connection=connection,
            )

        assert error.value.status_code == 401

        assert connection.in_transaction

        requester = runtime.identities["requester"]

        assert revalidate_authenticated_identity(
            identity=requester,
            circle_id=runtime.circle_id,
            connection=connection,
        ) == requester


def test_integrated_http_reinitialization_preserves_identity(
    authoritative_http_runtime,
):
    runtime = authoritative_http_runtime

    initialize_integrated_database()

    for name in ("requester", "sender", "corroborator"):
        assert runtime.authenticate(
            getattr(runtime, name)
        ) == runtime.identities[name]


@pytest.fixture
def authoritative_policy_runtime(
    authoritative_http_runtime,
    monkeypatch,
):
    from collections.abc import Mapping

    from app import credential_registry
    from policy.repositories import policy_repository
    from policy.services.policy_config_service import (
        default_policy,
    )

    runtime = authoritative_http_runtime

    runtime.advance()

    settings = default_policy(runtime.circle_id)

    if not isinstance(settings, Mapping):
        settings = settings.settings

    settings = dict(settings)

    assert settings["circle_id"] == runtime.circle_id
    assert settings["policy_version"] == 1

    actor = runtime.identities["corroborator"]

    with database.transaction() as connection:

        policy_repository.init_policy_tables(connection)

        assert connection.in_transaction

        assert connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name = 'policy_snapshots'"
        ).fetchone() is not None

        assert connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name = 'policy_audit'"
        ).fetchone() is not None

        policy = policy_repository.save_policy_snapshot(
            connection,
            settings,
            clock.now(),
            changed_by=runtime.identities[
                "requester"
            ].member_id,
        )

        assert policy.policy_version == 1

        credential_registry.issue_credential(
            member_id=actor.member_id,
            credential_commitment="c" * 64,
            commitment_version=1,
            expires_at=clock.now() + timedelta(days=30),
            connection=connection,
        )

        credential = credential_registry.get_member_credential(
            actor.member_id,
            connection=connection,
        )

        assert credential is not None
        assert credential["memberId"] == actor.member_id
        assert credential["status"] == "ACTIVE"
        assert credential["commitmentVersion"] == 1

        assert credential_registry.is_credential_valid_at(
            credential["credentialId"],
            clock.now(),
            connection=connection,
        ) is True

        assert connection.in_transaction

    runtime.advance()

    runtime.policy = policy
    runtime.credential = credential

    return runtime


def test_integrated_http_persisted_policy(
    authoritative_policy_runtime,
):
    from policy.repositories import policy_repository

    runtime = authoritative_policy_runtime

    with database.transaction() as connection:
        persisted = policy_repository.get_policy_version(
            connection,
            runtime.circle_id,
            1,
        )

        assert persisted is not None
        assert persisted.policy_version == 1
        assert persisted.settings == runtime.policy.settings

        assert connection.execute(
            "SELECT COUNT(*) FROM policy_snapshots"
        ).fetchone()[0] == 1

        assert connection.execute(
            "SELECT COUNT(*) FROM policy_audit"
        ).fetchone()[0] == 1


def test_integrated_http_persisted_credential(
    authoritative_policy_runtime,
):
    from app import credential_registry

    runtime = authoritative_policy_runtime

    actor = runtime.identities["corroborator"]

    with database.transaction() as connection:
        stored = credential_registry.get_member_credential(
            actor.member_id,
            connection=connection,
        )

        assert stored == runtime.credential

        assert credential_registry.is_credential_valid_at(
            stored["credentialId"],
            clock.now(),
            connection=connection,
        ) is True

        assert connection.in_transaction


def test_integrated_http_historical_credential(
    authoritative_policy_runtime,
):
    from app.historical_credential_service import (
        capture_historical_credential_reference,
        validate_historical_credential_reference,
    )

    runtime = authoritative_policy_runtime

    actor = runtime.identities["corroborator"]

    with database.transaction() as connection:
        reference = capture_historical_credential_reference(
            member_id=actor.member_id,
            credential_id=runtime.credential["credentialId"],
            connection=connection,
        )

        assert reference["memberId"] == actor.member_id

        assert reference["credentialId"] == (
            runtime.credential["credentialId"]
        )

        assert validate_historical_credential_reference(
            member_id=actor.member_id,
            credential_id=runtime.credential["credentialId"],
            reference=reference,
            connection=connection,
        ) is True

        assert connection.in_transaction



@pytest.fixture
def authoritative_request_runtime(
    authoritative_policy_runtime,
    monkeypatch,
):
    from app.request_integration import (
        configure_request_dependencies,
    )
    from request_management.app.services.lifecycle_clock import (
        configure_lifecycle_clock,
    )
    from request_management.app.services.request_api_dependencies import (
        get_request_creation_dependencies,
    )
    from request_management.app.services.request_creation_service import (
        create_request,
    )
    from request_management.app.models.request import CreateRequestInput
    from request_management.app.repositories.request_repository import (
        get_request,
    )
    from request_management.app.repositories.challenge_repository import (
        get_challenge_for_request,
    )

    runtime = authoritative_policy_runtime

    configure_request_dependencies()
    configure_lifecycle_clock(clock.now)

    from app import database
    from app import membership_service
    from app import device_registry

    from policy.services import eligibility_service
    from policy.services.foundation_adapters import (
        PolicyMembershipAdapter,
    )
    from policy.services.wiring import (
        init_policy_service,
        RequestSourceFacade,
        FinalisationFacade,
    )

    from request_management.app.repositories.request_repository import (
        get_request,
    )
    from request_management.app.repositories.challenge_repository import (
        get_challenge_for_request,
    )

    from app.corroboration_store import (
        get_accepted_corroborator_ids,
    )
    from request_management.app.services.request_lifecycle_service import (
        get_waiting_timing_status,
    )
    from decisions.decision_store import (
        has_accepted_sender_decision,
    )
    from decisions.finalisation_store import (
        get_finalisation_record,
    )

    monkeypatch.setattr(
        eligibility_service,
        "_deps",
        eligibility_service._deps,
    )

    from policy.adapters.foundation_adapter import (
        FoundationPolicyAdapter,
    )

    policy_devices = FoundationPolicyAdapter()

    with database.transaction() as connection:
        for actor in runtime.identities.values():
            devices = policy_devices.get_user_devices(
                actor.user_id,
                connection=connection,
            )

            assert devices

            assert policy_devices.device_belongs_to_user(
                actor.device_id,
                actor.user_id,
                connection=connection,
            ) is True

            assert policy_devices.is_circle_device_trusted_now(
                device_id=actor.device_id,
                circle_id=runtime.circle_id,
                connection=connection,
            ) is True

            for other in runtime.identities.values():
                if other.user_id != actor.user_id:
                    assert policy_devices.device_belongs_to_user(
                        actor.device_id,
                        other.user_id,
                        connection=connection,
                    ) is False

            assert connection.in_transaction

    init_policy_service(
        memberships=PolicyMembershipAdapter(
            membership_service
        ),
        devices=policy_devices,
        requests=RequestSourceFacade(
            get_request=get_request,
            get_challenge=get_challenge_for_request,
            get_timing=get_waiting_timing_status,
            get_accepted_ids=get_accepted_corroborator_ids,
            has_sender_decision=has_accepted_sender_decision,
        ),
        finalisations=FinalisationFacade(
            get_finalisation_record
        ),
        now=clock.now,
        get_connection=database.get_connection,
        transaction=database.transaction,
        verifier_mode="real",
    )

    assert eligibility_service.get_dependencies() is not None

    with database.transaction() as connection:
        sender = runtime.identities["sender"]
        requester = runtime.identities["requester"]

        eligibility = eligibility_service.check_eligibility(
            circle_id=runtime.circle_id,
            member_id=sender.member_id,
            action="SELECT_EXPECTED_SENDER",
            requester_id=requester.user_id,
            expected_policy_version=1,
            connection=connection,
        )

        assert eligibility.eligible is True, eligibility
        assert eligibility.policy_version == 1
        assert connection.in_transaction

    from app.request_creation_integration import (
        build_request_creation_dependencies,
    )

    dependencies = build_request_creation_dependencies(
        allowed_request_types={"money"},
        supported_currencies={"LKR"},
        recipient_required_types={"money"},
    )

    requester = runtime.identities["requester"]
    sender = runtime.identities["sender"]

    assert "money" in dependencies.allowed_request_types
    assert dependencies.supported_currencies

    currency = (
        "LKR"
        if "LKR" in dependencies.supported_currencies
        else sorted(dependencies.supported_currencies)[0]
    )

    request_input = CreateRequestInput(
        circleId=runtime.circle_id,
        expectedSenderId=sender.user_id,
        channel="text",
        requestType="money",
        description="Synthetic integrated verification request",
        amountMinor=10000,
        currency=currency,
        recipientName="Synthetic recipient",
        destinationAccount="TEST-ACCOUNT-001",
    )

    runtime.advance()

    result = create_request(
        request_input,
        authenticated_requester_id=requester.user_id,
        dependencies=dependencies,
    )

    request = result["request"]
    challenge = result["challenge"]

    assert request["status"] == "delivered"
    assert challenge["state"] == "issued"

    assert request["requesterId"] == requester.user_id
    assert request["expectedSenderId"] == sender.user_id
    assert request["circleId"] == runtime.circle_id
    assert request["policyVersion"] == 1

    assert challenge["requestId"] == request["requestId"]
    assert challenge["requestHash"] == request["requestHash"]
    assert challenge["requesterId"] == requester.user_id
    assert challenge["expectedSenderId"] == sender.user_id
    assert challenge["issuedAt"] == request["createdAt"]

    with database.transaction() as connection:
        assert get_request(
            request["requestId"],
            connection=connection,
        ) == request

        assert get_challenge_for_request(
            request["requestId"],
            connection=connection,
        ) == challenge

        assert connection.in_transaction

    runtime.request = request
    runtime.challenge = challenge
    runtime.request_input = request_input
    runtime.creation_dependencies = dependencies

    return runtime


def test_integrated_http_persisted_request(
    authoritative_request_runtime,
):
    runtime = authoritative_request_runtime

    with closing(database.get_connection()) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM requests"
        ).fetchone()[0] == 1

        assert runtime.request["status"] == "delivered"
        assert runtime.request["policyVersion"] == 1

        assert len(runtime.request["requestHash"]) == 64


def test_integrated_http_persisted_challenge(
    authoritative_request_runtime,
):
    from request_management.app.repositories.challenge_repository import (
        get_challenge_for_request,
    )

    runtime = authoritative_request_runtime

    with database.transaction() as connection:
        stored = get_challenge_for_request(
            runtime.request["requestId"],
            connection=connection,
        )

        assert stored == runtime.challenge
        assert stored["state"] == "issued"

        assert len(stored["challengeCommitment"]) == 64

        issued = clock.parse_internal_timestamp(
            stored["issuedAt"]
        )

        expires = clock.parse_internal_timestamp(
            stored["expiresAt"]
        )

        assert expires - issued == timedelta(minutes=10)


def test_integrated_http_request_survives_reinitialization(
    authoritative_request_runtime,
):
    from request_management.app.repositories.request_repository import (
        get_request,
    )
    from request_management.app.repositories.challenge_repository import (
        get_challenge_for_request,
    )

    runtime = authoritative_request_runtime

    initialize_integrated_database()

    with database.transaction() as connection:
        assert get_request(
            runtime.request["requestId"],
            connection=connection,
        ) == runtime.request

        assert get_challenge_for_request(
            runtime.request["requestId"],
            connection=connection,
        ) == runtime.challenge

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_integrated_http_request_creation_rollback(
    authoritative_request_runtime,
):
    from request_management.app.services.request_creation_service import (
        create_request,
    )

    runtime = authoritative_request_runtime

    def reject_response(result):
        assert result["request"]["status"] == "delivered"
        assert result["challenge"]["state"] == "issued"

        raise RuntimeError("Synthetic response preparation failure")

    with pytest.raises(
        RuntimeError,
        match="Synthetic response preparation failure",
    ):
        create_request(
            runtime.request_input,
            authenticated_requester_id=runtime.identities[
                "requester"
            ].user_id,
            dependencies=runtime.creation_dependencies,
            prepare_response=reject_response,
        )

    with closing(database.get_connection()) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM requests"
        ).fetchone()[0] == 1

        assert connection.execute(
            "SELECT COUNT(*) FROM challenges"
        ).fetchone()[0] == 1

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []



@pytest.mark.parametrize(
    "use_idempotency_key,recovery_case",
    [
        (False, "baseline"),
        (True, "baseline"),
        (True, "concurrent"),
        (True, "reconstruction"),
        (True, "historical_false"),
        (True, "historical_none"),
        (True, "logout"),
    ],
)
@pytest.mark.parametrize(
    "response",
    ["SUPPORTS_REQUEST", "RAISES_CONCERN"],
)
def test_integrated_http_authoritative_acceptance(
    authoritative_request_runtime,
    monkeypatch,
    response,
    use_idempotency_key,
    recovery_case,
):
    import base64

    from datetime import datetime

    from fastapi.testclient import TestClient

    from app import credential_registry

    from app.corroboration_store import (
        get_verified_corroborations,
        get_accepted_corroborator_ids,
    )

    from app.corroboration_history_store import (
        get_corroboration_history,
        validate_corroboration_history,
    )

    from request_management.app.services.request_lifecycle_service import (
        get_waiting_timing_status,
    )

    from policy.services import eligibility_service

    from policy.midnight.policy_verifier import (
        NativePolicyVerifier,
    )

    from main import create_integrated_app

    runtime = authoritative_request_runtime

    request = runtime.request
    challenge = runtime.challenge
    credential = runtime.credential

    actor = runtime.identities["corroborator"]

    request_id = request["requestId"]

    def parse_time(value):
        if isinstance(value, datetime):
            return value

        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    # Use P2's actual timing contract.
    with database.transaction() as connection:
        timing = get_waiting_timing_status(
            request_id=request_id,
            connection=connection,
        )

    unlock_at = parse_time(
        timing["corroborationAvailableAt"]
    )

    expires_at = parse_time(challenge["expiresAt"])

    seconds = max(
        0,
        int((unlock_at - clock.now()).total_seconds()),
    )

    runtime.advance(seconds + 1)

    assert clock.now() < expires_at

    with database.transaction() as connection:
        timing = get_waiting_timing_status(
            request_id=request_id,
            connection=connection,
        )

        assert timing["corroborationAvailable"] is True
        assert get_verified_corroborations(
            request_id,
            connection=connection,
        ) == []

    encoded_proof = base64.b64encode(
        b"controlled-integrated-http-proof"
    ).decode("ascii")

    expected_context = {
        "circleId": runtime.circle_id,
        "requestId": request_id,
        "requestHash": request["requestHash"],
        "requesterId": request["requesterId"],
        "expectedSenderId": request["expectedSenderId"],
        "corroboratorId": actor.member_id,
        "deviceId": actor.device_id,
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
        "commitmentVersion": credential[
            "commitmentVersion"
        ],
        "credentialVersion": credential[
            "credentialVersion"
        ],
    }

    engine_calls = []

    class ControlledEngine:
        """Test boundary only; not genuine Midnight."""

        def verify(
            self,
            *,
            context,
            commitment,
            proof,
        ):
            assert context == expected_context

            assert commitment == credential[
                "credentialCommitment"
            ]

            assert proof == encoded_proof

            engine_calls.append(
                (dict(context), commitment, proof)
            )

            return "proof_integrated_http_controlled"

    native = NativePolicyVerifier(
        engine=ControlledEngine(),
        now=clock.now,
        credential_registry=credential_registry,
    )

    dependencies = eligibility_service.get_dependencies()

    monkeypatch.setattr(
        dependencies,
        "verifier",
        native,
    )

    assert dependencies.allowed_verification_modes == (
        frozenset({"REAL_MIDNIGHT"})
    )

    # Verify the actual membership contract before HTTP submission.
    from app import corroboration_service as corroboration_module

    with database.transaction() as connection:
        actual_member = corroboration_module.get_circle_member(
            circle_id=runtime.circle_id,
            user_id=actor.user_id,
            connection=connection,
        )

        assert actual_member is not None

        print("MEMBERSHIP STATUS:", actual_member["status"])
        print("MEMBERSHIP ROLES:", actual_member["roles"])
        print("MEMBERSHIP PERMISSIONS:", actual_member["permissions"])

        assert actual_member["status"] == "ACTIVE"
        assert actual_member["memberId"] == actor.member_id

    original_eligibility = (
        corroboration_module.require_eligible_corroborator
    )

    def traced_eligibility(*args, **kwargs):
        try:
            result = original_eligibility(*args, **kwargs)
        except Exception as exc:
            print(
                "PRELIMINARY ELIGIBILITY REJECTION:",
                type(exc).__name__,
                getattr(exc, "code", None),
                str(exc),
            )
            raise

        print("PRELIMINARY ELIGIBILITY: PASSED")
        return result

    monkeypatch.setattr(
        corroboration_module,
        "require_eligible_corroborator",
        traced_eligibility,
    )

    application = create_integrated_app(
        policy_service=eligibility_service,
        enable_account_corroboration=True,
    )

    body = {
        "response": response,
        "proof": {
            "proof": encoded_proof,
            "circle_id": runtime.circle_id,
            "action": "CORROBORATE",
            "request_id": request_id,
            "request_hash": request["requestHash"],
            "challenge_id": challenge["challengeId"],
            "challenge_commitment": challenge[
                "challengeCommitment"
            ],
            "policy_version": request["policyVersion"],
            "response": response,
        },
    }

    headers = {
        "Authorization": (
            "Bearer "
            + runtime.corroborator["accessToken"]
        ),
    }

    if use_idempotency_key:
        headers["Idempotency-Key"] = "integrated-http-test-0001"

    endpoint = f"/api/requests/{request_id}/corroborations"

    def submit(client, submitted_body=None, submitted_headers=None):
        return client.post(
            endpoint,
            json=body if submitted_body is None else submitted_body,
            headers=headers if submitted_headers is None else submitted_headers,
        )

    if recovery_case == "concurrent":
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        barrier = Barrier(4)

        def worker(index):
            with TestClient(application) as client:
                barrier.wait(timeout=30)
                return submit(client)

        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(worker, range(4)))

        print(
            "CONCURRENT HTTP STATUSES:",
            [item.status_code for item in results],
        )

        assert all(
            item.status_code == 200 for item in results
        ), [
            (item.status_code, item.text)
            for item in results
        ]

        result = results[0]

        assert all(
            item.json() == result.json()
            for item in results
        )

    else:
        with TestClient(application) as client:
            result = submit(client)

    assert result.status_code == 200, result.text

    assert result.headers["cache-control"] == "no-store"

    accepted = result.json()

    assert len(engine_calls) == 1

    evidence = accepted["evidence"]

    assert evidence["verified"] is True
    assert evidence["eligible"] is True

    payload = evidence["signedPayload"]

    assert payload["decision"] == "CORROBORATED"
    assert payload["response"] == response
    assert payload["requestId"] == request_id
    assert payload["requestHash"] == request["requestHash"]
    assert payload["corroboratorId"] == actor.member_id
    assert payload["deviceId"] == actor.device_id
    assert payload["requesterId"] == request["requesterId"]

    assert payload["expectedSenderId"] == (
        request["expectedSenderId"]
    )

    assert payload["challengeCommitment"] == (
        challenge["challengeCommitment"]
    )

    assert payload["expiresAt"] == challenge["expiresAt"]

    assert len(base64.b64decode(
        evidence["signature"],
        validate=True,
    )) == 64

    assert (
        parse_time(payload["signedAt"])
        <= parse_time(evidence["receivedAt"])
        <= parse_time(evidence["acceptedAt"])
        < expires_at
    )

    decision_id = evidence["policyDecisionId"]

    # Independently inspect committed database state.
    with database.transaction() as connection:

        rows = get_verified_corroborations(
            request_id,
            connection=connection,
        )

        assert rows == [evidence]

        accepted_ids = get_accepted_corroborator_ids(
            request_id,
            connection=connection,
        )

        assert set(accepted_ids) == {actor.member_id}

        history = get_corroboration_history(
            policy_decision_id=decision_id,
            connection=connection,
        )

        assert history is not None

        assert validate_corroboration_history(
            policy_decision_id=decision_id,
            signing_reference=history["signingReference"],
            acceptance_reference=history[
                "acceptanceReference"
            ],
            credential_reference=history[
                "credentialReference"
            ],
            connection=connection,
        ) is True

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert connection.in_transaction

    assert len(engine_calls) == 1

    from copy import deepcopy

    from policy.repositories import policy_repository

    submission_id = accepted["submissionId"]

    def committed_snapshot():
        with database.transaction() as connection:
            return (
                get_verified_corroborations(
                    request_id,
                    connection=connection,
                ),
                get_corroboration_history(
                    policy_decision_id=decision_id,
                    connection=connection,
                ),
                policy_repository.get_accepted_policy_decision_by_submission_id(
                    submission_id,
                    connection=connection,
                ),
                policy_repository.get_proof_by_submission_id(
                    submission_id,
                    connection=connection,
                ),
                connection.execute(
                    "SELECT COUNT(*) FROM "
                    "corroboration_submission_identities"
                ).fetchone()[0],
            )

    original_snapshot = committed_snapshot()

    assert original_snapshot[2] is not None
    assert original_snapshot[3] is not None

    if use_idempotency_key:
        assert original_snapshot[4] == 1
    else:
        assert original_snapshot[4] == 0

    if recovery_case == "reconstruction":
        application = create_integrated_app(
            policy_service=eligibility_service,
            enable_account_corroboration=True,
        )

        with TestClient(application) as client:
            recovered = submit(client)

        assert recovered.status_code == 200, recovered.text
        assert recovered.json() == accepted
        assert committed_snapshot() == original_snapshot
        assert len(engine_calls) == 1

        print("PASS: application reconstruction recovery")

    if recovery_case in ("historical_false", "historical_none"):
        validation_calls = []

        def invalid_history(**kwargs):
            validation_calls.append(kwargs["policy_decision_id"])

            if recovery_case == "historical_false":
                return False

            return None

        with monkeypatch.context() as controlled:
            from app import corroboration_history_store

            controlled.setattr(
                corroboration_history_store,
                "validate_corroboration_history",
                invalid_history,
            )

            with TestClient(application) as client:
                refused = submit(client)

            print(
                "INVALID HISTORICAL RECOVERY:",
                refused.status_code,
                refused.text,
            )

            assert refused.status_code >= 400
            assert validation_calls
            assert "evidence" not in refused.json()

        assert committed_snapshot() == original_snapshot

        with TestClient(application) as client:
            recovered = submit(client)

        assert recovered.status_code == 200, recovered.text
        assert recovered.json() == accepted

        print("PASS: historical validation fails closed")

    if recovery_case == "logout":
        accounts.logout_account(
            runtime.corroborator["accessToken"]
        )

        with TestClient(application) as client:
            refused = submit(client)

        assert refused.status_code == 401, refused.text
        assert "evidence" not in refused.json()
        assert committed_snapshot() == original_snapshot
        assert len(engine_calls) == 1

        print("PASS: revoked session cannot recover evidence")

    if recovery_case in (
        "baseline",
        "concurrent",
        "reconstruction",
    ):
        with TestClient(application) as client:
            repeated = submit(client)

            if use_idempotency_key:
                assert repeated.status_code == 200, repeated.text
                assert repeated.json() == accepted

                assert committed_snapshot() == original_snapshot

                conflicting = deepcopy(body)

                opposite = (
                    "RAISES_CONCERN"
                    if response == "SUPPORTS_REQUEST"
                    else "SUPPORTS_REQUEST"
                )

                conflicting["response"] = opposite
                conflicting["proof"]["response"] = opposite

                conflict = submit(
                    client,
                    submitted_body=conflicting,
                )

                assert conflict.status_code == 409, conflict.text
                assert "evidence" not in conflict.json()

                assert committed_snapshot() == original_snapshot

                new_headers = dict(headers)
                new_headers["Idempotency-Key"] = (
                    "integrated-http-test-0002"
                )

                duplicate = submit(
                    client,
                    submitted_headers=new_headers,
                )

                print(
                    "NEW KEY DUPLICATE:",
                    duplicate.status_code,
                    duplicate.text,
                )

                assert duplicate.status_code == 409
                assert "evidence" not in duplicate.json()

                unkeyed_headers = dict(headers)
                unkeyed_headers.pop("Idempotency-Key")

                duplicate = submit(
                    client,
                    submitted_headers=unkeyed_headers,
                )

                assert duplicate.status_code == 409, duplicate.text
                assert "evidence" not in duplicate.json()

            else:
                assert repeated.status_code == 409, repeated.text
                assert "evidence" not in repeated.json()

        # A rejected new keyed submission may reserve an identity.
        # Original accepted evidence, policy and proof must not change.

        assert committed_snapshot()[:4] == original_snapshot[:4]

        print("PASS: duplicate acceptance restrictions")

    assert len(engine_calls) == 1

    with database.transaction() as connection:
        assert get_verified_corroborations(
            request_id,
            connection=connection,
        ) == [evidence]

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

    print("RECOVERY CASE:", recovery_case)
    print("PASS: original accepted evidence preserved")
    print("PASS: no repeated proof verification")

    print("PASS: authoritative HTTP acceptance", response)
    print("PASS: actual account authentication")
    print("PASS: persisted request and challenge")
    print("PASS: actual credential registry")
    print("PASS: native policy orchestration")
    print("PASS: persisted signed evidence")
    print("PASS: historical reference validation")
    print("PASS: committed database integrity")
