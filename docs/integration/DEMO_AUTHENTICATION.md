> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

# DeepProof Person 1 — Steps 76–82

Local Phase 1 simulated identity, not production authentication. Anyone with access to the enabled demo endpoint can select a seeded identity. Enable only on an isolated, loopback-bound demo server; never expose this switcher publicly. No real account authentication or independent physical-device proof is claimed.

## Installation
Copy app/demo_auth.py and tests/test_demo_auth.py into the existing backend. Append the following to existing app/main.py exactly once:

```python
from app.demo_auth import router as demo_auth_router
app.include_router(demo_auth_router)
```

No database migration, clock changes or private keys in this package. Requires existing Steps 68–75, FastAPI, Pydantic 2, cryptography, pytest, httpx. Provision the agreed demo devices and membership before use.

## API contract (proposed for team approval)
- `POST /api/demo/session`, JSON `{ "userId": "mum", "deviceId": "device_mum_01" }`: creates a simulated session. Returns `accessToken`, `tokenType` (`Bearer`), `expiresIn` (3600), `userId`, `deviceId`, `simulated` (true). Optional Authorization header with previous session token invalidates that session on successful switch.
- `GET /api/demo/session`: Authorization: Bearer TOKEN. Returns `userId`, `deviceId`, `simulated`.
- `DELETE /api/demo/session`: same header; revokes token, returns `signedOut: true`.
- Use token in memory in the frontend, not in URLs or logs. No need to send it to teammates.
- Disabled by default. Set `DEEPPROOF_DEMO_AUTH=1` only in local demo process. Use one worker bound to 127.0.0.1. Sessions are process-local, expire after one real monotonic hour (not demo clock), max 256, and are lost on restart. Existing shared demo clock remains unchanged.
- Every authentication resolves the server-issued token then checks active seeded membership, ownership and current trust again. A protected acceptance transaction must independently revalidate applicable mutable conditions, as already agreed. Session authentication alone is not policy eligibility.
- Existing /api/users and /api/devices endpoints are legacy demo listings; they are not secured by this new router. Scope/restrict those in the consolidated application.

## Person 3 integration
In the consolidated app, with Person 3's real `api.dependencies` installed:

```python
from app.demo_auth import create_person3_authentication, create_demo_router
authentication = create_person3_authentication()
app.include_router(create_demo_router(authentication))
# Pass authentication_service=authentication into the existing ApplicationServices.
```

Use the SAME instance in router and ApplicationServices. Do not also mount standalone router. Other dependencies must be provided by their owners. Person 3's exact AuthenticatedIdentity class is used, not a lookalike. No arbitrary user/device headers are trusted on protected operations. Demo selection itself is deliberately simulated.

Error mapping: 401 UNAUTHENTICATED, 403 DEMO_IDENTITY_REFUSED or DEVICE_NOT_TRUSTED, 503 INTEGRATION_PENDING / DEPENDENCY_UNAVAILABLE / SESSION_CAPACITY; FastAPI validation 422. Agree final consolidated API error mapping before merging.

## Verification
54 tests passed (41 reconstructed earlier tests + 13 new tests), 2 existing FastAPI startup deprecation warnings in packaging environment. Separate test database used. Actual Person 3 get_authenticated_identity adapter smoke check passed; complete decision acceptance workflow not yet integrated. Test locally before sharing. No receipt or policy integrations added.
