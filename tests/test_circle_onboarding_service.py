"""Circle creation and creator bootstrap regression tests."""

import sqlite3

from contextlib import closing
from datetime import timedelta

import pytest

from app import database, clock
from app import account_service as accounts
from app import device_onboarding_service as onboarding
from app import circle_onboarding_service as circles
from app import circle_device_trust as trust
from app import device_registry
from app import membership_service
from app import account_identity_service as identity


PASSWORD = "Synthetic-Circle-Test-Password"


@pytest.fixture
def circle_db(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "circle-creation-test.db",
    )

    monkeypatch.delenv(
        "DEEPPROOF_DEMO_AUTH",
        raising=False,
    )

    database.initialize_database()

    current_time = [clock.now()]

    monkeypatch.setattr(
        clock,
        "now",
        lambda: current_time[0],
    )

    def advance():
        current_time[0] += timedelta(seconds=10)

    return advance


def new_account(
    email="circle-owner@example.test",
):
    accounts.register_account(
        full_name="Synthetic Circle Owner",
        email=email,
        password=PASSWORD,
        confirm_password=PASSWORD,
    )

    return accounts.login_account(
        email=email,
        password=PASSWORD,
    )


def new_device(
    email="circle-owner@example.test",
):
    account = new_account(email)

    return onboarding.register_account_device(
        token=account["accessToken"],
        device_name="Synthetic Test Phone",
        device_type="mobile",
    )


def create_test_circle(
    advance,
    name="Test Family",
    email="circle-owner@example.test",
):
    device = new_device(email)

    advance()

    result = circles.create_circle(
        token=device["accessToken"],
        circle_name=name,
    )

    return device, result


