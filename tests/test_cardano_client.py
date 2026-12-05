
import json

from copy import deepcopy
from io import BytesIO
from urllib.error import HTTPError, URLError

import pytest

from app import cardano_client

from app.cardano_client import (
    CardanoClient,
    CardanoClientError,
    CardanoUnavailableError,
    CardanoConflictError,
    CardanoResponseError,
    validate_receipt_envelope,
)

from shared.receipt_commitment import (
    compute_receipt_commitment,
)


REQUEST_ID = (
    "req_550e8400-e29b-41d4-a716-446655440000"
)

RECEIPT_ID = (
    "rcpt_550e8400-e29b-41d4-a716-446655440001"
)

SALT = "ab" * 32


@pytest.fixture
def receipt():
    return {
        "version": 1,
        "receiptId": RECEIPT_ID,
        "requestId": REQUEST_ID,
        "requestHash": "a" * 64,
        "outcome": "UNVERIFIED",
        "policyVersion": 1,
        "reasonCode": "NO_CORROBORATION",
        "evidence": [],
        "createdAt": "2026-11-26T12:10:00Z",
    }


@pytest.fixture
def envelope(receipt):
    return {
        "receipt": deepcopy(receipt),
        "salt": SALT,
        "cardano": {
            "network": "preprod",
            "metadataLabel": 2026,
            "commitment": compute_receipt_commitment(
                receipt,
                SALT,
            ),
            "txHash": None,
            "status": "PENDING",
        },
    }


def validate(envelope, expected_receipt=None):
    return validate_receipt_envelope(
        envelope,
        expected_request_id=REQUEST_ID,
        expected_receipt=expected_receipt,
    )


def test_valid_pending_envelope(envelope):
    assert validate(envelope) == envelope


def test_valid_confirmed_envelope(envelope):
    envelope["cardano"]["status"] = "CONFIRMED"
    envelope["cardano"]["txHash"] = "c" * 64

    assert validate(envelope) == envelope


def test_confirmed_without_transaction_hash(envelope):
    envelope["cardano"]["status"] = "CONFIRMED"

    with pytest.raises(CardanoResponseError):
        validate(envelope)


@pytest.mark.parametrize(
    "salt",
    [
        "",
        "ab" * 31,
        "ab" * 33,
        "zz" * 32,
        "AB" * 32,
        None,
    ],
)
def test_invalid_salt(envelope, salt):
    envelope["salt"] = salt

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_changed_receipt(envelope):
    envelope["receipt"]["requestHash"] = "b" * 64

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_changed_commitment(envelope):
    envelope["cardano"]["commitment"] = "f" * 64

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_changed_valid_salt(envelope):
    envelope["salt"] = "cd" * 32

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_wrong_request_id(envelope):
    envelope["receipt"]["requestId"] = (
        "req_550e8400-e29b-41d4-a716-446655440099"
    )

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_invalid_receipt_id(envelope):
    envelope["receipt"]["receiptId"] = "invalid"

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_wrong_network(envelope):
    envelope["cardano"]["network"] = "mainnet"

    with pytest.raises(CardanoResponseError):
        validate(envelope)


@pytest.mark.parametrize(
    "label",
    [2025, "2026", 2026.0, True, None],
)
def test_invalid_metadata_label(envelope, label):
    envelope["cardano"]["metadataLabel"] = label

    with pytest.raises(CardanoResponseError):
        validate(envelope)


@pytest.mark.parametrize(
    "status",
    ["UNKNOWN", "confirmed", None, 1],
)
def test_invalid_status(envelope, status):
    envelope["cardano"]["status"] = status

    with pytest.raises(CardanoResponseError):
        validate(envelope)


@pytest.mark.parametrize(
    "tx_hash",
    ["invalid", "a" * 63, "A" * 64, 123],
)
def test_invalid_transaction_hash(envelope, tx_hash):
    envelope["cardano"]["txHash"] = tx_hash

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_missing_cardano_field(envelope):
    del envelope["cardano"]["commitment"]

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_unexpected_cardano_field(envelope):
    envelope["cardano"]["signedTx"] = "abcd"

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_internal_top_level_fields_removed(envelope):
    envelope["signed_tx"] = "abcd"
    envelope["unsigned_tx"] = "ef01"

    result = validate(envelope)

    assert set(result) == {
        "receipt",
        "salt",
        "cardano",
    }


