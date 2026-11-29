"""
DeepProof - Cardano Verification HTTP Client

Owner: Person 2
Reference: Receipt Verification Implementation Plan v3

Communicates with Person 4's Cardano
verification service.
"""

from pydantic import ValidationError

import httpx

from backend.app.config import (
    CARDANO_SERVICE_BASE_URL,
    CARDANO_VERIFY_ENDPOINT,
    CARDANO_TIMEOUT_SECONDS,
)

from backend.app.models.receipt_verification import (
    ReceiptEnvelope,
    CardanoVerificationResult,
)

# --------------------------------------------------
# 1. Cardano client exceptions
# --------------------------------------------------

class CardanoClientError(Exception):
    """Base exception for Cardano client failures."""


class CardanoServiceUnavailable(CardanoClientError):
    """Cardano verification service cannot be reached."""


class CardanoServiceHTTPError(CardanoClientError):
    """Cardano verification service returned an HTTP error."""


class CardanoServiceInvalidResponse(CardanoClientError):
    """Cardano verification service returned invalid data."""


# --------------------------------------------------
# 2. Cardano verification client
# --------------------------------------------------

class CardanoVerificationClient:

    def __init__(
        self,
        base_url: str = CARDANO_SERVICE_BASE_URL,
        timeout: float = CARDANO_TIMEOUT_SECONDS,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    async def verify_commitment(
        self,
        envelope: ReceiptEnvelope,
    ) -> CardanoVerificationResult:
        """
        Send the complete receipt envelope to the
        Cardano verification service.

        Returns a validated Cardano verification result.
        """

        url = (
            f"{self.base_url}"
            f"{CARDANO_VERIFY_ENDPOINT}"
        )

        payload = envelope.model_dump(mode="json")

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                transport=self.transport,
                follow_redirects=False,
            ) as client:

                response = await client.post(
                    url,
                    json=payload,
                    headers={
                        "Accept": "application/json",
                    },
                )

                response.raise_for_status()

        except httpx.TimeoutException as exc:
            raise CardanoServiceUnavailable(
                "Cardano verification service timed out."
            ) from exc

        except httpx.HTTPStatusError as exc:
            raise CardanoServiceHTTPError(
                f"Cardano service returned HTTP "
                f"{exc.response.status_code}."
            ) from exc

        except httpx.RequestError as exc:
            raise CardanoServiceUnavailable(
                "Cardano verification service "
                "could not be reached."
            ) from exc

        try:
            data = response.json()

        except ValueError as exc:
            raise CardanoServiceInvalidResponse(
                "Cardano service returned invalid JSON."
            ) from exc

        if not isinstance(data, dict):
            raise CardanoServiceInvalidResponse(
                "Cardano service response must "
                "be a JSON object."
            )

        try:
            result = CardanoVerificationResult.model_validate(
                data
            )

        except ValidationError as exc:
            raise CardanoServiceInvalidResponse(
                "Cardano service response failed validation."
            ) from exc

        if result.status == "VALID":

            if result.txHash != envelope.cardano.txHash:
                raise CardanoServiceInvalidResponse(
                    "Cardano response transaction hash "
                    "does not match the submitted receipt."
                )

        return result
