"""Read-only verification of original corroboration history."""

import sqlite3

from app.corroboration_store import (
    get_corroboration_by_policy_decision_id,
)

from app.corroboration_history_store import (
    get_corroboration_history,
    validate_corroboration_history,
)

from app.historical_trust_service import (
    HistoricalTrustUnavailable,
    HistoricalTrustNotGranted,
)

from app.corroboration_historical_credential import (
    HistoricalCredentialUnavailable,
)

from app.historical_credential_service import (
    HistoricalCredentialUnavailable as FoundationCredentialUnavailable,
    HistoricalCredentialNotEligible,
)


def verify_corroboration_receipt_history(
    envelope,
    evidence,
    *,
    connection,
):
    """Validate original persisted evidence and historical references.

    True: authoritative historical validation succeeded.
    False: supplied evidence or historical binding is invalid.
    None: required historical information is unavailable.

    No current eligibility evaluation, proof regeneration,
    signing, or database mutation is performed.
    """

    if (
        not isinstance(connection, sqlite3.Connection)
        or not connection.in_transaction
    ):
        raise RuntimeError(
            "Active verification snapshot required"
        )

    try:
        payload = evidence.signedPayload

        if payload.get("decision") != "CORROBORATED":
            return False

        if payload.get("requestId") != envelope.receipt.requestId:
            return False

        if payload.get("requestHash") != envelope.receipt.requestHash:
            return False

        if payload.get("policyVersion") != envelope.receipt.policyVersion:
            return False

        supplied = evidence.model_dump(mode="json")

        policy_id = supplied["policyDecisionId"]

        stored = get_corroboration_by_policy_decision_id(
            policy_id,
            connection=connection,
        )

        if stored is None:
            return None

        if (
            stored.get("verified") is not True
            or stored.get("eligible") is not True
        ):
            return False

        portable_fields = (
            "signedPayload",
            "signature",
            "receivedAt",
            "acceptedAt",
            "policyDecisionId",
        )

        if set(supplied) != set(portable_fields):
            return False

        if any(
            supplied[field] != stored.get(field)
            for field in portable_fields
        ):
            return False

        history = get_corroboration_history(
            policy_decision_id=policy_id,
            connection=connection,
        )

        if history is None:
            return None

        result = validate_corroboration_history(
            policy_decision_id=policy_id,
            signing_reference=history["signingReference"],
            acceptance_reference=history["acceptanceReference"],
            credential_reference=history["credentialReference"],
            connection=connection,
        )

        return result is True

    except (
        HistoricalTrustUnavailable,
        HistoricalCredentialUnavailable,
        FoundationCredentialUnavailable,
        sqlite3.Error,
    ):
        return None

    except (
        HistoricalTrustNotGranted,
        HistoricalCredentialNotEligible,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
    ):
        return False