def test_valid_commitment_but_different_receipt(
    envelope,
    receipt,
):
    envelope["receipt"]["requestHash"] = "b" * 64

    envelope["cardano"]["commitment"] = (
        compute_receipt_commitment(
            envelope["receipt"],
            envelope["salt"],
        )
    )

    with pytest.raises(CardanoResponseError):
        validate(
            envelope,
            expected_receipt=receipt,
        )


def test_lookup_http_request(monkeypatch, envelope):
    def fake_urlopen(request, timeout):
        assert request.get_method() == "GET"

        assert request.full_url == (
            "http://127.0.0.1:3001"
            "/api/cardano/receipts/by-request/"
            + REQUEST_ID
        )

        return BytesIO(
            json.dumps(envelope).encode("utf-8")
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    client = CardanoClient()

    assert (
        client.get_receipt_by_request_id(REQUEST_ID)
        == envelope
    )


def test_registration_http_request(
    monkeypatch,
    receipt,
    envelope,
):
    def fake_urlopen(request, timeout):
        assert request.get_method() == "POST"

        assert request.full_url.endswith(
            "/api/cardano/register-receipt"
        )

        assert json.loads(request.data) == {
            "receipt": receipt,
        }

        return BytesIO(
            json.dumps(envelope).encode("utf-8")
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    client = CardanoClient()

    assert client.register_receipt(receipt) == envelope


@pytest.mark.parametrize(
    "status, expected_exception",
    [
        (400, CardanoClientError),
        (403, CardanoClientError),
        (409, CardanoConflictError),
        (500, CardanoUnavailableError),
        (503, CardanoUnavailableError),
    ],
)
def test_http_error_mapping(
    monkeypatch,
    status,
    expected_exception,
):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            status,
            "Test HTTP error",
            {},
            None,
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(expected_exception):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


def test_lookup_not_found(monkeypatch):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            404,
            "Not found",
            {},
            BytesIO(
                b'{"error":"RECEIPT_NOT_FOUND"}'
            ),
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    assert (
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )
        is None
    )


def test_registration_not_found_is_error(
    monkeypatch,
    receipt,
):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            404,
            "Not found",
            {},
            None,
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoClientError):
        CardanoClient().register_receipt(receipt)


@pytest.mark.parametrize(
    "error",
    [
        URLError("Connection refused"),
        TimeoutError("Timeout"),
        OSError("Network error"),
    ],
)
def test_service_unavailable(monkeypatch, error):
    def fake_urlopen(request, timeout):
        raise error

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoUnavailableError):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        b"[]",
        b"null",
        b"\xff",
    ],
)
def test_invalid_http_response(monkeypatch, raw):
    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        lambda *args, **kwargs: BytesIO(raw),
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


def test_oversized_http_response(monkeypatch):
    raw = b"x" * (
        cardano_client.MAX_RESPONSE_BYTES + 1
    )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        lambda *args, **kwargs: BytesIO(raw),
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


# Step 73.7D - HTTP and receipt security hardening


@pytest.mark.parametrize(
    "raw",
    [
        b"<html>Cannot GET endpoint</html>",
        b'{"error":"UNKNOWN_ENDPOINT"}',
        b'{"error":"RECEIPT_NOT_FOUND","extra":true}',
        b'{"error":"RECEIPT_NOT_FOUND","error":"OTHER"}',
        b"{}",
        b"",
    ],
)
def test_unexpected_404_is_not_missing_receipt(
    monkeypatch,
    raw,
):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            404,
            "Not found",
            {},
            BytesIO(raw),
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


def test_404_without_body_is_not_missing_receipt(
    monkeypatch,
):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            404,
            "Not found",
            {},
            None,
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


@pytest.mark.parametrize(
    "raw",
    [
        b'{"receipt":{},"receipt":{}}',
        b'{"receipt":{"version":1,"version":2}}',
        b'{"value":NaN}',
        b'{"value":Infinity}',
        b'{"value":-Infinity}',
        b'{"value":1e999}',
        b'{"value":"\\ud800"}',
    ],
)
def test_reject_ambiguous_or_invalid_json(
    monkeypatch,
    raw,
):
    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        lambda *args, **kwargs: BytesIO(raw),
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


