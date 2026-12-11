"""Read-only, requester-scoped receipt retrieval."""

from copy import deepcopy

from app.account_authentication import (
    AccountAuthenticatedIdentity,
    revalidate_authenticated_identity,
)
from app.account_service import AccountError
from app.cardano_client import (
    CardanoClient,
    CardanoClientError,
    validate_receipt_envelope,
)
from app.receipt_service import require_identifier
from app.receipt_verification_support import verify_finalised_receipt
from decisions.decision_store import get_accepted_sender_decision as receipt_sender_provider
from decisions.finalisation_store import (
    get_finalisation_record,
    validate_finalisation,
)
from request_management.app.services.request_query_service import (
    QueryNotFoundError,
    QueryIntegrityError,
    is_active_member,
    query_transaction,
)
from request_management.app.services.request_status_service import (
    load_owned_request,
)


class ReceiptAccessError(PermissionError):
    """The current account cannot access receipt records."""


class ReceiptUnavailableError(RuntimeError):
    """The stored receipt cannot currently be established."""


def require_receipt_account(identity, dependencies, connection):
    if (
        not isinstance(identity, AccountAuthenticatedIdentity)
        or identity.simulated is not False
        or identity.membership_status != "ACTIVE"
        or identity.device_status != "ACTIVE"
        or identity.circle_trust_status != "TRUSTED"
        or identity.verification_access_granted is not True
    ):
        raise ReceiptAccessError("Receipt access denied.")

    if (
        not connection.in_transaction
        or connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0] != 1
    ):
        raise ReceiptUnavailableError(
            "Read-only account validation required."
        )

    try:
        refreshed = revalidate_authenticated_identity(
            identity=identity,
            circle_id=identity.circle_id,
            connection=connection,
        )
    except AccountError as exc:
        if exc.status_code in (401, 403):
            raise ReceiptAccessError(
                "Receipt access denied."
            ) from None

        raise ReceiptUnavailableError(
            "Account validation unavailable."
        ) from None

    if (
        not isinstance(
            refreshed, AccountAuthenticatedIdentity
        )
        or refreshed.simulated is not False
        or refreshed.user_id != identity.user_id
        or refreshed.device_id != identity.device_id
        or refreshed.circle_id != identity.circle_id
        or refreshed.member_id != identity.member_id
        or refreshed._session_reference
            != identity._session_reference
        or refreshed.membership_status != "ACTIVE"
        or refreshed.device_status != "ACTIVE"
        or refreshed.circle_trust_status != "TRUSTED"
        or refreshed.verification_access_granted is not True
    ):
        raise ReceiptAccessError(
            "Receipt access denied."
        )

    if (
        not connection.in_transaction
        or connection.execute(
            "PRAGMA query_only"
        ).fetchone()[0] != 1
    ):
        raise ReceiptUnavailableError(
            "Account validation transaction changed."
        )

    if not is_active_member(
        dependencies=dependencies.query_dependencies,
        user_id=identity.user_id,
        circle_id=identity.circle_id,
        connection=connection,
    ):
        raise ReceiptAccessError("Receipt access denied.")


def load_receipt_finalisation(
    *,
    identity,
    request_id,
    dependencies,
    connection,
):
    require_identifier(request_id, "req_")

    require_receipt_account(
        identity,
        dependencies,
        connection,
    )

    request = load_owned_request(
        request_id=request_id,
        authenticated_user_id=identity.user_id,
        dependencies=dependencies,
        connection=connection,
    )

    if (
        request["circleId"] != identity.circle_id
        or request["requesterId"] != identity.user_id
        or request["requestId"] != request_id
        or request["status"] == "cancelled"
    ):
        raise QueryNotFoundError("Receipt not found.")

    finalisation = get_finalisation_record(
        request_id,
        connection=connection,
    )

    if finalisation is None:
        raise QueryNotFoundError("Receipt not found.")

    if (
        finalisation.get("isFinal") is not True
        or finalisation.get("requestId") != request_id
        or finalisation.get("requestHash") != request["requestHash"]
        or finalisation.get("policyVersion") != request["policyVersion"]
    ):
        raise QueryIntegrityError("Receipt finalisation mismatch.")

    validate_finalisation(
        request_id=request_id,
        request_hash=finalisation["requestHash"],
        outcome=finalisation["outcome"],
        reason_code=finalisation["reasonCode"],
        policy_version=finalisation["policyVersion"],
        finalised_at=finalisation["finalisedAt"],
    )

    expected_status = {
        "DIRECTLY_AUTHORISED": "confirmed",
        "REJECTED": "rejected",
        "CORROBORATED_NOT_AUTHORISED": "expired",
        "UNVERIFIED": "expired",
    }.get(finalisation["outcome"])

    if expected_status is None or request["status"] != expected_status:
        raise QueryIntegrityError("Receipt lifecycle mismatch.")

    return deepcopy(finalisation)


def validate_finalisation_binding(envelope, finalisation):
    validated = validate_receipt_envelope(
        envelope,
        expected_request_id=finalisation["requestId"],
    )

    receipt = validated["receipt"]

    fields = (
        ("requestId", "requestId"),
        ("requestHash", "requestHash"),
        ("outcome", "outcome"),
        ("policyVersion", "policyVersion"),
        ("reasonCode", "reasonCode"),
        ("createdAt", "finalisedAt"),
    )

    for receipt_field, finalisation_field in fields:
        if receipt[receipt_field] != finalisation[finalisation_field]:
            raise QueryIntegrityError("Receipt finalisation mismatch.")

    return validated