def test_creator_circle_created(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    circle = result["circle"]

    assert circle["circleId"].startswith(
        "circle_"
    )

    assert circle["circleName"] == "Test Family"

    assert circle["createdByUserId"] == device["ownerId"]

    assert result["membership"]["status"] == "ACTIVE"


def test_creator_receives_administrator_permissions(
    circle_db,
):
    _, result = create_test_circle(
        circle_db
    )

    member = result["membership"]

    assert set(member["roles"]) == {
        "MEMBER",
        "CIRCLE_ADMIN",
    }

    assert set(member["permissions"]) == (
        membership_service.ADMIN_PERMISSIONS
    )


def test_creator_initial_device_activated(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    assert device_registry.get_device_by_id(
        device["deviceId"]
    )["status"] == "ACTIVE"

    resolved = result["identity"]

    assert resolved["deviceId"] == device["deviceId"]

    assert resolved["circleTrustStatus"] == "TRUSTED"

    assert resolved["verificationAccessGranted"] is True


def test_creator_membership_history_recorded(circle_db):
    _, result = create_test_circle(
        circle_db
    )

    member = result["membership"]

    history = membership_service.get_membership_history(
        member["memberId"]
    )

    assert len(history) == 1

    assert history[0]["membership"] == member

    assert history[0]["effectiveAt"] == (
        member["joinedAt"]
    )


def test_creator_device_history_preserved(circle_db):
    device = new_device()

    before = device_registry.get_device_trust_history(
        device["deviceId"]
    )

    circle_db()

    result = circles.create_circle(
        token=device["accessToken"],
        circle_name="Test Family",
    )

    after = device_registry.get_device_trust_history(
        device["deviceId"]
    )

    assert after[:-1] == before

    assert after[-1]["previous_status"] == (
        "SUSPENDED"
    )

    assert after[-1]["new_status"] == "ACTIVE"

    circle_history = trust.get_circle_device_trust_history(
        result["circle"]["circleId"],
        device["deviceId"],
    )

    assert len(circle_history) == 1

    assert circle_history[0]["newStatus"] == "TRUSTED"


def test_creator_session_resolves_circle(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    session = accounts.get_account_session(
        device["accessToken"]
    )

    assert session["circleId"] == (
        result["circle"]["circleId"]
    )

    assert session["memberId"] == (
        result["membership"]["memberId"]
    )

    assert session["verificationAccessGranted"] is True


def test_account_only_cannot_create_circle(circle_db):
    account = new_account()

    with pytest.raises(accounts.AccountError) as exc:
        circles.create_circle(
            token=account["accessToken"],
            circle_name="Test Family",
        )

    assert exc.value.status_code == 403


def test_duplicate_circle_creation_refused(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    circle_db()

    with pytest.raises(accounts.AccountError) as exc:
        circles.create_circle(
            token=device["accessToken"],
            circle_name="Second Family",
        )

    assert exc.value.code == "ACTIVE_CIRCLE_EXISTS"

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM circles"
        ).fetchone()[0] == 1

    resolved = identity.resolve_account_identity(
        token=device["accessToken"]
    )

    assert resolved["circleId"] == (
        result["circle"]["circleId"]
    )


@pytest.mark.parametrize(
    "name",
    ["", "   ", "A" * 101, "Invalid\nName", None],
)
def test_invalid_circle_name_refused(circle_db, name):
    device = new_device()

    circle_db()

    with pytest.raises(accounts.AccountError) as exc:
        circles.create_circle(
            token=device["accessToken"],
            circle_name=name,
        )

    assert exc.value.code == "INVALID_CIRCLE_NAME"


def test_circle_name_normalized(circle_db):
    _, result = create_test_circle(
        circle_db,
        name="  Test Family  ",
    )

    assert result["circle"]["circleName"] == "Test Family"


def test_independent_accounts_create_separate_circles(
    circle_db,
):
    first_device, first = create_test_circle(
        circle_db,
        email="first@example.test",
    )

    second_device, second = create_test_circle(
        circle_db,
        email="second@example.test",
    )

    assert first["circle"]["circleId"] != (
        second["circle"]["circleId"]
    )

    assert first_device["ownerId"] != (
        second_device["ownerId"]
    )

    with pytest.raises(accounts.AccountError) as exc:
        identity.require_verification_identity(
            token=first_device["accessToken"],
            circle_id=second["circle"]["circleId"],
        )

    assert exc.value.code == (
        "ACTIVE_MEMBERSHIP_REQUIRED"
    )


def test_compromised_device_cannot_create_circle(
    circle_db,
):
    device = new_device()

    circle_db()

    onboarding.report_account_device_compromised(
        token=device["accessToken"],
        device_id=device["deviceId"],
    )

    circle_db()

    with pytest.raises(accounts.AccountError) as exc:
        circles.create_circle(
            token=device["accessToken"],
            circle_name="Test Family",
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_creator_activation_failure_rolls_back_circle(
    circle_db,
):
    device = new_device()

    circle_db()

    with database.transaction() as conn:
        conn.execute(
            """
            CREATE TRIGGER test_circle_activation_failure
            BEFORE UPDATE OF trust_status ON devices
            WHEN NEW.trust_status = 'active'
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Synthetic activation failure'
                );
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        circles.create_circle(
            token=device["accessToken"],
            circle_name="Test Family",
        )

    with closing(database.get_connection()) as conn:
        for table in (
            "circles",
            "circle_members",
            "member_roles",
            "member_permissions",
            "membership_history",
            "circle_device_trust",
            "circle_device_trust_history",
        ):
            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

    assert device_registry.get_device_by_id(
        device["deviceId"]
    )["status"] == "SUSPENDED"

    resolved = identity.resolve_account_identity(
        token=device["accessToken"]
    )

    assert resolved["circleId"] is None
    assert resolved["verificationAccessGranted"] is False


def test_circle_creation_refuses_demo_mode(
    circle_db,
    monkeypatch,
):
    device = new_device()

    circle_db()

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.create_circle(
            token=device["accessToken"],
            circle_name="Test Family",
        )

    assert exc.value.code == "ACCOUNT_MODE_UNAVAILABLE"


def test_concurrent_circle_creation_only_one_succeeds(
    circle_db,
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    device = new_device()

    circle_db()

    barrier = Barrier(2)

    def attempt(number):
        barrier.wait(timeout=10)

        try:
            return circles.create_circle(
                token=device["accessToken"],
                circle_name=f"Family {number}",
            )

        except accounts.AccountError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                attempt,
                (1, 2),
            )
        )

    successes = [
        result
        for result in results
        if isinstance(result, dict)
    ]

    failures = [
        result
        for result in results
        if isinstance(result, str)
    ]

    assert len(successes) == 1

    assert failures == ["ACTIVE_CIRCLE_EXISTS"]

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM circles"
        ).fetchone()[0] == 1


def issue_test_invitation(device, result):
    return circles.create_circle_invitation(
        token=device["accessToken"],
        circle_id=result["circle"]["circleId"],
    )


def test_create_circle_invitation(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    invitation = issue_test_invitation(
        device,
        result,
    )

    assert invitation["invitationId"].startswith(
        "inv_"
    )

    assert invitation["circleId"] == (
        result["circle"]["circleId"]
    )

    assert invitation["status"] == "ISSUED"

    assert len(invitation["invitationCode"]) == 43


def test_invitation_expiry_is_24_hours(circle_db):
    from datetime import datetime

    device, result = create_test_circle(
        circle_db
    )

    invitation = issue_test_invitation(
        device,
        result,
    )

    created = datetime.fromisoformat(
        invitation["createdAt"].replace("Z", "+00:00")
    )

    expires = datetime.fromisoformat(
        invitation["expiresAt"].replace("Z", "+00:00")
    )

    assert expires - created == timedelta(hours=24)


def test_invitation_stores_hash_not_plaintext(circle_db):
    import hashlib

    device, result = create_test_circle(
        circle_db
    )

    invitation = issue_test_invitation(
        device,
        result,
    )

    code = invitation["invitationCode"]

    expected_hash = hashlib.sha256(
        code.encode("ascii")
    ).hexdigest()

    with closing(database.get_connection()) as conn:
        row = conn.execute(
            """
            SELECT *
            FROM circle_invitations
            WHERE invitation_id = ?
            """,
            (invitation["invitationId"],),
        ).fetchone()

    assert row["code_hash"] == expected_hash

    assert code not in str(dict(row))

    assert row["consumed_at"] is None
    assert row["consumed_by_user_id"] is None
    assert row["revoked_at"] is None

    assert row["created_by_member_id"] == (
        result["membership"]["memberId"]
    )


def test_invitation_codes_are_unique(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    first = issue_test_invitation(
        device,
        result,
    )

    second = issue_test_invitation(
        device,
        result,
    )

    assert first["invitationId"] != (
        second["invitationId"]
    )

    assert first["invitationCode"] != (
        second["invitationCode"]
    )


def test_account_only_cannot_issue_invitation(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    fresh_session = accounts.login_account(
        email="circle-owner@example.test",
        password=PASSWORD,
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.create_circle_invitation(
            token=fresh_session["accessToken"],
            circle_id=result["circle"]["circleId"],
        )

    assert exc.value.code == "DEVICE_REQUIRED"


def test_other_circle_invitation_refused(circle_db):
    first_device, first = create_test_circle(
        circle_db,
        email="first@example.test",
    )

    _, second = create_test_circle(
        circle_db,
        email="second@example.test",
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.create_circle_invitation(
            token=first_device["accessToken"],
            circle_id=second["circle"]["circleId"],
        )

    assert exc.value.code == (
        "ACTIVE_MEMBERSHIP_REQUIRED"
    )


def test_invitation_requires_invite_permission(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    member = result["membership"]

    circle_db()

    stamp = clock.format_timestamp(
        clock.now()
    )

    with database.transaction() as conn:
        conn.execute(
            """
            DELETE FROM member_permissions
            WHERE member_id = ?
              AND permission = 'INVITE_MEMBER'
            """,
            (member["memberId"],),
        )

        conn.execute(
            """
            UPDATE circle_members
            SET updated_at = ?
            WHERE member_id = ?
            """,
            (
                stamp,
                member["memberId"],
            ),
        )

        membership_service._save_snapshot(
            conn,
            member["memberId"],
            stamp,
            "Synthetic permission removal",
        )

    with pytest.raises(accounts.AccountError) as exc:
        issue_test_invitation(
            device,
            result,
        )

    assert exc.value.code == (
        "CIRCLE_PERMISSION_REQUIRED"
    )


def test_compromised_device_cannot_issue_invitation(
    circle_db,
):
    device, result = create_test_circle(
        circle_db
    )

    circle_db()

    onboarding.report_account_device_compromised(
        token=device["accessToken"],
        device_id=device["deviceId"],
    )

    with pytest.raises(accounts.AccountError) as exc:
        issue_test_invitation(
            device,
            result,
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_invitation_uses_real_account_clock(
    circle_db,
    monkeypatch,
):
    device, result = create_test_circle(
        circle_db
    )

    real_time = accounts._now()

    monkeypatch.setattr(
        accounts,
        "_now",
        lambda: real_time,
    )

    invitation = issue_test_invitation(
        device,
        result,
    )

    assert invitation["createdAt"] == (
        accounts._stamp(real_time)
    )

    circle_db()
    circle_db()

    second = issue_test_invitation(
        device,
        result,
    )

    assert second["createdAt"] == (
        invitation["createdAt"]
    )

    assert second["expiresAt"] == (
        invitation["expiresAt"]
    )


@pytest.mark.parametrize(
    "code",
    [
        "",
        "short-code",
        "A" * 44,
        "!" * 43,
        None,
    ],
)
def test_invalid_invitation_code_format(code):
    with pytest.raises(accounts.AccountError) as exc:
        circles._invitation_code_hash(code)

    assert exc.value.code == "INVALID_INVITATION"


@pytest.fixture
def invitation_env(circle_db):
    admin, result = create_test_circle(
        circle_db
    )

    invitation = issue_test_invitation(
        admin,
        result,
    )

    applicant = new_device(
        "applicant@example.test"
    )

    circle_db()

    return admin, result, invitation, applicant


def accept_test_invitation(
    env,
    token=None,
    code=None,
):
    _, _, invitation, applicant = env

    return circles.accept_circle_invitation(
        token=(
            applicant["accessToken"]
            if token is None
            else token
        ),
        invitation_code=(
            invitation["invitationCode"]
            if code is None
            else code
        ),
    )


def get_invitation_row(invitation_id):
    with closing(database.get_connection()) as conn:
        row = conn.execute(
            """
            SELECT *
            FROM circle_invitations
            WHERE invitation_id = ?
            """,
            (invitation_id,),
        ).fetchone()

        return dict(row)


def test_accept_invitation_creates_application(
    invitation_env,
):
    _, result, invitation, applicant = invitation_env

    accepted = accept_test_invitation(
        invitation_env
    )

    application = accepted["application"]

    assert application["applicationId"].startswith(
        "application_"
    )

    assert application["circleId"] == (
        result["circle"]["circleId"]
    )

    assert application["invitationId"] == (
        invitation["invitationId"]
    )

    assert application["userId"] == applicant["ownerId"]

    assert application["deviceId"] == applicant["deviceId"]

    assert application["status"] == "PENDING_APPROVAL"

    assert application["decidedAt"] is None

    assert application["approvedMemberId"] is None

    assert accepted["verificationAccessGranted"] is False


def test_acceptance_consumes_invitation(invitation_env):
    _, _, invitation, applicant = invitation_env

    accepted = accept_test_invitation(
        invitation_env
    )

    row = get_invitation_row(
        invitation["invitationId"]
    )

    assert row["consumed_at"] == (
        accepted["application"]["submittedAt"]
    )

    assert row["consumed_by_user_id"] == (
        applicant["ownerId"]
    )

    assert row["revoked_at"] is None


def test_acceptance_does_not_grant_membership_or_trust(
    invitation_env,
):
    _, result, _, applicant = invitation_env

    accept_test_invitation(
        invitation_env
    )

    circle_id = result["circle"]["circleId"]

    assert membership_service.get_circle_member(
        circle_id,
        applicant["ownerId"],
    ) is None

    assert trust.get_circle_device_trust(
        circle_id,
        applicant["deviceId"],
    ) is None

    assert device_registry.get_device_by_id(
        applicant["deviceId"]
    )["status"] == "SUSPENDED"

    resolved = identity.resolve_account_identity(
        token=applicant["accessToken"],
    )

    assert resolved["verificationAccessGranted"] is False

    with pytest.raises(accounts.AccountError):
        identity.require_verification_identity(
            token=applicant["accessToken"],
            circle_id=circle_id,
        )


def test_consumed_invitation_cannot_be_reused(
    invitation_env,
):
    accept_test_invitation(
        invitation_env
    )

    other = new_device(
        "other-applicant@example.test"
    )

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env,
            token=other["accessToken"],
        )

    assert exc.value.code == "INVALID_INVITATION"


def test_unknown_invitation_refused(invitation_env):
    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env,
            code="A" * 43,
        )

    assert exc.value.code == "INVALID_INVITATION"


def test_expired_invitation_refused_at_boundary(
    invitation_env,
    monkeypatch,
):
    from datetime import datetime

    _, _, invitation, applicant = invitation_env

    expiry = datetime.fromisoformat(
        invitation["expiresAt"].replace("Z", "+00:00")
    )

    monkeypatch.setattr(
        accounts,
        "_now",
        lambda: expiry,
    )

    fresh = accounts.login_account(
        email="applicant@example.test",
        password=PASSWORD,
    )

    bound = onboarding.bind_existing_account_device(
        token=fresh["accessToken"],
        device_id=applicant["deviceId"],
        device_credential=applicant[
            "deviceRecognitionCredential"
        ],
    )

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env,
            token=bound["accessToken"],
        )

    assert exc.value.code == "INVALID_INVITATION"

    row = get_invitation_row(
        invitation["invitationId"]
    )

    assert row["consumed_at"] is None


def test_revoked_invitation_refused(invitation_env):
    _, _, invitation, _ = invitation_env

    with database.transaction() as conn:
        conn.execute(
            """
            UPDATE circle_invitations
            SET revoked_at = ?
            WHERE invitation_id = ?
            """,
            (
                accounts._stamp(accounts._now()),
                invitation["invitationId"],
            ),
        )

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env
        )

    assert exc.value.code == "INVALID_INVITATION"


def test_account_only_cannot_accept_invitation(
    invitation_env,
):
    fresh = accounts.login_account(
        email="applicant@example.test",
        password=PASSWORD,
    )

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env,
            token=fresh["accessToken"],
        )

    assert exc.value.status_code == 403


def test_existing_circle_member_cannot_accept(
    invitation_env,
):
    admin, _, invitation, _ = invitation_env

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env,
            token=admin["accessToken"],
        )

    assert exc.value.code == "ACTIVE_CIRCLE_EXISTS"

    row = get_invitation_row(
        invitation["invitationId"]
    )

    assert row["consumed_at"] is None


def test_second_pending_application_refused(
    invitation_env,
):
    admin, result, _, applicant = invitation_env

    accept_test_invitation(
        invitation_env
    )

    second = issue_test_invitation(
        admin,
        result,
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.accept_circle_invitation(
            token=applicant["accessToken"],
            invitation_code=second["invitationCode"],
        )

    assert exc.value.code == (
        "MEMBERSHIP_APPLICATION_PENDING"
    )

    row = get_invitation_row(
        second["invitationId"]
    )

    assert row["consumed_at"] is None


def test_pending_applicant_cannot_create_circle(
    invitation_env,
):
    _, _, _, applicant = invitation_env

    accept_test_invitation(
        invitation_env
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.create_circle(
            token=applicant["accessToken"],
            circle_name="Another Family",
        )

    assert exc.value.code == (
        "MEMBERSHIP_APPLICATION_PENDING"
    )


def test_compromised_applicant_cannot_accept(
    invitation_env,
    circle_db,
):
    _, _, invitation, applicant = invitation_env

    circle_db()

    onboarding.report_account_device_compromised(
        token=applicant["accessToken"],
        device_id=applicant["deviceId"],
    )

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env
        )

    assert exc.value.code == "UNAUTHENTICATED"

    assert get_invitation_row(
        invitation["invitationId"]
    )["consumed_at"] is None


def test_invitation_issuer_permission_removed(
    invitation_env,
    circle_db,
):
    _, result, invitation, _ = invitation_env

    member_id = result["membership"]["memberId"]

    circle_db()

    stamp = clock.format_timestamp(
        clock.now()
    )

    with database.transaction() as conn:
        conn.execute(
            """
            DELETE FROM member_permissions
            WHERE member_id = ?
              AND permission = 'INVITE_MEMBER'
            """,
            (member_id,),
        )

        conn.execute(
            """
            UPDATE circle_members
            SET updated_at = ?
            WHERE member_id = ?
            """,
            (stamp, member_id),
        )

        membership_service._save_snapshot(
            conn,
            member_id,
            stamp,
            "Synthetic invitation permission removal",
        )

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env
        )

    assert exc.value.code == "INVALID_INVITATION"

    assert get_invitation_row(
        invitation["invitationId"]
    )["consumed_at"] is None


def test_application_insert_failure_rolls_back_consumption(
    invitation_env,
):
    _, _, invitation, _ = invitation_env

    with database.transaction() as conn:
        conn.execute(
            """
            CREATE TRIGGER test_application_insert_failure
            BEFORE INSERT ON membership_applications
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Synthetic application insertion failure'
                );
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        accept_test_invitation(
            invitation_env
        )

    row = get_invitation_row(
        invitation["invitationId"]
    )

    assert row["consumed_at"] is None
    assert row["consumed_by_user_id"] is None

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM membership_applications"
        ).fetchone()[0] == 0


def test_concurrent_invitation_consumption_only_one_succeeds(
    invitation_env,
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    _, _, invitation, applicant = invitation_env

    other = new_device(
        "concurrent-applicant@example.test"
    )

    barrier = Barrier(2)

    def attempt(token):
        barrier.wait(timeout=10)

        try:
            return circles.accept_circle_invitation(
                token=token,
                invitation_code=invitation["invitationCode"],
            )

        except accounts.AccountError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                attempt,
                (
                    applicant["accessToken"],
                    other["accessToken"],
                ),
            )
        )

    successes = [
        value
        for value in results
        if isinstance(value, dict)
    ]

    failures = [
        value
        for value in results
        if isinstance(value, str)
    ]

    assert len(successes) == 1

    assert failures == ["INVALID_INVITATION"]

    with closing(database.get_connection()) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM membership_applications"
        ).fetchone()[0] == 1

    row = get_invitation_row(
        invitation["invitationId"]
    )

    assert row["consumed_by_user_id"] == (
        successes[0]["application"]["userId"]
    )


def test_acceptance_response_does_not_expose_secrets(
    invitation_env,
):
    _, _, invitation, applicant = invitation_env

    accepted = accept_test_invitation(
        invitation_env
    )

    response_text = str(accepted)

    for secret in (
        invitation["invitationCode"],
        applicant["accessToken"],
        applicant["deviceRecognitionCredential"],
    ):
        assert secret not in response_text

    assert "code_hash" not in response_text
    assert "private_key" not in response_text


def test_invitation_acceptance_refuses_demo_mode(
    invitation_env,
    monkeypatch,
):
    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env
        )

    assert exc.value.code == "ACCOUNT_MODE_UNAVAILABLE"