@pytest.mark.parametrize(
    "status",
    [301, 302, 303, 307, 308],
)
def test_redirect_handler_refuses_redirect(status):
    from urllib.request import Request

    handler = cardano_client.NoRedirectHandler()

    request = Request(
        "http://127.0.0.1:3001/health"
    )

    result = handler.redirect_request(
        request,
        None,
        status,
        "Redirect",
        {},
        "https://example.com/",
    )

    assert result is None


@pytest.mark.parametrize(
    "status",
    [301, 302, 303, 307, 308],
)
def test_http_redirect_is_error(
    monkeypatch,
    status,
):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            status,
            "Redirect",
            {"Location": "https://example.com/"},
            BytesIO(b""),
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoClientError):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", 2),
        ("version", True),
        ("policyVersion", 0),
        ("policyVersion", True),
        ("requestHash", "invalid"),
        ("outcome", "PENDING"),
        ("reasonCode", "SENDER_CONFIRMED"),
        ("createdAt", "invalid"),
        ("evidence", None),
        ("extraField", "unexpected"),
    ],
)
def test_matching_commitment_does_not_validate_bad_receipt(
    envelope,
    field,
    value,
):
    envelope["receipt"][field] = value

    envelope["cardano"]["commitment"] = (
        compute_receipt_commitment(
            envelope["receipt"],
            envelope["salt"],
        )
    )

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_matching_commitment_with_missing_receipt_field(
    envelope,
):
    del envelope["receipt"]["createdAt"]

    envelope["cardano"]["commitment"] = (
        compute_receipt_commitment(
            envelope["receipt"],
            envelope["salt"],
        )
    )

    with pytest.raises(CardanoResponseError):
        validate(envelope)


def test_invalid_outgoing_receipt_not_submitted(
    monkeypatch,
    receipt,
):
    from app.receipt_service import ReceiptConstructionError

    receipt["version"] = 2

    def unexpected_network_call(*args, **kwargs):
        pytest.fail(
            "Invalid receipt must not reach Cardano"
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        unexpected_network_call,
    )

    with pytest.raises(ReceiptConstructionError):
        CardanoClient().register_receipt(receipt)

# Step 73.8C - Structured HTTP errors and recovery


from app.cardano_client import (
    CardanoVerificationError,
    CardanoReconciliationError,
    CardanoRejectedError,
)


