"""
DeepProof - Backend Configuration

Owner: Person 2 (local preparation)

Defines configurable settings for the
Cardano verification service integration.
"""

import os


# --------------------------------------------------
# 1. Cardano service configuration
# --------------------------------------------------

CARDANO_SERVICE_BASE_URL = os.getenv(
    "CARDANO_SERVICE_BASE_URL",
    "http://127.0.0.1:3001",
).rstrip("/")


CARDANO_VERIFY_ENDPOINT = (
    "/api/cardano/verify-commitment"
)


CARDANO_TIMEOUT_SECONDS = 10.0


# --------------------------------------------------
# 2. Cardano network configuration
# --------------------------------------------------

CARDANO_NETWORK = "preprod"

CARDANO_METADATA_LABEL = 2026
