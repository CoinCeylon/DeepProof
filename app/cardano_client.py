
"""Internal HTTP client for the DeepProof Cardano service."""

import json
import re
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import (
    Request,
    build_opener,
    ProxyHandler,
    HTTPRedirectHandler,
)

from app.receipt_service import (
    require_identifier,
    validate_receipt_structure,
)

from shared.canonical import canonical_serialize
from shared.receipt_commitment import (
    verify_receipt_commitment,
)


class CardanoClientError(RuntimeError):
    """Cardano service communication or validation failure."""

    def __init__(
        self,
        message,
        *,
        error_code=None,
        http_status=None,
        retryable=None,
    ):
        super().__init__(message)

        self.error_code = error_code
        self.http_status = http_status
        self.retryable = retryable


class CardanoUnavailableError(CardanoClientError):
    """Cardano service is temporarily unavailable."""


class CardanoConflictError(CardanoClientError):
    """Receipt conflicts with an existing registration."""


class CardanoResponseError(CardanoClientError):
    """Cardano service returned an invalid response."""


class CardanoVerificationError(CardanoConflictError):
    """The persisted transaction failed verification."""


class CardanoReconciliationError(CardanoUnavailableError):
    """The persisted transaction requires reconciliation."""


class CardanoRejectedError(CardanoClientError):
    """The Cardano service permanently rejected the request."""

HASH_PATTERN = re.compile(r"[0-9a-f]{64}")

VALID_STATUSES = {
    "PENDING",
    "CONFIRMED",
    "FAILED",
    "UNAVAILABLE",
}

MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class NoRedirectHandler(HTTPRedirectHandler):
    """Prevent redirects outside the intended service."""

    def redirect_request(
        self,
        req,
        fp,
        code,
        msg,
        headers,
        newurl,
    ):
        return None


# Disable environment-configured HTTP proxies.
_HTTP_OPENER = build_opener(
    ProxyHandler({}),
    NoRedirectHandler(),
)


def urlopen(request, timeout):
    """
    Open an internal HTTP request without redirects or proxies.

    Preserve the existing test injection boundary.
    """
    return _HTTP_OPENER.open(
        request,
        timeout=timeout,
    )


def reject_duplicate_json_keys(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError(
                f"Duplicate JSON key: {key}"
            )

        result[key] = value

    return result


def reject_nonfinite_json(value):
    raise ValueError(
        f"Invalid JSON numeric constant: {value}"
    )


def parse_json_response(raw):
    """Parse a bounded, strict JSON object."""

    if len(raw) > MAX_RESPONSE_BYTES:
        raise CardanoResponseError(
            "Cardano response exceeds size limit"
        )

    try:
        result = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=reject_duplicate_json_keys,
            parse_constant=reject_nonfinite_json,
        )

        # Also reject values outside the canonical JSON domain,
        # including numeric overflow and invalid Unicode.
        canonical_serialize(result)

    except (
        UnicodeError,
        ValueError,
        TypeError,
        OverflowError,
        RecursionError,
    ) as exc:
        raise CardanoResponseError(
            "Invalid Cardano JSON response"
        ) from exc

    if not isinstance(result, dict):
        raise CardanoResponseError(
            "Invalid Cardano response structure"
        )

    return result


def validate_receipt_envelope(
    envelope,
    *,
    expected_request_id,
    expected_receipt=None,
):
    """Validate receipt structure and local commitment."""

    if not isinstance(envelope, dict):
        raise CardanoResponseError(
            "Invalid receipt envelope"
        )

    receipt = envelope.get("receipt")
    salt = envelope.get("salt")
    cardano = envelope.get("cardano")

    if not isinstance(receipt, dict):
        raise CardanoResponseError(
            "Invalid returned receipt"
        )

    if receipt.get("requestId") != expected_request_id:
        raise CardanoResponseError(
            "Receipt request identity mismatch"
        )

    try:
        validate_receipt_structure(receipt)

        if expected_receipt is not None:
            if (
                canonical_serialize(receipt)
                != canonical_serialize(expected_receipt)
            ):
                raise CardanoResponseError(
                    "Returned receipt differs from submitted receipt"
                )

    except (
        ValueError,
        TypeError,
        UnicodeError,
        OverflowError,
        RecursionError,
    ) as exc:
        raise CardanoResponseError(
            "Invalid returned receipt structure"
        ) from exc

    if (
        not isinstance(salt, str)
        or HASH_PATTERN.fullmatch(salt) is None
    ):
        raise CardanoResponseError(
            "Invalid receipt salt"
        )

    if not isinstance(cardano, dict):
        raise CardanoResponseError(
            "Invalid Cardano registration details"
        )

    required_fields = {
        "network",
        "metadataLabel",
        "commitment",
        "txHash",
        "status",
    }

    if set(cardano) != required_fields:
        raise CardanoResponseError(
            "Invalid Cardano registration fields"
        )

    if cardano["network"] != "preprod":
        raise CardanoResponseError(
            "Unexpected Cardano network"
        )

    if (
        type(cardano["metadataLabel"]) is not int
        or cardano["metadataLabel"] != 2026
    ):
        raise CardanoResponseError(
            "Unexpected Cardano metadata label"
        )

    status = cardano["status"]

    if (
        not isinstance(status, str)
        or status not in VALID_STATUSES
    ):
        raise CardanoResponseError(
            "Invalid registration status"
        )

    commitment = cardano["commitment"]

    if (
        not isinstance(commitment, str)
        or HASH_PATTERN.fullmatch(commitment) is None
    ):
        raise CardanoResponseError(
            "Invalid receipt commitment"
        )

    if not verify_receipt_commitment(
        receipt,
        salt,
        commitment,
    ):
        raise CardanoResponseError(
            "Receipt commitment mismatch"
        )

    tx_hash = cardano["txHash"]

    if tx_hash is not None:
        if (
            not isinstance(tx_hash, str)
            or HASH_PATTERN.fullmatch(tx_hash) is None
        ):
            raise CardanoResponseError(
                "Invalid Cardano transaction hash"
            )

    if status == "CONFIRMED" and tx_hash is None:
        raise CardanoResponseError(
            "Confirmed receipt has no transaction hash"
        )

    return {
        "receipt": receipt,
        "salt": salt,
        "cardano": cardano,
    }