def mock_structured_http_error(
    monkeypatch,
    status,
    error_body,
):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request)

        raise HTTPError(
            request.full_url,
            status,
            "Cardano service error",
            {},
            BytesIO(
                json.dumps(error_body).encode("utf-8")
            ),
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    return calls


@pytest.mark.parametrize(
    "status,error_code,retryable,expected_exception",
    [
        (
            400,
            "INVALID_RECEIPT",
            False,
            CardanoRejectedError,
        ),
        (
            409,
            "RECEIPT_CONFLICT",
            False,
            CardanoConflictError,
        ),
        (
            409,
            "CARDANO_VERIFICATION_FAILED",
            False,
            CardanoVerificationError,
        ),
        (
            502,
            "SUBMISSION_HASH_MISMATCH",
            True,
            CardanoReconciliationError,
        ),
        (
            503,
            "CARDANO_VERIFICATION_UNAVAILABLE",
            True,
            CardanoUnavailableError,
        ),
        (
            503,
            "SUBMISSION_REQUIRES_RECONCILIATION",
            True,
            CardanoReconciliationError,
        ),
        (
            500,
            "RECEIPT_REGISTRATION_FAILED",
            None,
            CardanoUnavailableError,
        ),
    ],
)
def test_structured_registration_error(
    monkeypatch,
    receipt,
    status,
    error_code,
    retryable,
    expected_exception,
):
    error_body = {
        "error": error_code,
    }

    if retryable is not None:
        error_body["retryable"] = retryable

    calls = mock_structured_http_error(
        monkeypatch,
        status,
        error_body,
    )

    with pytest.raises(expected_exception) as result:
        CardanoClient().register_receipt(receipt)

    assert type(result.value) is expected_exception
    assert result.value.error_code == error_code
    assert result.value.http_status == status
    assert result.value.retryable is retryable

    # The client must never automatically resubmit.
    assert len(calls) == 1


@pytest.mark.parametrize(
    "status,error_body",
    [
        (
            503,
            {
                "error": "INVALID_RECEIPT",
            },
        ),
        (
            400,
            {
                "error": "RECEIPT_CONFLICT",
            },
        ),
        (
            409,
            {
                "error": "CARDANO_VERIFICATION_FAILED",
                "retryable": True,
            },
        ),
        (
            503,
            {
                "error": "SUBMISSION_REQUIRES_RECONCILIATION",
                "retryable": False,
            },
        ),
        (
            503,
            {
                "error": "CARDANO_VERIFICATION_UNAVAILABLE",
                "retryable": "true",
            },
        ),
        (
            503,
            {
                "error": "CARDANO_VERIFICATION_UNAVAILABLE",
                "retryable": 1,
            },
        ),
        (
            503,
            {
                "error": "SUBMISSION_REQUIRES_RECONCILIATION",
            },
        ),
        (
            409,
            {
                "error": "CARDANO_VERIFICATION_FAILED",
            },
        ),
        (
            400,
            {
                "error": None,
            },
        ),
        (
            400,
            {
                "error": "   ",
            },
        ),
    ],
)
def test_inconsistent_structured_error_rejected(
    monkeypatch,
    receipt,
    status,
    error_body,
):
    calls = mock_structured_http_error(
        monkeypatch,
        status,
        error_body,
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().register_receipt(receipt)

    assert len(calls) == 1


def test_structured_receipt_retrieval_failure(
    monkeypatch,
):
    calls = mock_structured_http_error(
        monkeypatch,
        500,
        {
            "error": "RECEIPT_RETRIEVAL_FAILED",
        },
    )

    with pytest.raises(CardanoUnavailableError) as result:
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )

    assert result.value.error_code == (
        "RECEIPT_RETRIEVAL_FAILED"
    )

    assert result.value.http_status == 500
    assert result.value.retryable is None
    assert len(calls) == 1


def test_unknown_server_error_does_not_authorise_retry(
    monkeypatch,
    receipt,
):
    calls = mock_structured_http_error(
        monkeypatch,
        503,
        {
            "error": "UNKNOWN_SERVER_ERROR",
            "retryable": True,
        },
    )

    with pytest.raises(CardanoUnavailableError) as result:
        CardanoClient().register_receipt(receipt)

    assert result.value.retryable is None
    assert result.value.error_code is None
    assert len(calls) == 1


def test_unknown_conflict_is_not_confirmed_conflict(
    monkeypatch,
    receipt,
):
    mock_structured_http_error(
        monkeypatch,
        409,
        {
            "error": "UNKNOWN_CONFLICT",
        },
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().register_receipt(receipt)


def test_error_envelope_is_not_successful_registration(
    monkeypatch,
    receipt,
    envelope,
):
    error_body = {
        **envelope,
        "error": "SUBMISSION_REQUIRES_RECONCILIATION",
        "retryable": True,
    }

    calls = mock_structured_http_error(
        monkeypatch,
        503,
        error_body,
    )

    with pytest.raises(CardanoReconciliationError):
        CardanoClient().register_receipt(receipt)

    assert len(calls) == 1


def test_verification_failure_preserves_conflict_interface():
    assert issubclass(
        CardanoVerificationError,
        CardanoConflictError,
    )


def test_reconciliation_preserves_unavailable_interface():
    assert issubclass(
        CardanoReconciliationError,
        CardanoUnavailableError,
    )


@pytest.mark.parametrize(
    "raw",
    [
        b'{"error":"RECEIPT_CONFLICT","error":"OTHER"}',
        b'{"error":"RECEIPT_CONFLICT","value":NaN}',
        b"<html>Unexpected server error</html>",
        b"[]",
        b"x" * (cardano_client.MAX_RESPONSE_BYTES + 1),
    ],
)
def test_malformed_structured_error_response(
    monkeypatch,
    receipt,
    raw,
):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            409,
            "Conflict",
            {},
            BytesIO(raw),
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().register_receipt(receipt)


def test_error_body_read_timeout(
    monkeypatch,
):
    class BrokenResponse(BytesIO):

        def read(self, *args, **kwargs):
            raise TimeoutError(
                "Error response read timed out"
            )

    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            503,
            "Unavailable",
            {},
            BrokenResponse(),
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoUnavailableError):
        CardanoClient().get_receipt_by_request_id(
            REQUEST_ID
        )


def test_http_error_response_is_closed(
    monkeypatch,
    receipt,
):
    response_body = BytesIO(
        b'{"error":"RECEIPT_CONFLICT"}'
    )

    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            409,
            "Conflict",
            {},
            response_body,
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoConflictError):
        CardanoClient().register_receipt(receipt)

    assert response_body.closed