@pytest.fixture
def application_env(invitation_env):
    accepted = accept_test_invitation(
        invitation_env
    )

    return invitation_env, accepted["application"]


def decide_test_application(
    env,
    decision="APPROVE",
    token=None,
    circle_id=None,
    application_id=None,
    expected_updated_at=None,
):
    invitation_env, application = env

    administrator, result, _, _ = invitation_env

    return circles.decide_membership_application(
        token=(
            administrator["accessToken"]
            if token is None else token
        ),
        circle_id=(
            result["circle"]["circleId"]
            if circle_id is None else circle_id
        ),
        application_id=(
            application["applicationId"]
            if application_id is None else application_id
        ),
        decision=decision,
        expected_updated_at=(
            application["updatedAt"]
            if expected_updated_at is None
            else expected_updated_at
        ),
    )


def test_membership_application_approved(
    application_env,
    circle_db,
):
    invitation_env, application = application_env

    _, _, _, applicant = invitation_env

    circle_db()

    approved = decide_test_application(
        application_env
    )

    result = approved["application"]

    assert result["applicationId"] == (
        application["applicationId"]
    )

    assert result["status"] == "APPROVED"

    assert result["approvedMemberId"] is not None

    assert result["decidedAt"] is not None

    member = approved["membership"]

    assert member["status"] == "ACTIVE"

    assert member["userId"] == applicant["ownerId"]

    assert member["memberId"] == (
        result["approvedMemberId"]
    )

    assert approved["verificationAccessGranted"] is False


