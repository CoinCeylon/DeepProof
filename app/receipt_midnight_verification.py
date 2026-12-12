"""Read-only historical Midnight receipt evidence verification."""

import sqlite3

from app.corroboration_history_store import (
    get_corroboration_history,
    validate_corroboration_history,
)

from app.receipt_verification_support import (
    verify_corroboration_record,
)


def verify_historical_midnight_evidence(
    *,
    request_id,
    evidence,
    connection,
):
    """
    True: exact accepted evidence and historical proof validated.

    False: supplied evidence contradicts accepted evidence.

    None: historical proof validity cannot be established.

    The caller owns the active transaction. This function
    does not generate proofs or modify persisted records.
    """

    if not connection.in_transaction:
        raise RuntimeError(
            "Active verification transaction required"
        )

    if not isinstance(evidence, dict):
        return False

    payload = evidence.get("signedPayload")

    if not isinstance(payload, dict):
        return False

    if payload.get("decision") != "CORROBORATED":
        return None

    if payload.get("requestId") != request_id:
        return False

    policy_decision_id = evidence.get("policyDecisionId")

    if (
        not isinstance(policy_decision_id, str)
        or not policy_decision_id.strip()
    ):
        return False

    try:
        exact_match = verify_corroboration_record(
            request_id=request_id,
            evidence=evidence,
            connection=connection,
        )

        if exact_match is False:
            return False

        if exact_match is not True:
            return None

        references = get_corroboration_history(
            policy_decision_id=policy_decision_id,
            connection=connection,
        )

        if not isinstance(references, dict):
            return None

        signing = references.get("signingReference")
        acceptance = references.get("acceptanceReference")
        credential = references.get("credentialReference")

        if not all(
            isinstance(reference, dict)
            for reference in (
                signing,
                acceptance,
                credential,
            )
        ):
            return None

        result = validate_corroboration_history(
            policy_decision_id=policy_decision_id,
            signing_reference=signing,
            acceptance_reference=acceptance,
            credential_reference=credential,
            connection=connection,
        )

        return True if result is True else None

    except (
        sqlite3.Error,
        ValueError,
        TypeError,
        KeyError,
    ):
        # Existing validator exceptions can represent either
        # unavailable history or contradictory historical data.
        # Do not misclassify them as successful verification.
        return None