def test_registration_timeout_does_not_resubmit(
    monkeypatch,
    receipt,
):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request)

        raise TimeoutError(
            "Registration response timed out"
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoUnavailableError):
        CardanoClient().register_receipt(receipt)

    assert len(calls) == 1
    assert calls[0].get_method() == "POST"

# ---------------------------------------------------------
# Final Cardano compatibility regression
# ---------------------------------------------------------


@pytest.mark.parametrize(
    "error_code",
    [
        "WALLET_REGISTRATION_BUSY",
        "BACKEND_WALLET_UTXOS_UNAVAILABLE",
    ],
)
def test_wallet_availability_error_mapping(
    monkeypatch,
    receipt,
    error_code,
):
    calls = mock_structured_http_error(
        monkeypatch,
        503,
        {
            "error": error_code,
            "retryable": True,
        },
    )

    with pytest.raises(CardanoUnavailableError) as result:
        CardanoClient().register_receipt(receipt)

    assert result.value.error_code == error_code
    assert result.value.http_status == 503
    assert result.value.retryable is True
    assert len(calls) == 1


@pytest.mark.parametrize(
    "error_code",
    [
        "WALLET_REGISTRATION_BUSY",
        "BACKEND_WALLET_UTXOS_UNAVAILABLE",
    ],
)
@pytest.mark.parametrize(
    "status, retryability",
    [
        (500, {"retryable": True}),
        (503, {"retryable": False}),
        (503, {"retryable": "true"}),
        (503, {"retryable": None}),
        (503, {}),
    ],
)
def test_invalid_wallet_availability_error(
    monkeypatch,
    receipt,
    error_code,
    status,
    retryability,
):
    calls = mock_structured_http_error(
        monkeypatch,
        status,
        {
            "error": error_code,
            **retryability,
        },
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().register_receipt(receipt)

    assert len(calls) == 1


def test_incomplete_registration_response(
    monkeypatch,
    receipt,
):
    from http.client import IncompleteRead

    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request)
        raise IncompleteRead(b"partial response")

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoUnavailableError) as result:
        CardanoClient().register_receipt(receipt)

    assert result.value.retryable is None
    assert len(calls) == 1
    assert calls[0].get_method() == "POST"


def test_incomplete_http_error_response(
    monkeypatch,
    receipt,
):
    from http.client import IncompleteRead

    class BrokenResponse(BytesIO):

        def read(self, *args, **kwargs):
            raise IncompleteRead(b"partial error")

    response_body = BrokenResponse()

    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            503,
            "Unavailable",
            {},
            response_body,
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(CardanoUnavailableError) as result:
        CardanoClient().register_receipt(receipt)

    assert result.value.http_status == 503
    assert result.value.retryable is None
    assert response_body.closed

# Consolidated Cardano authentication regression

MOCK_CARDANO_SERVICE_TOKEN = (
    "DeepProof_Mock_Test_Token_0123456789"
)


@pytest.fixture(autouse=True)
def configure_mock_cardano_authentication(monkeypatch):
    """Configure isolated authentication for mocked HTTP tests."""

    monkeypatch.setenv(
        "DEEPPROOF_CARDANO_SERVICE_TOKEN",
        MOCK_CARDANO_SERVICE_TOKEN,
    )

    def unexpected_network_call(*args, **kwargs):
        pytest.fail("Unexpected live Cardano network communication")

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        unexpected_network_call,
    )


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "short",
        "a" * 31,
        "a" * 257,
        "a" * 32 + " ",
        "a" * 32 + "!",
        "a" * 32 + "\n",
    ],
)
@pytest.mark.parametrize("operation", ["lookup", "register"])
def test_invalid_service_authentication_fails_closed(
    monkeypatch,
    receipt,
    token,
    operation,
):
    if token is None:
        monkeypatch.delenv(
            "DEEPPROOF_CARDANO_SERVICE_TOKEN",
            raising=False,
        )
    else:
        monkeypatch.setenv(
            "DEEPPROOF_CARDANO_SERVICE_TOKEN",
            token,
        )

    def unexpected_network_call(*args, **kwargs):
        pytest.fail("Invalid authentication reached transport")

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        unexpected_network_call,
    )

    client = CardanoClient()

    with pytest.raises(CardanoUnavailableError) as result:
        if operation == "lookup":
            client.get_receipt_by_request_id(REQUEST_ID)
        else:
            client.register_receipt(receipt)

    assert result.value.error_code == (
        "SERVICE_AUTHENTICATION_UNAVAILABLE"
    )
    assert result.value.retryable is False