def test_approved_member_has_no_admin_privileges(
    application_env,
):
    approved = decide_test_application(
        application_env
    )

    member = approved["membership"]

    assert member["roles"] == ["MEMBER"]

    assert member["permissions"] == []


def test_membership_approval_preserves_history(
    application_env,
):
    approved = decide_test_application(
        application_env
    )

    member = approved["membership"]

    history = membership_service.get_membership_history(
        member["memberId"]
    )

    assert len(history) == 1

    assert history[0]["membership"] == member

    assert history[0]["reason"] == (
        "Approved membership application"
    )


def test_membership_approval_does_not_trust_device(
    application_env,
):
    invitation_env, _ = application_env

    _, result, _, applicant = invitation_env

    decide_test_application(
        application_env
    )

    circle_id = result["circle"]["circleId"]

    assert device_registry.get_device_by_id(
        applicant["deviceId"]
    )["status"] == "SUSPENDED"

    assert trust.get_circle_device_trust(
        circle_id,
        applicant["deviceId"],
    ) is None

    resolved = identity.resolve_account_identity(
        token=applicant["accessToken"],
    )

    assert resolved["membershipStatus"] == "ACTIVE"

    assert resolved["verificationAccessGranted"] is False


def test_membership_application_rejected(
    application_env,
):
    invitation_env, _ = application_env

    _, result, _, applicant = invitation_env

    rejected = decide_test_application(
        application_env,
        decision="REJECT",
    )

    assert rejected["application"]["status"] == (
        "REJECTED"
    )

    assert rejected["application"]["approvedMemberId"] is None

    assert rejected["membership"] is None

    assert membership_service.get_circle_member(
        result["circle"]["circleId"],
        applicant["ownerId"],
    ) is None

    assert rejected["verificationAccessGranted"] is False