def handle_http_error(
    exc,
    *,
    allow_not_found=False,
):
    """
    Classify Cardano HTTP errors without retrying requests.

    Only an exact receipt-not-found response represents
    an absent receipt.

    Structured error codes are accepted only when their
    HTTP status and retryability are consistent.
    """

    status = exc.code
    error_body = None

    if exc.fp is not None:
        try:
            raw = exc.read(
                MAX_RESPONSE_BYTES + 1
            )

        except (
            TimeoutError,
            OSError,
            HTTPException,
        ) as read_error:

            raise CardanoUnavailableError(
                "Unable to read Cardano error response",
                http_status=status,
            ) from read_error

        if raw:
            error_body = parse_json_response(raw)

    if status == 404 and allow_not_found:

        if error_body == {
            "error": "RECEIPT_NOT_FOUND",
        }:
            return None

        raise CardanoResponseError(
            "Unexpected receipt lookup response",
            http_status=status,
        ) from exc

    # Preserve compatibility with bodyless HTTP errors.
    if error_body is None:

        if status == 409:
            raise CardanoConflictError(
                "Receipt registration conflict",
                http_status=status,
            ) from exc

        if status >= 500:
            raise CardanoUnavailableError(
                "Cardano service unavailable",
                http_status=status,
            ) from exc

        raise CardanoClientError(
            f"Cardano service rejected request: {status}",
            http_status=status,
        ) from exc

    error_code = error_body.get("error")

    if (
        not isinstance(error_code, str)
        or not error_code.strip()
    ):
        raise CardanoResponseError(
            "Invalid Cardano error code",
            http_status=status,
        ) from exc

    # RF17: wallet availability failures have a strict
    # HTTP 503 contract. Initialization can require operator
    # configuration repair; UTXO lookup remains retryable.
    if error_code in {
        "BACKEND_WALLET_INITIALIZATION_FAILED",
        "BACKEND_WALLET_UTXO_LOOKUP_FAILED",
    }:
        retryable = error_body.get("retryable")

        if (
            status != 503
            or set(error_body) != {"error", "retryable"}
            or type(retryable) is not bool
            or (
                error_code == "BACKEND_WALLET_UTXO_LOOKUP_FAILED"
                and retryable is not True
            )
        ):
            raise CardanoResponseError(
                "Invalid Cardano wallet availability response",
                http_status=status,
            ) from exc

        raise CardanoUnavailableError(
            f"Cardano service error: {error_code}",
            error_code=error_code,
            http_status=status,
            retryable=retryable,
        ) from exc

    error_rules = {
        "SERVICE_AUTHENTICATION_REQUIRED": (
            401,
            False,
            CardanoRejectedError,
        ),
        "SERVICE_AUTHENTICATION_UNAVAILABLE": (
            503,
            False,
            CardanoUnavailableError,
        ),
        "INVALID_RECEIPT": (
            400,
            False,
            CardanoRejectedError,
        ),
        "RECEIPT_CONFLICT": (
            409,
            False,
            CardanoConflictError,
        ),
        "CARDANO_VERIFICATION_FAILED": (
            409,
            False,
            CardanoVerificationError,
        ),
        "SUBMISSION_HASH_MISMATCH": (
            502,
            True,
            CardanoReconciliationError,
        ),
        "CARDANO_VERIFICATION_UNAVAILABLE": (
            503,
            True,
            CardanoUnavailableError,
        ),
        "SUBMISSION_REQUIRES_RECONCILIATION": (
            503,
            True,
            CardanoReconciliationError,
        ),
                "WALLET_REGISTRATION_BUSY": (
            503,
            True,
            CardanoUnavailableError,
        ),
        "BACKEND_WALLET_UTXOS_UNAVAILABLE": (
            503,
            True,
            CardanoUnavailableError,
        ),
        "RECEIPT_REGISTRATION_FAILED": (
            500,
            None,
            CardanoUnavailableError,
        ),
        "RECEIPT_RETRIEVAL_FAILED": (
            500,
            None,
            CardanoUnavailableError,
        ),
    }

    rule = error_rules.get(error_code)

    if rule is not None:

        expected_status, retryable, error_class = rule

        if status != expected_status:
            raise CardanoResponseError(
                "Cardano error status mismatch",
                http_status=status,
            ) from exc

        if "retryable" in error_body:

            if (
                type(error_body["retryable"]) is not bool
                or error_body["retryable"] is not retryable
            ):
                raise CardanoResponseError(
                    "Invalid Cardano retryability",
                    http_status=status,
                ) from exc

        elif error_code in {
            "SERVICE_AUTHENTICATION_REQUIRED",
            "SERVICE_AUTHENTICATION_UNAVAILABLE",
            "CARDANO_VERIFICATION_FAILED",
            "SUBMISSION_HASH_MISMATCH",
            "CARDANO_VERIFICATION_UNAVAILABLE",
            "SUBMISSION_REQUIRES_RECONCILIATION",
            "WALLET_REGISTRATION_BUSY",
            "BACKEND_WALLET_UTXOS_UNAVAILABLE",
        }:
            raise CardanoResponseError(
                "Missing Cardano retryability",
                http_status=status,
            ) from exc

        raise error_class(
            f"Cardano service error: {error_code}",
            error_code=error_code,
            http_status=status,
            retryable=retryable,
        ) from exc

    # Unknown errors must not establish permission
    # to retry or assume that a receipt is absent.
    if status >= 500:
        raise CardanoUnavailableError(
            "Unclassified Cardano service failure",
            http_status=status,
        ) from exc

    raise CardanoResponseError(
        "Unrecognised Cardano error response",
        http_status=status,
    ) from exc