@pytest.mark.parametrize("operation", ["lookup", "register"])
def test_cardano_service_bearer_header(
    monkeypatch,
    receipt,
    envelope,
    operation,
):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request)

        assert request.get_header("Authorization") == (
            "Bearer " + MOCK_CARDANO_SERVICE_TOKEN
        )

        assert request.get_header("Accept") == (
            "application/json"
        )

        assert request.full_url.startswith(
            "http://127.0.0.1:3001/"
        )

        return BytesIO(
            json.dumps(envelope).encode("utf-8")
        )

    monkeypatch.setattr(
        cardano_client,
        "urlopen",
        fake_urlopen,
    )

    client = CardanoClient()

    if operation == "lookup":
        result = client.get_receipt_by_request_id(REQUEST_ID)
    else:
        result = client.register_receipt(receipt)

    assert result == envelope
    assert len(calls) == 1


@pytest.mark.parametrize(
    "status, error_code, expected_exception",
    [
        (
            401,
            "SERVICE_AUTHENTICATION_REQUIRED",
            CardanoRejectedError,
        ),
        (
            503,
            "SERVICE_AUTHENTICATION_UNAVAILABLE",
            CardanoUnavailableError,
        ),
    ],
)
@pytest.mark.parametrize("operation", ["lookup", "register"])
def test_service_authentication_error_is_not_retried(
    monkeypatch,
    receipt,
    status,
    error_code,
    expected_exception,
    operation,
):
    calls = mock_structured_http_error(
        monkeypatch,
        status,
        {
            "error": error_code,
            "retryable": False,
        },
    )

    client = CardanoClient()

    with pytest.raises(expected_exception) as result:
        if operation == "lookup":
            client.get_receipt_by_request_id(REQUEST_ID)
        else:
            client.register_receipt(receipt)

    assert type(result.value) is expected_exception
    assert result.value.error_code == error_code
    assert result.value.http_status == status
    assert result.value.retryable is False
    assert len(calls) == 1


@pytest.mark.parametrize(
    "status, error_code, retryability",
    [
        (403, "SERVICE_AUTHENTICATION_REQUIRED", False),
        (500, "SERVICE_AUTHENTICATION_UNAVAILABLE", False),
        (401, "SERVICE_AUTHENTICATION_REQUIRED", True),
        (503, "SERVICE_AUTHENTICATION_UNAVAILABLE", True),
        (401, "SERVICE_AUTHENTICATION_REQUIRED", "false"),
        (503, "SERVICE_AUTHENTICATION_UNAVAILABLE", None),
    ],
)
def test_inconsistent_authentication_error_rejected(
    monkeypatch,
    receipt,
    status,
    error_code,
    retryability,
):
    calls = mock_structured_http_error(
        monkeypatch,
        status,
        {
            "error": error_code,
            "retryable": retryability,
        },
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().register_receipt(receipt)

    assert len(calls) == 1


@pytest.mark.parametrize(
    "status, error_code",
    [
        (401, "SERVICE_AUTHENTICATION_REQUIRED"),
        (503, "SERVICE_AUTHENTICATION_UNAVAILABLE"),
    ],
)
def test_authentication_error_requires_retryability(
    monkeypatch,
    receipt,
    status,
    error_code,
):
    calls = mock_structured_http_error(
        monkeypatch,
        status,
        {"error": error_code},
    )

    with pytest.raises(CardanoResponseError):
        CardanoClient().register_receipt(receipt)

    assert len(calls) == 1