def test_rejected_application_requires_new_invitation(
    application_env,
):
    invitation_env, first = application_env

    admin, result, _, applicant = invitation_env

    rejected = decide_test_application(
        application_env,
        decision="REJECT",
    )

    with pytest.raises(accounts.AccountError) as exc:
        accept_test_invitation(
            invitation_env
        )

    assert exc.value.code == "INVALID_INVITATION"

    second_invitation = issue_test_invitation(
        admin,
        result,
    )

    accepted = circles.accept_circle_invitation(
        token=applicant["accessToken"],
        invitation_code=second_invitation["invitationCode"],
    )

    second = accepted["application"]

    assert second["status"] == "PENDING_APPROVAL"

    assert second["applicationId"] != first["applicationId"]

    with closing(database.get_connection()) as conn:
        previous = circles._get_application(
            conn,
            rejected["application"]["applicationId"],
        )

        assert previous["status"] == "REJECTED"


def test_duplicate_membership_decision_refused(
    application_env,
):
    decide_test_application(
        application_env
    )

    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env,
            decision="REJECT",
        )

    assert exc.value.code == (
        "MEMBERSHIP_APPLICATION_CONFLICT"
    )


def test_stale_membership_application_version_refused(
    application_env,
):
    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env,
            expected_updated_at="stale-version",
        )

    assert exc.value.code == (
        "MEMBERSHIP_APPLICATION_CONFLICT"
    )


def test_invalid_membership_decision_refused(
    application_env,
):
    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env,
            decision="INVALID",
        )

    assert exc.value.code == (
        "INVALID_MEMBERSHIP_DECISION"
    )


def test_applicant_cannot_approve_own_membership(
    application_env,
):
    invitation_env, _ = application_env

    _, _, _, applicant = invitation_env

    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env,
            token=applicant["accessToken"],
        )

    assert exc.value.status_code == 403


def test_other_circle_admin_cannot_approve_application(
    application_env,
    circle_db,
):
    other, result = create_test_circle(
        circle_db,
        email="other-admin@example.test",
    )

    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env,
            token=other["accessToken"],
            circle_id=result["circle"]["circleId"],
        )

    assert exc.value.code == "APPLICATION_NOT_FOUND"


