
import "dotenv/config";

import {
  computeReceiptCommitment
} from "./receipt-commitment";

import {
  RECEIPT_METADATA_LABEL,
  RECEIPT_METADATA_VERSION
} from "./receipt-metadata";

const BLOCKFROST_URL =
  "https://cardano-preprod.blockfrost.io/api/v0";

const HEX_64 = /^[a-f0-9]{64}$/;

export type CardanoVerificationStatus =
  | "VALID"
  | "INVALID"
  | "PENDING"
  | "MISSING"
  | "UNAVAILABLE";

export interface CardanoVerificationResult {
  cardanoCommitmentValid: boolean | null;
  status: CardanoVerificationStatus;
  network: "preprod";
  metadataLabel: number;
  txHash: string | null;
  computedCommitment: string | null;
  onChainCommitment: string | null;
  errorCode: string | null;
}

function isObject(
  value: unknown
): value is Record<string, unknown> {
  return (
    typeof value === "object" &&
    value !== null &&
    !Array.isArray(value)
  );
}

export async function verifyCardanoCommitment(
  envelope: unknown
): Promise<CardanoVerificationResult> {

  const result: CardanoVerificationResult = {
    cardanoCommitmentValid: null,
    status: "UNAVAILABLE",
    network: "preprod",
    metadataLabel: RECEIPT_METADATA_LABEL,
    txHash: null,
    computedCommitment: null,
    onChainCommitment: null,
    errorCode: null
  };

  function finish(
    status: CardanoVerificationStatus,
    valid: boolean | null,
    errorCode: string | null = null
  ): CardanoVerificationResult {
    return {
      ...result,
      status,
      cardanoCommitmentValid: valid,
      errorCode
    };
  }

  // 1. Validate receipt envelope

  if (
    !isObject(envelope) ||
    !isObject(envelope.receipt) ||
    !isObject(envelope.cardano)
  ) {
    return finish(
      "INVALID",
      false,
      "INVALID_RECEIPT_ENVELOPE"
    );
  }

  const receipt = envelope.receipt;
  const cardano = envelope.cardano;

  // 2. Check supported versions and network

  if (receipt.version !== 1) {
    return finish(
      "INVALID",
      false,
      "UNSUPPORTED_RECEIPT_VERSION"
    );
  }

  if (cardano.network !== "preprod") {
    return finish(
      "INVALID",
      false,
      "UNSUPPORTED_NETWORK"
    );
  }

  if (
    cardano.metadataLabel !== RECEIPT_METADATA_LABEL
  ) {
    return finish(
      "INVALID",
      false,
      "INVALID_METADATA_LABEL"
    );
  }

  // 3. Validate salt and claimed commitment

  if (
    typeof envelope.salt !== "string" ||
    !HEX_64.test(envelope.salt)
  ) {
    return finish(
      "INVALID",
      false,
      "INVALID_SALT"
    );
  }

  if (
    typeof cardano.commitment !== "string" ||
    !HEX_64.test(cardano.commitment)
  ) {
    return finish(
      "INVALID",
      false,
      "INVALID_COMMITMENT"
    );
  }

  // 4. Independently recompute the commitment

  try {
    const salt = Buffer.from(
      envelope.salt,
      "hex"
    );

    result.computedCommitment =
      computeReceiptCommitment(receipt, salt);

  } catch {
    return finish(
      "INVALID",
      false,
      "COMMITMENT_COMPUTATION_FAILED"
    );
  }

  if (
    result.computedCommitment !==
    cardano.commitment
  ) {
    return finish(
      "INVALID",
      false,
      "RECEIPT_COMMITMENT_MISMATCH"
    );
  }

  // 5. Validate transaction reference

  if (
    cardano.txHash === null ||
    cardano.txHash === undefined ||
    cardano.txHash === ""
  ) {
    return finish(
      "MISSING",
      null,
      "TRANSACTION_HASH_MISSING"
    );
  }

  if (
    typeof cardano.txHash !== "string" ||
    !HEX_64.test(cardano.txHash)
  ) {
    return finish(
      "INVALID",
      false,
      "INVALID_TRANSACTION_HASH"
    );
  }

  result.txHash = cardano.txHash;

  // 6. Load Blockfrost configuration

  const projectId =
    process.env.BLOCKFROST_PROJECT_ID;

  if (!projectId) {
    return finish(
      "UNAVAILABLE",
      null,
      "BLOCKFROST_NOT_CONFIGURED"
    );
  }

  const headers = {
    project_id: projectId
  };

  try {

    // 7. Check transaction inclusion

    const txResponse = await fetch(
      `${BLOCKFROST_URL}/txs/${result.txHash}`,
      {
        headers,
        signal: AbortSignal.timeout(10000)
      }
    );

    if (txResponse.status === 404) {
      return finish(
        "UNAVAILABLE",
        null,
        "TRANSACTION_NOT_FOUND"
      );
    }

    if (!txResponse.ok) {
      return finish(
        "UNAVAILABLE",
        null,
        "TRANSACTION_LOOKUP_FAILED"
      );
    }

    const tx = await txResponse.json();

    if (
      !isObject(tx) ||
      tx.hash !== result.txHash ||
      typeof tx.block !== "string" ||
      !HEX_64.test(tx.block)
    ) {
      return finish(
        "UNAVAILABLE",
        null,
        "INVALID_TRANSACTION_RESPONSE"
      );
    }

    // 8. Retrieve on-chain metadata

    const metadataResponse = await fetch(
      `${BLOCKFROST_URL}/txs/${result.txHash}/metadata`,
      {
        headers,
        signal: AbortSignal.timeout(10000)
      }
    );

    if (!metadataResponse.ok) {
      return finish(
        "UNAVAILABLE",
        null,
        "METADATA_LOOKUP_FAILED"
      );
    }

    const metadata =
      await metadataResponse.json();

    if (!Array.isArray(metadata)) {
      return finish(
        "UNAVAILABLE",
        null,
        "INVALID_METADATA_RESPONSE"
      );
    }

    // 9. Locate DeepProof metadata label

    const entry = metadata.find(
      (item: unknown) =>
        isObject(item) &&
        String(item.label) ===
          String(RECEIPT_METADATA_LABEL)
    );

    if (!entry) {
      return finish(
        "INVALID",
        false,
        "METADATA_LABEL_NOT_FOUND"
      );
    }

    const value = entry.json_metadata;

    if (
      !isObject(value) ||
      value.v !== RECEIPT_METADATA_VERSION ||
      typeof value.hash !== "string" ||
      !HEX_64.test(value.hash)
    ) {
      return finish(
        "INVALID",
        false,
        "INVALID_ONCHAIN_METADATA"
      );
    }

    result.onChainCommitment = value.hash;

    // 10. Compare with independently computed hash

    if (
      result.onChainCommitment !==
      result.computedCommitment
    ) {
      return finish(
        "INVALID",
        false,
        "ONCHAIN_COMMITMENT_MISMATCH"
      );
    }

    return finish("VALID", true);

  } catch {
    return finish(
      "UNAVAILABLE",
      null,
      "BLOCKFROST_REQUEST_FAILED"
    );
  }
}