def _cardano_service_token():
    """Read the internal credential without logging it."""
    import os
    import re

    token = os.environ.get(
        "DEEPPROOF_CARDANO_SERVICE_TOKEN"
    )

    if (
        not isinstance(token, str)
        or re.fullmatch(
            r"[A-Za-z0-9_-]{32,256}",
            token,
        ) is None
    ):
        return None

    return token


class CardanoClient:
    """Communicate with the local TypeScript Cardano service."""

    def __init__(self, *, timeout=120):
        self.base_url = "http://127.0.0.1:3001"
        self.timeout = timeout

    def _request(
        self,
        method,
        path,
        *,
        body=None,
        allow_not_found=False,
    ):
        data = None

        token = _cardano_service_token()

        if token is None:
            raise CardanoUnavailableError(
                "Cardano service authentication unavailable",
                error_code="SERVICE_AUTHENTICATION_UNAVAILABLE",
                retryable=False,
            )

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
        }

        if body is not None:
            data = json.dumps(
                body,
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")

            headers["Content-Type"] = (
                "application/json"
            )

        request = Request(
            self.base_url + path,
            data=data,
            headers=headers,
            method=method,
        )

        try:
            with urlopen(
                request,
                timeout=self.timeout,
            ) as response:

                raw = response.read(
                    MAX_RESPONSE_BYTES + 1
                )

        except HTTPError as exc:
            try:
                return handle_http_error(
                    exc,
                    allow_not_found=allow_not_found,
                )

            finally:
                exc.close()

        except (
            URLError,
            TimeoutError,
            OSError,
            HTTPException,
        ) as exc:
            raise CardanoUnavailableError(
                "Unable to contact Cardano service"
            ) from exc

        return parse_json_response(raw)

    def get_receipt_by_request_id(self, request_id):
        require_identifier(request_id, "req_")

        result = self._request(
            "GET",
            f"/api/cardano/receipts/by-request/{request_id}",
            allow_not_found=True,
        )

        if result is None:
            return None

        return validate_receipt_envelope(
            result,
            expected_request_id=request_id,
        )

    def register_receipt(self, receipt):
        if not isinstance(receipt, dict):
            raise CardanoClientError(
                "Receipt must be a dictionary"
            )

        validate_receipt_structure(receipt)

        request_id = receipt["requestId"]

        result = self._request(
            "POST",
            "/api/cardano/register-receipt",
            body={"receipt": receipt},
        )

        return validate_receipt_envelope(
            result,
            expected_request_id=request_id,
            expected_receipt=receipt,
        )
