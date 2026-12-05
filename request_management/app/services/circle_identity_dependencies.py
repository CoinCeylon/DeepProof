"""Person 2 integration adapters; no independent identity authority."""
from request_management.app.services.request_creation_dependencies import CreationMembership, CreationDependencyError
from request_management.app.services.identity_verification_adapter import IdentityDeviceTrustVerifier


class CircleIdentityDependencies:
    def __init__(self, *, membership_lookup, current_trust, historical_trust, trusted_device_available):
        self.membership_lookup = membership_lookup
        self.current_trust = current_trust
        self.historical_trust = historical_trust
        self.trusted_device_available = trusted_device_available

    @staticmethod
    def require_snapshot(connection):
        if connection is None or not connection.in_transaction:
            raise CreationDependencyError('Active caller transaction required.')

    def membership(self, *, circle_id, user_id, connection):
        self.require_snapshot(connection)
        record = self.membership_lookup(circle_id=circle_id, user_id=user_id, connection=connection)
        if record is None:
            return None
        # Integration owner normalises the foundation return type to this dict.
        if not isinstance(record, dict) or record.get('circleId') != circle_id or record.get('userId') != user_id:
            raise CreationDependencyError('Membership binding mismatch.')
        member_id, status = record.get('memberId'), record.get('status')
        if not isinstance(member_id, str) or not member_id.strip() or not isinstance(status, str) or not status.strip():
            raise CreationDependencyError('Malformed membership record.')
        return CreationMembership(member_id, user_id, circle_id, status == 'ACTIVE')

    def sender_available(self, *, circle_id, user_id, connection):
        member = self.membership(circle_id=circle_id, user_id=user_id, connection=connection)
        if member is None or not member.active:
            return False
        result = self.trusted_device_available(member_id=member.member_id, circle_id=circle_id, connection=connection)
        if type(result) is not bool:
            raise CreationDependencyError('Sender availability unavailable.')
        return result

    def receipt_trust_verifier(self, *, request_context, connection):
        """Bind each evidence item to authoritative request context before trust checks."""
        self.require_snapshot(connection)
        return CircleReceiptTrustVerifier(identity=self, request_context=request_context, connection=connection)


class CircleReceiptTrustVerifier:
    def __init__(self, *, identity, request_context, connection):
        self.identity = identity
        self.request_context = request_context
        self.connection = connection

    def _verifier(self, evidence):
        self.identity.require_snapshot(self.connection)
        payload = evidence.signedPayload
        context = self.request_context.get_request_context(payload.get('requestId'), connection=self.connection)
        if context is None:
            return None
        for key in ('requestId', 'requestHash', 'requesterId', 'expectedSenderId', 'policyVersion', 'challengeId', 'challengeCommitment', 'expiresAt'):
            if context[key] != payload.get(key):
                return None
        circle_id = context['circleId']
        if not isinstance(circle_id, str) or not circle_id.strip():
            raise CreationDependencyError('Invalid authoritative circle.')
        return IdentityDeviceTrustVerifier(connection=self.connection,
            historical_trust_check=lambda device_id, signed_at, *, connection: self.identity.historical_trust(device_id=device_id, circle_id=circle_id, checked_at=signed_at, connection=connection),
            current_trust_check=lambda device_id, *, connection: self.identity.current_trust(device_id=device_id, circle_id=circle_id, connection=connection))

    def verify_historical(self, *, evidence):
        verifier = self._verifier(evidence)
        return None if verifier is None else verifier.verify_historical(evidence=evidence)

    def verify_current(self, *, evidence):
        verifier = self._verifier(evidence)
        return None if verifier is None else verifier.verify_current(evidence=evidence)
