"""Request-scoped account adapters for P2; no independent policy state."""
from typing import Annotated
from fastapi import Depends, HTTPException
from app import database, account_service, clock
from app.account_authentication import AccountAuthenticatedIdentity, revalidate_authenticated_identity
from app.request_creation_integration import membership_lookup
from request_management.app.services.authentication_compatibility import get_authoritative_identity
from request_management.app.services.request_creation_dependencies import CreationDependencyError
from request_management.app.services.request_api_dependencies import (RequestQueryDependencies, RequestStatusDependencies, RequestPolicySnapshot, get_request_query_dependencies, get_request_status_dependencies )
from request_management.app.services.submission_service import create_submission_context
from decisions.authoritative_outcome_adapter import get_authoritative_outcome
from decisions.finalisation_store import get_finalisation_record
from policy.services import eligibility_service as policy
from policy.repositories import policy_repository as repo


def sender_eligibility(*, user_id, device_id, circle_id, request_id, policy_version, connection):
    member = membership_lookup(circle_id=circle_id, user_id=user_id, connection=connection)
    if member is None or not member.active:
        return False
    submission = create_submission_context()
    # Read-only evaluation; no submission or decision is persisted.
    result = policy.check_eligibility(circle_id=circle_id, member_id=member.member_id,
        action='DIRECT_SENDER_RESPONSE', request_id=request_id, device_id=device_id,
        submission_id=submission.submission_id, received_at=submission.received_at,
        decision='CONFIRMED', connection=connection)
    if result.policy_version != policy_version or result.reason_code == 'DEPENDENCY_UNAVAILABLE':
        raise CreationDependencyError('Sender eligibility unavailable.')
    return result.eligible


def snapshot_lookup(*, circle_id, policy_version, connection):
    snapshot = repo.fetch_policy_snapshot(connection, circle_id, policy_version)
    if snapshot is None:
        raise CreationDependencyError('Original policy unavailable.')
    return RequestPolicySnapshot(policy_version, snapshot.settings['corroboration']['required_count'],
        snapshot.settings['timing']['requester_can_request_early_corroboration'])


def install_account_dependencies(application, requester_name_lookup, accepted_corroborations_lookup, services):
    def query(identity: Annotated[object, Depends(get_authoritative_identity)]):
        if not isinstance(identity, AccountAuthenticatedIdentity) or identity.simulated is not False:
            raise HTTPException(401, detail='Account authentication required', headers={'WWW-Authenticate':'Bearer','Cache-Control':'no-store'})
        def scoped_membership(*, circle_id, user_id, connection):
            if circle_id != identity.circle_id or user_id != identity.user_id:
                return None
            try:
                current = revalidate_authenticated_identity(identity=identity, circle_id=circle_id, connection=connection)
            except account_service.AccountError as exc:
                if exc.status_code in (401, 403):
                    return None
                raise CreationDependencyError('Account validation unavailable.') from None
            if not (current.membership_status == 'ACTIVE' and current.device_status == 'ACTIVE'
                    and current.circle_trust_status == 'TRUSTED' and current.verification_access_granted is True):
                return None
            return membership_lookup(circle_id=circle_id, user_id=user_id, connection=connection)
        return RequestQueryDependencies(database.get_connection, scoped_membership, requester_name_lookup, sender_eligibility)

    def status(
        dependencies: Annotated[RequestQueryDependencies, Depends(get_request_query_dependencies)],
        identity: Annotated[object, Depends(get_authoritative_identity)],
    ):
        from decisions.finalisation_workflow import finalise_authoritative_request
        from api.error_handlers import convert_service_error

        if not isinstance(identity, AccountAuthenticatedIdentity) or identity.simulated is not False:
            raise HTTPException(
                401,
                detail="Account authentication required",
                headers={
                    "WWW-Authenticate": "Bearer",
                    "Cache-Control": "no-store",
                },
            )

        def finalise(*, request_id: str) -> None:
            try:
                finalise_authoritative_request(
                    request_id=request_id,
                    request_service=services.request_service,
                    membership_service=services.membership_service,
                    identity_service=services.identity_service,
                    policy_service=services.policy_service,
                    corroboration_service=services.corroboration_service,
                    clock_service=services.clock_service,
                    receipt_service=services.receipt_service,
                    authenticated_user_id=identity.user_id,
                    authenticated_device_id=identity.device_id,
                    authenticated_identity=identity,
                )
            except Exception as error:
                raise convert_service_error(error) from error


        def cancellation_permission(*, request, connection):
            # This callback is advisory only. It must never
            # record acceptance, audit refusal or cancel a request.

            if (
                request["requesterId"] != identity.user_id
                or request["circleId"] != identity.circle_id
                or request["status"] != "delivered"
            ):
                return False

            member = dependencies.membership_lookup(
                circle_id=request["circleId"],
                user_id=identity.user_id,
                connection=connection,
            )

            if (
                member is None
                or member.active is not True
                or member.user_id != identity.user_id
                or member.circle_id != request["circleId"]
            ):
                return False

            submission = create_submission_context()

            from request_management.app.services.request_lifecycle_service import (
                LifecycleDependencyError,
            )

            try:
                result = cancellation_eligibility(
                    submission_id=submission.submission_id,
                    received_at=submission.received_at,
                    request_id=request["requestId"],
                    request_hash=request["requestHash"],
                    circle_id=request["circleId"],
                    member_id=member.member_id,
                    requester_id=request["requesterId"],
                    expected_sender_id=request["expectedSenderId"],
                    authenticated_device_id=identity.device_id,
                    policy_version=request["policyVersion"],
                    connection=connection,
                )
            except LifecycleDependencyError:
                return False

            return (
                result.eligible is True
                and result.policy_version == request["policyVersion"]
                and result.request_id == request["requestId"]
                and result.circle_id == request["circleId"]
                and result.member_id == member.member_id
                and result.requester_id == identity.user_id
                and result.expected_sender_id == request["expectedSenderId"]
                and result.device_id == identity.device_id
                and result.action == "CANCEL_REQUEST"
                and result.submission_id == submission.submission_id
                and result.received_at == submission.received_at
            )

        return RequestStatusDependencies(
            dependencies,
            accepted_corroborations_lookup,
            snapshot_lookup,
            get_authoritative_outcome,
            get_finalisation_record,
            finalisation_callback=finalise,
            cancellation_permission_lookup=cancellation_permission,
        )

    from request_management.app.services.cancellation_dependencies import CancellationDependencies
    from request_management.app.services.request_api_dependencies import get_request_cancellation_dependencies

    def cancellation(dependencies: Annotated[RequestQueryDependencies, Depends(get_request_query_dependencies)]):
        return CancellationDependencies(
            connection_factory=dependencies.connection_factory,
            membership_lookup=dependencies.membership_lookup,
            eligibility_lookup=cancellation_eligibility,
            policy_acceptance=cancellation_acceptance,
            finalisation_lookup=get_finalisation_record,
            refusal_audit=lambda *, eligibility: policy.audit_refusal(eligibility.authoritative_result),
            idempotency_check=lambda *, eligibility: policy.is_idempotent_cancellation(eligibility.authoritative_result),
            accepted_policy_lookup=repo.fetch_policy_decision_by_submission_id,
            accepted_policy_validator=validate_accepted_cancellation,
            acceptance_clock=lambda: clock.now(),
        )

    application.dependency_overrides[get_request_cancellation_dependencies] = cancellation
    application.dependency_overrides[get_request_query_dependencies] = query
    application.dependency_overrides[get_request_status_dependencies] = status