def test_unknown_membership_application_refused(
    application_env,
):
    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env,
            application_id="application_unknown",
        )

    assert exc.value.code == "APPLICATION_NOT_FOUND"


def test_compromised_applicant_cannot_be_approved(
    application_env,
    circle_db,
):
    invitation_env, _ = application_env

    _, _, _, applicant = invitation_env

    circle_db()

    onboarding.report_account_device_compromised(
        token=applicant["accessToken"],
        device_id=applicant["deviceId"],
    )

    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env
        )

    assert exc.value.code == (
        "APPLICANT_DEVICE_UNAVAILABLE"
    )

    rejected = decide_test_application(
        application_env,
        decision="REJECT",
    )

    assert rejected["application"]["status"] == "REJECTED"


def test_membership_decision_requires_admin_permission(
    application_env,
    circle_db,
):
    invitation_env, _ = application_env

    _, result, _, _ = invitation_env

    member_id = result["membership"]["memberId"]

    circle_db()

    stamp = clock.format_timestamp(
        clock.now()
    )

    with database.transaction() as conn:
        conn.execute(
            """
            DELETE FROM member_permissions
            WHERE member_id = ?
              AND permission = 'APPROVE_MEMBERSHIP'
            """,
            (member_id,),
        )

        conn.execute(
            """
            UPDATE circle_members
            SET updated_at = ?
            WHERE member_id = ?
            """,
            (stamp, member_id),
        )

        membership_service._save_snapshot(
            conn,
            member_id,
            stamp,
            "Synthetic approval permission removal",
        )

    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env
        )

    assert exc.value.code == (
        "CIRCLE_PERMISSION_REQUIRED"
    )


