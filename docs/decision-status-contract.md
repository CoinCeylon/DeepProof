> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../README.md#testing-and-validation) and [current limitations](../README.md#security-audit-and-limitations).

# DeepProof Direct Sender Decision Status

Contract version: 1.0
Owner: Person 3
Consumer: Person 2 Completed Activity
Scope: DeepProof Phase 1, v5.4
Status: Candidate for final integration approval

## Endpoint

GET /api/challenges/{challengeId}/decision-status

Authentication: existing authenticated bearer session.
Successful response: HTTP 200.
Cache-Control: no-store.

## Access control

- Authenticated expected sender only.
- Authenticated device must belong to the sender.
- Device must currently be active and trusted.
- Active membership in the authoritative request circle is required.
- Request and challenge bindings must be consistent.
- Identity is resolved by the backend, not supplied by the client.

## Accepted response

```json
{
  "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
  "challengeId": "ch_87654321-4321-4321-8321-cba987654321",
  "state": "ACCEPTED",
  "decision": {
    "value": "CONFIRMED",
    "deviceId": "device_mum_01",
    "signedAt": "2026-12-02T10:01:00Z",
    "receivedAt": "2026-12-02T10:01:01Z",
    "acceptedAt": "2026-12-02T10:01:02Z"
  }
}
```

Decision value is CONFIRMED or REJECTED.

The recorded device is the original signing device,
not necessarily the currently authenticated device.

All timestamps use UTC with second precision.

Required ordering:

signedAt <= receivedAt <= acceptedAt < challenge expiry.

## Non-accepted response

```json
{
  "requestId": "req_550e8400-e29b-41d4-a716-446655440000",
  "challengeId": "ch_87654321-4321-4321-8321-cba987654321",
  "state": "PENDING",
  "decision": null
}
```

## State semantics

- ACCEPTED: committed historical direct sender decision.
- PENDING: request remains actionable according to the current snapshot.
- CANCELLED: authoritative cancelled request and challenge.
- EXPIRED: challenge deadline passed or expired lifecycle.
- CLOSED: direct response is no longer available for another reason.

Only ACCEPTED contains a decision object.

PENDING does not prove that an earlier submission failed.
An uncertain submission guard must not be cleared on PENDING.

## Error contract

Existing backend error mapper is reused.

400:
- INVALID_REQUEST
- REQUEST_HASH_MISMATCH
- REQUEST_CHALLENGE_MISMATCH
- REQUEST_CHALLENGE_TIME_MISMATCH
- INVALID_CHALLENGE_WINDOW

401:
- UNAUTHENTICATED

403:
- ACCESS_DENIED
- DEVICE_NOT_TRUSTED
- MEMBERSHIP_NOT_FOUND
- MEMBER_NOT_ACTIVE
- MEMBERSHIP_CONTEXT_MISMATCH

404:
- CHALLENGE_NOT_FOUND
- REQUEST_NOT_FOUND
- DEVICE_NOT_FOUND

500:
- INTERNAL_ERROR

503:
- DEPENDENCY_UNAVAILABLE
- INTEGRATION_PENDING

Example error:

```json
{
  "detail": {
    "code": "ACCESS_DENIED",
    "message": "Access denied"
  }
}
```

Consumers must also handle unexpected errors and network failures.

## Transaction and security requirements

- Read-only authoritative database snapshot.
- No new signature generation.
- No challenge consumption.
- No policy acceptance.
- No request finalisation.
- No receipt creation.
- No requester verification outcome returned.
- Missing or inconsistent accepted evidence fails closed.

## Completed Activity integration

Person 2 owns activity listing and navigation.

Person 3 owns direct decision status retrieval.

Person 2 may retrieve historical direct decision details
using the challengeId from a completed activity item.

Display accepted decisions in read-only mode.
Do not expose Confirm or Reject actions for completed items.
Do not infer a sender decision from a requester outcome.

## Integration limitations

Live cancellation requires Person 2's cancellation schema
and lifecycle implementation to be integrated.

Final signing, policy, migration and team-wide integration
verification remain required before final release.
