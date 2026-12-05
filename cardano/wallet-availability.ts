export type WalletAvailabilityCode =
  | "BACKEND_WALLET_INITIALIZATION_FAILED"
  | "BACKEND_WALLET_UTXO_LOOKUP_FAILED";

export interface WalletAvailabilityFailure {
  error: WalletAvailabilityCode;
  retryable: boolean;
}

const configurationFailures = new Set([
  "BLOCKFROST_CONFIGURATION_MISSING",
  "UNSUPPORTED_CARDANO_NETWORK",
  "BACKEND_WALLET_MNEMONIC_MISSING",
  "INVALID_BACKEND_WALLET_MNEMONIC",
  "INVALID_BACKEND_WALLET_NETWORK",
  "INVALID_BACKEND_WALLET_ADDRESS",
  "INVALID_BACKEND_WALLET_KEY_HASH"
]);

export function classifyWalletAvailabilityFailure(
  code: WalletAvailabilityCode,
  cause: unknown
): WalletAvailabilityFailure {
  if (
    code !== "BACKEND_WALLET_INITIALIZATION_FAILED" &&
    code !== "BACKEND_WALLET_UTXO_LOOKUP_FAILED"
  ) {
    throw new Error("INVALID_WALLET_AVAILABILITY_CODE");
  }

  const configurationFailure =
    code === "BACKEND_WALLET_INITIALIZATION_FAILED" &&
    cause instanceof Error &&
    configurationFailures.has(cause.message);

  return {
    error: code,
    retryable: !configurationFailure
  };
}

export class WalletAvailabilityError extends Error {
  readonly failure: WalletAvailabilityFailure;

  constructor(
    code: WalletAvailabilityCode,
    cause: unknown
  ) {
    super(code);

    this.name = "WalletAvailabilityError";
    this.failure = classifyWalletAvailabilityFailure(
      code,
      cause
    );
  }
}