def test_compromised_admin_cannot_approve_membership(
    application_env,
    circle_db,
):
    invitation_env, _ = application_env

    admin, _, _, _ = invitation_env

    circle_db()

    onboarding.report_account_device_compromised(
        token=admin["accessToken"],
        device_id=admin["deviceId"],
    )

    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_membership_decision_failure_rolls_back_creation(
    application_env,
):
    invitation_env, application = application_env

    _, result, _, applicant = invitation_env

    with database.transaction() as conn:
        conn.execute(
            """
            CREATE TRIGGER test_membership_decision_failure
            BEFORE UPDATE ON membership_applications
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Synthetic membership decision failure'
                );
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        decide_test_application(
            application_env
        )

    assert membership_service.get_circle_member(
        result["circle"]["circleId"],
        applicant["ownerId"],
    ) is None

    with closing(database.get_connection()) as conn:
        pending = circles._get_application(
            conn,
            application["applicationId"],
        )

        assert pending["status"] == "PENDING_APPROVAL"

        assert pending["approved_member_id"] is None

        assert conn.execute(
            "SELECT COUNT(*) FROM membership_history"
        ).fetchone()[0] == 1

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []


def test_concurrent_membership_decisions_only_one_succeeds(
    application_env,
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    barrier = Barrier(2)

    def attempt():
        barrier.wait(timeout=10)

        try:
            return decide_test_application(
                application_env
            )

        except accounts.AccountError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(attempt)
        second = executor.submit(attempt)

        results = [
            first.result(timeout=30),
            second.result(timeout=30),
        ]

    successes = [
        value
        for value in results
        if isinstance(value, dict)
    ]

    failures = [
        value
        for value in results
        if isinstance(value, str)
    ]

    assert len(successes) == 1

    assert failures == [
        "MEMBERSHIP_APPLICATION_CONFLICT"
    ]


def test_complete_membership_and_device_approval(
    application_env,
    circle_db,
):
    from app import device_approval_service as approvals

    invitation_env, _ = application_env

    admin, result, _, applicant = invitation_env

    circle_id = result["circle"]["circleId"]

    circle_db()

    membership_result = decide_test_application(
        application_env
    )

    assert membership_result["application"]["status"] == (
        "APPROVED"
    )

    before = identity.resolve_account_identity(
        token=applicant["accessToken"],
    )

    assert before["verificationAccessGranted"] is False

    circle_db()

    pending = approvals.request_device_approval(
        token=applicant["accessToken"],
        circle_id=circle_id,
    )

    assert pending["status"] == "PENDING_APPROVAL"

    circle_db()

    accepted = approvals.decide_device_approval(
        token=admin["accessToken"],
        circle_id=circle_id,
        device_id=applicant["deviceId"],
        decision="APPROVE",
        expected_updated_at=pending["updatedAt"],
    )

    assert accepted["status"] == "TRUSTED"

    after = identity.require_verification_identity(
        token=applicant["accessToken"],
        circle_id=circle_id,
    )

    assert after["membershipStatus"] == "ACTIVE"

    assert after["deviceStatus"] == "ACTIVE"

    assert after["circleTrustStatus"] == "TRUSTED"

    assert after["verificationAccessGranted"] is True


def test_membership_decision_refuses_demo_mode(
    application_env,
    monkeypatch,
):
    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    with pytest.raises(accounts.AccountError) as exc:
        decide_test_application(
            application_env
        )

    assert exc.value.code == "ACCOUNT_MODE_UNAVAILABLE"


def test_onboarding_status_account_only(circle_db):
    new_device("account-only@example.test")

    session = accounts.login_account(
        email="account-only@example.test",
        password=PASSWORD,
    )

    status = circles.get_onboarding_status(
        token=session["accessToken"],
    )

    assert status["state"] == (
        "DEVICE_REGISTRATION_REQUIRED"
    )

    assert status["canCreateCircle"] is False
    assert status["canJoinCircle"] is False
    assert status["verificationAccessGranted"] is False


def test_onboarding_status_registered_device(circle_db):
    device = new_device(
        "registered@example.test"
    )

    status = circles.get_onboarding_status(
        token=device["accessToken"],
    )

    assert status["state"] == "CIRCLE_REQUIRED"

    assert status["circle"] is None
    assert status["membership"] is None
    assert status["canCreateCircle"] is True
    assert status["canJoinCircle"] is True
    assert status["verificationAccessGranted"] is False


def test_onboarding_status_circle_creator(circle_db):
    device, result = create_test_circle(
        circle_db
    )

    status = circles.get_onboarding_status(
        token=device["accessToken"],
    )

    assert status["state"] == "VERIFICATION_READY"

    assert status["circle"]["circleId"] == (
        result["circle"]["circleId"]
    )

    assert status["membership"]["memberId"] == (
        result["membership"]["memberId"]
    )

    assert status["canCreateCircle"] is False
    assert status["canJoinCircle"] is False
    assert status["verificationAccessGranted"] is True


def test_onboarding_status_pending_membership(
    application_env,
):
    env, application = application_env
    _, result, _, applicant = env

    status = circles.get_onboarding_status(
        token=applicant["accessToken"],
    )

    assert status["state"] == "MEMBERSHIP_PENDING"

    assert status["membershipApplication"] == application

    assert status["applicationCircle"]["circleId"] == (
        result["circle"]["circleId"]
    )

    assert status["circle"] is None
    assert status["membership"] is None
    assert status["canCreateCircle"] is False
    assert status["canJoinCircle"] is False
    assert status["verificationAccessGranted"] is False


def test_onboarding_status_rejected_membership(
    application_env,
):
    env, _ = application_env
    _, _, _, applicant = env

    decide_test_application(
        application_env,
        decision="REJECT",
    )

    status = circles.get_onboarding_status(
        token=applicant["accessToken"],
    )

    assert status["state"] == "MEMBERSHIP_REJECTED"

    assert status["membershipApplication"]["status"] == (
        "REJECTED"
    )

    assert status["canJoinCircle"] is True
    assert status["verificationAccessGranted"] is False


def test_onboarding_status_approved_membership(
    application_env,
):
    env, _ = application_env
    _, _, _, applicant = env

    decide_test_application(
        application_env
    )

    status = circles.get_onboarding_status(
        token=applicant["accessToken"],
    )

    assert status["state"] == "DEVICE_APPROVAL_REQUIRED"

    assert status["membership"]["status"] == "ACTIVE"

    assert status["canRequestDeviceApproval"] is True
    assert status["verificationAccessGranted"] is False


def test_onboarding_status_device_approval_lifecycle(
    application_env,
    circle_db,
):
    from app import device_approval_service as approvals

    env, _ = application_env
    admin, result, _, applicant = env

    circle_id = result["circle"]["circleId"]

    decide_test_application(
        application_env
    )

    circle_db()

    pending = approvals.request_device_approval(
        token=applicant["accessToken"],
        circle_id=circle_id,
    )

    status = circles.get_onboarding_status(
        token=applicant["accessToken"],
    )

    assert status["state"] == "DEVICE_APPROVAL_PENDING"
    assert status["verificationAccessGranted"] is False

    circle_db()

    approvals.decide_device_approval(
        token=admin["accessToken"],
        circle_id=circle_id,
        device_id=applicant["deviceId"],
        decision="REJECT",
        expected_updated_at=pending["updatedAt"],
    )

    status = circles.get_onboarding_status(
        token=applicant["accessToken"],
    )

    assert status["state"] == "DEVICE_APPROVAL_REJECTED"
    assert status["canRequestDeviceApproval"] is True
    assert status["verificationAccessGranted"] is False

    circle_db()

    pending = approvals.request_device_approval(
        token=applicant["accessToken"],
        circle_id=circle_id,
    )

    circle_db()

    approvals.decide_device_approval(
        token=admin["accessToken"],
        circle_id=circle_id,
        device_id=applicant["deviceId"],
        decision="APPROVE",
        expected_updated_at=pending["updatedAt"],
    )

    status = circles.get_onboarding_status(
        token=applicant["accessToken"],
    )

    assert status["state"] == "VERIFICATION_READY"
    assert status["verificationAccessGranted"] is True


def test_onboarding_status_compromised_session(
    invitation_env,
    circle_db,
):
    _, _, _, applicant = invitation_env

    circle_db()

    onboarding.report_account_device_compromised(
        token=applicant["accessToken"],
        device_id=applicant["deviceId"],
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.get_onboarding_status(
            token=applicant["accessToken"],
        )

    assert exc.value.code == "UNAUTHENTICATED"


def test_pending_membership_application_list(
    application_env,
):
    env, application = application_env
    admin, result, _, applicant = env

    response = circles.list_pending_membership_applications(
        token=admin["accessToken"],
        circle_id=result["circle"]["circleId"],
    )

    rows = response["pendingApplications"]

    assert len(rows) == 1

    row = rows[0]

    assert row["applicationId"] == application["applicationId"]

    assert row["userId"] == applicant["ownerId"]
    assert row["deviceId"] == applicant["deviceId"]
    assert row["status"] == "PENDING_APPROVAL"
    assert row["canApprove"] is True
    assert row["canReject"] is True


def test_pending_application_list_excludes_decided(
    application_env,
):
    env, _ = application_env
    admin, result, _, _ = env

    decide_test_application(
        application_env,
        decision="REJECT",
    )

    response = circles.list_pending_membership_applications(
        token=admin["accessToken"],
        circle_id=result["circle"]["circleId"],
    )

    assert response["pendingApplications"] == []


def test_pending_application_list_forbidden_to_applicant(
    application_env,
):
    env, _ = application_env
    _, result, _, applicant = env

    with pytest.raises(accounts.AccountError) as exc:
        circles.list_pending_membership_applications(
            token=applicant["accessToken"],
            circle_id=result["circle"]["circleId"],
        )

    assert exc.value.status_code == 403


def test_pending_application_list_other_circle_refused(
    application_env,
    circle_db,
):
    env, _ = application_env
    _, result, _, _ = env

    other, _ = create_test_circle(
        circle_db,
        email="other-directory@example.test",
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.list_pending_membership_applications(
            token=other["accessToken"],
            circle_id=result["circle"]["circleId"],
        )

    assert exc.value.status_code == 403


def test_compromised_applicant_list_flags(
    application_env,
    circle_db,
):
    env, _ = application_env
    admin, result, _, applicant = env

    circle_db()

    onboarding.report_account_device_compromised(
        token=applicant["accessToken"],
        device_id=applicant["deviceId"],
    )

    response = circles.list_pending_membership_applications(
        token=admin["accessToken"],
        circle_id=result["circle"]["circleId"],
    )

    row = response["pendingApplications"][0]

    assert row["deviceStatus"] == "COMPROMISED"
    assert row["canApprove"] is False
    assert row["canReject"] is True


def test_account_circle_directory_creator(circle_db):
    admin, result = create_test_circle(
        circle_db
    )

    directory = circles.get_account_circle(
        token=admin["accessToken"],
        circle_id=result["circle"]["circleId"],
    )

    assert directory["circle"]["circleId"] == (
        result["circle"]["circleId"]
    )

    assert len(directory["members"]) == 1
    assert len(directory["devices"]) == 1

    member = directory["members"][0]
    device = directory["devices"][0]

    assert member["isCurrentUser"] is True

    assert device["deviceId"] == admin["deviceId"]

    assert device["circleTrustStatus"] == "TRUSTED"

    assert device["isCurrentDevice"] is True
    assert device["isOwnDevice"] is True
    assert device["canReportCompromised"] is True

    assert directory["permissions"] == {
        "canInviteMembers": True,
        "canApproveMembership": True,
        "canApproveDevices": True,
    }


def test_account_circle_directory_untrusted_member(
    application_env,
):
    env, _ = application_env
    _, result, _, applicant = env

    decide_test_application(
        application_env
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.get_account_circle(
            token=applicant["accessToken"],
            circle_id=result["circle"]["circleId"],
        )

    assert exc.value.code == "TRUSTED_DEVICE_REQUIRED"


def test_account_circle_directory_other_circle_refused(
    circle_db,
):
    first, result = create_test_circle(
        circle_db
    )

    second, _ = create_test_circle(
        circle_db,
        email="directory-second@example.test",
    )

    with pytest.raises(accounts.AccountError) as exc:
        circles.get_account_circle(
            token=second["accessToken"],
            circle_id=result["circle"]["circleId"],
        )

    assert exc.value.status_code == 403


def test_account_circle_directory_ordinary_member(
    application_env,
    circle_db,
):
    from app import device_approval_service as approvals

    env, _ = application_env
    admin, result, _, applicant = env

    circle_id = result["circle"]["circleId"]

    decide_test_application(
        application_env
    )

    circle_db()

    pending = approvals.request_device_approval(
        token=applicant["accessToken"],
        circle_id=circle_id,
    )

    circle_db()

    approvals.decide_device_approval(
        token=admin["accessToken"],
        circle_id=circle_id,
        device_id=applicant["deviceId"],
        decision="APPROVE",
        expected_updated_at=pending["updatedAt"],
    )

    directory = circles.get_account_circle(
        token=applicant["accessToken"],
        circle_id=circle_id,
    )

    assert len(directory["members"]) == 2
    assert len(directory["devices"]) == 2

    assert directory["permissions"] == {
        "canInviteMembers": False,
        "canApproveMembership": False,
        "canApproveDevices": False,
    }

    admin_device = next(
        device
        for device in directory["devices"]
        if device["deviceId"] == admin["deviceId"]
    )

    assert admin_device["isOwnDevice"] is False

    assert admin_device["canReportCompromised"] is False

    with pytest.raises(accounts.AccountError):
        circles.list_pending_membership_applications(
            token=applicant["accessToken"],
            circle_id=circle_id,
        )


def test_retrieval_services_do_not_expose_secrets(
    application_env,
):
    env, _ = application_env
    admin, result, invitation, applicant = env

    circle_id = result["circle"]["circleId"]

    responses = [
        circles.get_onboarding_status(
            token=applicant["accessToken"],
        ),
        circles.list_pending_membership_applications(
            token=admin["accessToken"],
            circle_id=circle_id,
        ),
        circles.get_account_circle(
            token=admin["accessToken"],
            circle_id=circle_id,
        ),
    ]

    text = str(responses)

    for secret in (
        PASSWORD,
        admin["accessToken"],
        applicant["accessToken"],
        invitation["invitationCode"],
        admin["deviceRecognitionCredential"],
        applicant["deviceRecognitionCredential"],
    ):
        assert secret not in text

    for key in (
        "password_hash",
        "private_key",
        "code_hash",
        "credential_hash",
        "token_hash",
    ):
        assert key not in text


def test_onboarding_retrieval_refuses_demo_mode(
    application_env,
    monkeypatch,
):
    env, _ = application_env
    admin, result, _, _ = env

    monkeypatch.setenv(
        "DEEPPROOF_DEMO_AUTH",
        "1",
    )

    circle_id = result["circle"]["circleId"]

    operations = [
        lambda: circles.get_onboarding_status(
            token=admin["accessToken"],
        ),
        lambda: circles.list_pending_membership_applications(
            token=admin["accessToken"],
            circle_id=circle_id,
        ),
        lambda: circles.get_account_circle(
            token=admin["accessToken"],
            circle_id=circle_id,
        ),
    ]

    for operation in operations:
        with pytest.raises(accounts.AccountError) as exc:
            operation()

        assert exc.value.code == "ACCOUNT_MODE_UNAVAILABLE"