def cancellation_eligibility(*, submission_id, received_at, request_id, request_hash,
                             circle_id, member_id, requester_id, expected_sender_id,
                             authenticated_device_id, policy_version, connection):
    from request_management.app.services.cancellation_dependencies import CancellationEligibility
    from request_management.app.services.request_lifecycle_service import LifecycleDependencyError
    result = policy.check_eligibility(
        circle_id=circle_id, member_id=member_id, action='CANCEL_REQUEST',
        requester_id=requester_id, expected_sender_id=expected_sender_id,
        request_id=request_id, device_id=authenticated_device_id,
        submission_id=submission_id, received_at=received_at, connection=connection)
    if result.policy_version is None or result.reason_code in (
        'DEPENDENCY_UNAVAILABLE', 'POLICY_NOT_FOUND', 'VERIFIER_UNAVAILABLE'
    ):
        raise LifecycleDependencyError('Cancellation policy unavailable.')
    if result.request_hash != request_hash:
        raise LifecycleDependencyError('Cancellation request binding unavailable.')
    return CancellationEligibility(**{
        name: getattr(result, name) for name in (
            'eligible', 'reason_code', 'policy_version', 'evaluation_id',
            'submission_id', 'received_at', 'action', 'request_id', 'circle_id',
            'member_id', 'requester_id', 'expected_sender_id', 'device_id', 'stage')
    }, authoritative_result=result)


def cancellation_acceptance(*, submission_id, received_at, accepted_at, eligibility,
                            request_id, connection):
    # Reuse the authoritative acceptance instant captured by P2.
    # Never read the clock again or reconstruct the precise timestamp.
    record = policy.record_accepted_policy_decision(connection=connection,
        result=eligibility.authoritative_result, received_at=received_at, accepted_at=accepted_at)
    return record.policy_decision_id


def validate_accepted_cancellation(*, record, request, membership,
                                   authenticated_device_id, submission, metadata):
    from app import clock
    from policy.models.policy_models import PolicyDecisionRecord
    from request_management.app.services.request_lifecycle_service import LifecycleIntegrityError
    expected = dict(policy_decision_id=metadata.cancellationPolicyDecisionId,
        request_id=request['requestId'], request_hash=request['requestHash'],
        circle_id=request['circleId'], member_id=membership.member_id,
        device_id=authenticated_device_id, action='CANCEL_REQUEST', eligible=True,
        reason_code='ELIGIBLE_CANCELLATION', policy_version=request['policyVersion'],
        submission_id=submission.submission_id, received_at=submission.received_at,
        decision=None, response=None, proof_status=None, verification_mode=None,
        proof_ref=None, proof_digest=None)
    if (not isinstance(record, PolicyDecisionRecord)
            or any(getattr(record, key) != value for key, value in expected.items())
            or metadata.requestId != request['requestId']
            or metadata.cancelledBy != request['requesterId']
            or not record.received_at <= record.evaluated_at <= record.accepted_at
            or clock.format_timestamp(record.accepted_at) != metadata.cancelledAt):
        raise LifecycleIntegrityError('Accepted cancellation binding mismatch.')
    return metadata
