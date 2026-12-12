> **Technical reference:** Earlier integration records and status statements are preserved for traceability. Consult the [current release scope and validation](../../README.md#testing-and-validation) and [current limitations](../../README.md#security-audit-and-limitations).

# DeepProof Person 1 — Steps 68–75

Apply after Steps 50–67. Back up the local database and app/database.py first.
Replace app/database.py with the included additive initializer; add app/membership_service.py and tests/test_membership_service.py. Do not replace any other file. If you have modified database.py since Steps 50–58, merge only the final two initializer lines instead of replacing your file.

Run from backend with the existing virtual environment:

    python -c "from app.database import initialize_database; initialize_database()"

The schema is safe to initialize repeatedly. No membership seed is added automatically at startup. After the team confirms the administrator and suspension permission, run the explicit provisioning command with those choices, for example `python -m app.membership_service --admin alex --suspend no` if Alex and no suspension permission are confirmed. Both options are required. Do not run with guesses against the shared or live demo database. Existing users/devices/keys are preserved. Repeated seeding with identical initial options preserves changes; changed options raise an error rather than reassigning privileges. A clean demo reset/migration requires separate coordination.

## Backend contract

Import from app.membership_service:
- get_circle_member(circle_id, user_id, connection=None) -> dict | None
- get_member_by_id(member_id, connection=None) -> dict | None
- get_circle_members(circle_id, connection=None) -> list[dict]
- is_circle_member(circle_id, user_id, connection=None) -> bool (ACTIVE only)
- get_membership(*, circle_id, user_id, connection=None) -> dict | None (Person 3 adapter)
- get_device(device_id, connection=None) -> dict | None (delegates to app.device_registry)
- get_membership_at(circle_id, user_id, checked_at, connection=None) -> dict | None
- get_membership_history(member_id, connection=None) -> list[dict]

Membership record: memberId, circleId, userId, status, roles (list[str]), permissions (list[str]), joinedAt, updatedAt. History entries: eventId, effectiveAt, reason, membership (original record snapshot). Historical time argument is a timezone-aware datetime. Unknown member: None or empty history; known member with missing history or a query before the first recorded event: MembershipHistoryUnavailable. Future historical queries rejected. All supplied connections remain caller-owned. Database errors propagate. Empty list for unknown circle and for no memberships; caller validates circle existence where needed.

Circle circle_perera, stable membership IDs member_perera_alex/mum/dilini/kamal. All four ACTIVE at initial seed. Dilini and Kamal have MEMBER and CORROBORATOR roles plus CORROBORATE_REQUEST; administrator has MEMBER and CIRCLE_ADMIN plus five explicit admin permissions and optional SUSPEND_MEMBER. No automatic corroboration authority. EXPECTED_SENDER is contextual, not a role. Initial admin assignment and SUSPEND_MEMBER were pending when this package was produced.

Tables: circles, circle_members, member_roles, member_permissions, membership_history. Snapshot history starts at actual provisioning, not fabricated historical dates. Changes use one transaction and second-level timestamps; same-second and backward transitions refused. update_demo_membership is trusted internal test/demo-only functionality, not a public membership management endpoint and not a production authorization mechanism. Never expose it directly to untrusted clients. Full lifecycle/admin API remains outside this batch. Current active admin invariant enforced for demo updates.

Tests: 41 passed (27 previous + 14 new), 2 FastAPI startup deprecation warnings in the assistant's reconstructed environment. Migration on a copy of earlier uploaded database passed integrity and foreign-key checks. Actual teammate integration and laptop verification pending. Run tests with a fresh DEEPPROOF_DB_PATH, never the live database.
