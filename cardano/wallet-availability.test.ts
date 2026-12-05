import assert from "node:assert/strict";
import { test } from "node:test";

import {
  classifyWalletAvailabilityFailure,
  WalletAvailabilityError,
  type WalletAvailabilityCode
} from "./wallet-availability";

const initialization =
  "BACKEND_WALLET_INITIALIZATION_FAILED";

const lookup =
  "BACKEND_WALLET_UTXO_LOOKUP_FAILED";

const configurationFailures = [
  "BLOCKFROST_CONFIGURATION_MISSING",
  "UNSUPPORTED_CARDANO_NETWORK",
  "BACKEND_WALLET_MNEMONIC_MISSING",
  "INVALID_BACKEND_WALLET_MNEMONIC",
  "INVALID_BACKEND_WALLET_NETWORK",
  "INVALID_BACKEND_WALLET_ADDRESS",
  "INVALID_BACKEND_WALLET_KEY_HASH"
];

for (const code of configurationFailures) {
  test(`Configuration failure is not retryable: ${code}`, () => {
    assert.deepEqual(
      classifyWalletAvailabilityFailure(
        initialization,
        new Error(code)
      ),
      {
        error: initialization,
        retryable: false
      }
    );
  });
}

const transientCases: unknown[] = [
  new Error("ETIMEDOUT"),
  new Error("ECONNRESET"),
  new Error("HTTP_503"),
  new Error("Provider unavailable"),
  undefined,
  null,
  "Unexpected provider failure"
];

for (const [index, cause] of transientCases.entries()) {
  test(`Initialization failure ${index} remains retryable`, () => {
    assert.deepEqual(
      classifyWalletAvailabilityFailure(
        initialization,
        cause
      ),
      {
        error: initialization,
        retryable: true
      }
    );
  });
}

for (const [index, cause] of transientCases.entries()) {
  test(`UTXO lookup failure ${index} remains retryable`, () => {
    assert.deepEqual(
      classifyWalletAvailabilityFailure(
        lookup,
        cause
      ),
      {
        error: lookup,
        retryable: true
      }
    );
  });
}

test("Provider error details are not exposed", () => {
  const failure = classifyWalletAvailabilityFailure(
    initialization,
    new Error("PRIVATE_PROVIDER_DETAILS")
  );

  assert.equal(
    JSON.stringify(failure).includes(
      "PRIVATE_PROVIDER_DETAILS"
    ),
    false
  );

  assert.deepEqual(
    Object.keys(failure).sort(),
    ["error", "retryable"]
  );
});

test("UTXO lookup does not become configuration failure", () => {
  assert.equal(
    classifyWalletAvailabilityFailure(
      lookup,
      new Error("BLOCKFROST_CONFIGURATION_MISSING")
    ).retryable,
    true
  );
});

test("Unsupported classification is rejected", () => {
  assert.throws(
    () => classifyWalletAvailabilityFailure(
      "SUBMISSION_FAILED" as WalletAvailabilityCode,
      new Error("unknown")
    ),
    /INVALID_WALLET_AVAILABILITY_CODE/
  );
});

test("Typed configuration failure preserves safe contract", () => {
  const error = new WalletAvailabilityError(
    initialization,
    new Error("BACKEND_WALLET_MNEMONIC_MISSING")
  );

  assert.ok(error instanceof Error);
  assert.ok(error instanceof WalletAvailabilityError);

  assert.equal(error.message, initialization);

  assert.deepEqual(error.failure, {
    error: initialization,
    retryable: false
  });
});

test("Typed temporary failure preserves safe contract", () => {
  const error = new WalletAvailabilityError(
    lookup,
    new Error("PRIVATE_NETWORK_DETAILS")
  );

  assert.deepEqual(error.failure, {
    error: lookup,
    retryable: true
  });

  assert.equal(
    JSON.stringify(error).includes(
      "PRIVATE_NETWORK_DETAILS"
    ),
    false
  );
});