def require_persisted_evidence(envelope, connection):
    """Compare the complete receipt against accepted local evidence."""

    if envelope is None:
        return

    result = verify_finalised_receipt(
        receipt=envelope["receipt"],
        finalisation_provider=get_finalisation_record,
        sender_decision_provider=receipt_sender_provider,
        connection=connection,
    )

    if result is not True:
        raise ReceiptUnavailableError(
            "Authoritative receipt evidence unavailable."
        )


def read_stored_receipt(request_id, finalisation, lookup):
    try:
        envelope = lookup(request_id)

        if envelope is None:
            return None

        return validate_finalisation_binding(
            envelope,
            finalisation,
        )

    except (
        CardanoClientError,
        QueryIntegrityError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        OSError,
    ):
        raise ReceiptUnavailableError(
            "Stored receipt unavailable."
        ) from None


def retrieve_owned_receipt(
    *,
    identity,
    request_id,
    dependencies,
    receipt_lookup=None,
):
    with query_transaction(
        dependencies.query_dependencies
    ) as connection:
        original = load_receipt_finalisation(
            identity=identity,
            request_id=request_id,
            dependencies=dependencies,
            connection=connection,
        )

    # No SQLite transaction remains open during external I/O.
    lookup = receipt_lookup

    if lookup is None:
        lookup = CardanoClient(
            timeout=10
        ).get_receipt_by_request_id

    envelope = read_stored_receipt(
        request_id,
        original,
        lookup,
    )

    # Revalidate the current account and authoritative binding.
    with query_transaction(
        dependencies.query_dependencies
    ) as connection:
        current = load_receipt_finalisation(
            identity=identity,
            request_id=request_id,
            dependencies=dependencies,
            connection=connection,
        )

        if current != original:
            raise ReceiptUnavailableError(
                "Receipt finalisation changed."
            )

        require_persisted_evidence(
            envelope,
            connection,
        )

    if envelope is None:
        raise ReceiptUnavailableError(
            "Stored receipt unavailable."
        )

    return deepcopy(envelope)


def validate_history_page(limit, offset):
    if (
        type(limit) is not int
        or not 1 <= limit <= 20
        or type(offset) is not int
        or not 0 <= offset <= 1000000
    ):
        raise ValueError("Invalid receipt history page.")


def list_owned_receipt_finalisations(
    *,
    identity,
    dependencies,
    limit=20,
    offset=0,
):
    validate_history_page(limit, offset)
    with query_transaction(
        dependencies.query_dependencies
    ) as connection:
        require_receipt_account(
            identity,
            dependencies,
            connection,
        )

        rows = connection.execute(
            """
            SELECT r.requestId
            FROM requests AS r
            INNER JOIN finalisations AS f
                ON f.request_id = r.requestId
            WHERE r.requesterId = ?
              AND r.circleId = ?
              AND r.status != 'cancelled'
              AND f.is_final = 1
            ORDER BY f.finalised_at DESC, r.requestId DESC
            LIMIT ? OFFSET ?
            """,
            (
                identity.user_id,
                identity.circle_id,
                limit,
                offset,
            ),
        ).fetchall()

        records = [
            load_receipt_finalisation(
                identity=identity,
                request_id=row[0],
                dependencies=dependencies,
                connection=connection,
            )
            for row in rows
        ]

        require_receipt_account(
            identity,
            dependencies,
            connection,
        )

    return records


def list_owned_receipts(
    *,
    identity,
    dependencies,
    receipt_lookup=None,
    limit=20,
    offset=0,
):
    validate_history_page(limit, offset)

    records = list_owned_receipt_finalisations(
        identity=identity,
        dependencies=dependencies,
        limit=limit,
        offset=offset,
    )

    if not records:
        return {"receipts": []}

    lookup = receipt_lookup

    if lookup is None:
        lookup = CardanoClient(
            timeout=10
        ).get_receipt_by_request_id

    results = []
    envelopes = {}

    for finalisation in records:
        request_id = finalisation["requestId"]

        try:
            envelope = read_stored_receipt(
                request_id,
                finalisation,
                lookup,
            )
        except ReceiptUnavailableError:
            envelope = None

        envelopes[request_id] = envelope

        results.append({
            "requestId": request_id,
            "receiptId": (
                envelope["receipt"]["receiptId"]
                if envelope is not None else None
            ),
            "outcome": finalisation["outcome"],
            "reasonCode": finalisation["reasonCode"],
            "policyVersion": finalisation["policyVersion"],
            "finalisedAt": finalisation["finalisedAt"],
            "receiptAvailable": envelope is not None,
            "cardanoStatus": (
                envelope["cardano"]["status"]
                if envelope is not None else "UNAVAILABLE"
            ),
        })

    # Fail closed if account permissions or the underlying
    # finalisation collection changed during external retrieval.
    current = list_owned_receipt_finalisations(
        identity=identity,
        dependencies=dependencies,
        limit=limit,
        offset=offset,
    )

    if current != records:
        raise ReceiptUnavailableError(
            "Receipt history changed. Refresh required."
        )

    # Validate the complete accepted evidence set before
    # publishing availability or the stored receipt ID.
    with query_transaction(
        dependencies.query_dependencies
    ) as connection:
        require_receipt_account(
            identity,
            dependencies,
            connection,
        )

        for item, original in zip(results, records):
            request_id = item["requestId"]

            authoritative = load_receipt_finalisation(
                identity=identity,
                request_id=request_id,
                dependencies=dependencies,
                connection=connection,
            )

            if authoritative != original:
                raise ReceiptUnavailableError(
                    "Receipt history changed. Refresh required."
                )

            try:
                require_persisted_evidence(
                    envelopes[request_id],
                    connection,
                )
            except ReceiptUnavailableError:
                item["receiptId"] = None
                item["receiptAvailable"] = False
                item["cardanoStatus"] = "UNAVAILABLE"

        require_receipt_account(
            identity,
            dependencies,
            connection,
        )

    return {"receipts": results}
