import "dotenv/config";
import { randomUUID } from "node:crypto";

import express from "express";

import {
  requireCardanoServiceAuthentication
} from "./service-authentication";
import { MeshTxBuilder } from "@meshsdk/core";

import { getBackendWallet } from "./cardano-wallet";

import {
  WalletAvailabilityError
} from "./wallet-availability";

import {
  prepareReceiptRegistration,
  verifyTransactionIdentity
} from "./receipt-registration";

import {
  receiptDb,
  getReceiptByRequestId,
  saveUnsignedTransaction,
  persistSignedTransactionForSubmission,
  reserveReceiptSubmission,
  getReceiptRecoveryAction,
  saveSignedTransaction,
  markReceiptConfirmed,
  recordReceiptRegistrationError,
  recordIncludedTransactionFailure,
  hasOtherUnresolvedWalletTransaction,
  acquireWalletOperationOwnership,
  releaseWalletOperationOwnership,
  type StoredReceipt
} from "./receipt-store";

import {
  createReceiptMetadata,
  RECEIPT_METADATA_LABEL
} from "./receipt-metadata";

import {
  verifyCardanoCommitment
} from "./receipt-verification";

const app = express();

app.use(requireCardanoServiceAuthentication);

app.use(express.json({ limit: "1mb" }));

// Prevent direct browser access to the internal service
app.use((req, res, next) => {

  if (req.headers.origin) {
    res.status(403).json({
      error: "BROWSER_ACCESS_NOT_ALLOWED"
    });
    return;
  }

  next();
});

// Serialize wallet registration operations
let registrationQueue: Promise<void> =
  Promise.resolve();

function runRegistrationExclusive<T>(
  operation: () => Promise<T>
): Promise<T> {

  const result = registrationQueue.then(async () => {
    const ownerToken = randomUUID();

    if (!acquireWalletOperationOwnership(ownerToken)) {
      throw new Error("WALLET_OPERATION_OWNERSHIP_UNAVAILABLE");
    }

    let operationFailed = false;

    try {
      return await operation();
    } catch (error) {
      operationFailed = true;
      throw error;
    } finally {
      try {
        releaseWalletOperationOwnership(ownerToken);
      } catch {
        console.error("WALLET_OPERATION_RELEASE_FAILED");

        // Preserve the primary operation error if both
        // operation and release failed.
        if (!operationFailed) {
          throw new Error(
            "WALLET_OPERATION_RELEASE_FAILED"
          );
        }
      }
    }
  });

  registrationQueue = result.then(
    () => undefined,
    () => undefined
  );

  return result;
}

// Persist an operation failure before propagating it.
// Database failures must not be swallowed.
async function runRegistrationOperation<T>(
  receiptId: string,
  errorCode: string,
  operation: () => T | Promise<T>
): Promise<T> {
  try {
    return await operation();
  } catch (error) {
    recordReceiptRegistrationError(receiptId, errorCode);

    if (
      errorCode === "BACKEND_WALLET_INITIALIZATION_FAILED" ||
      errorCode === "BACKEND_WALLET_UTXO_LOOKUP_FAILED"
    ) {
      throw new WalletAvailabilityError(errorCode, error);
    }

    throw error;
  }
}

// Construct the portable receipt envelope
function createReceiptEnvelope(record: StoredReceipt) {

  return {
    receipt: JSON.parse(record.receipt_json),
    salt: record.salt,
    cardano: {
      network: record.network,
      metadataLabel: record.metadata_label,
      commitment: record.commitment,
      txHash: record.tx_hash,
      status: record.status
    }
  };
}

// Prevent another registration from spending inputs
// reserved by an unresolved transaction
function hasOtherUnresolvedTransaction(
  receiptId: string
): boolean {

  return hasOtherUnresolvedWalletTransaction(
    receiptId
  );
}

// Health check endpoint
app.get("/health", (_req, res) => {

  res.json({
    status: "Cardano server running",
    network: "preprod",
    registrationMode: "AUTOMATED_BACKEND_WALLET"
  });
});

// Retrieve the original persisted receipt by request ID.
// Internal backend access only.
app.get(
  "/api/cardano/receipts/by-request/:requestId",
  (req, res) => {

    try {

      const requestId = req.params.requestId;

      const requestIdPattern =
        /^req_[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;

      if (
        typeof requestId !== "string" ||
        !requestIdPattern.test(requestId)
      ) {
        res.status(400).json({
          error: "INVALID_REQUEST_ID"
        });
        return;
      }

      const record =
        getReceiptByRequestId(requestId);

      if (!record) {
        res.status(404).json({
          error: "RECEIPT_NOT_FOUND"
        });
        return;
      }

      res.setHeader("Cache-Control", "no-store");

      res.status(200).json(
        createReceiptEnvelope(record)
      );

    } catch {

      res.status(500).json({
        error: "RECEIPT_RETRIEVAL_FAILED"
      });

    }

  }
);

// Automated receipt registration endpoint
app.post(
  "/api/cardano/register-receipt",
  async (req, res) => {

    try {

      const body = req.body;

      if (
        !body ||
        typeof body !== "object" ||
        Array.isArray(body) ||
        Object.keys(body).length !== 1 ||
        !body.receipt ||
        typeof body.receipt !== "object" ||
        Array.isArray(body.receipt)
      ) {
        res.status(400).json({
          error: "INVALID_RECEIPT"
        });
        return;
      }

      const result = await runRegistrationExclusive(
        async () => {

          // Validate and persist the receipt
          const preparation =
            prepareReceiptRegistration(body.receipt);

          let record = preparation.record;

          // Reuse an already confirmed registration
          if (record.status === "CONFIRMED") {

            return {
              httpStatus: 200,
              body: {
                ...createReceiptEnvelope(record),
                reused: true
              }
            };
          }

          // Terminal receipts must not enter wallet processing.
          if (record.status === "FAILED") {
            return {
              httpStatus: 409,
              body: {
                ...createReceiptEnvelope(record),
                error: "CARDANO_VERIFICATION_FAILED",
                retryable: false
              }
            };
          }

          // Unknown or unsupported registration states fail closed.
          if (record.status !== "PENDING") {
            return {
              httpStatus: 503,
              body: {
                ...createReceiptEnvelope(record),
                error: "CARDANO_VERIFICATION_UNAVAILABLE",
                retryable: false
              }
            };
          }

          // Prevent new transactions while another
          // registration has unresolved inputs
          if (
            !record.unsigned_tx &&
            hasOtherUnresolvedTransaction(
              record.receipt_id
            )
          ) {

            record = recordReceiptRegistrationError(
              record.receipt_id,
              "WALLET_REGISTRATION_BUSY"
            );

            return {
              httpStatus: 503,
              body: {
                ...createReceiptEnvelope(record),
                error: "WALLET_REGISTRATION_BUSY",
                retryable: true
              }
            };
          }

          const {
            wallet,
            provider,
            address,
            paymentKeyHash
          } = await runRegistrationOperation(
            record.receipt_id,
            "BACKEND_WALLET_INITIALIZATION_FAILED",
            () => getBackendWallet()
          );

          // Build only when no transaction exists
          if (!record.unsigned_tx) {

            const utxos = await runRegistrationOperation(
              record.receipt_id,
              "BACKEND_WALLET_UTXO_LOOKUP_FAILED",
              () => wallet.getUtxos()
            );

            if (utxos.length === 0) {

              record = recordReceiptRegistrationError(
                record.receipt_id,
                "BACKEND_WALLET_UTXOS_UNAVAILABLE"
              );

              return {
                httpStatus: 503,
                body: {
                  ...createReceiptEnvelope(record),
                  error: "BACKEND_WALLET_UTXOS_UNAVAILABLE",
                  retryable: true
                }
              };
            }

            const unsignedTx = await runRegistrationOperation(
              record.receipt_id,
              "TRANSACTION_BUILD_FAILED",
              async () => {
                const metadata = createReceiptMetadata(
                  record.commitment
                );

                const txBuilder = new MeshTxBuilder({
                  fetcher: provider,
                  verbose: false
                });

                return await txBuilder
                  .txOut(address, [
                    {
                      unit: "lovelace",
                      quantity: "2000000"
                    }
                  ])
                  .metadataValue(
                    RECEIPT_METADATA_LABEL,
                    metadata[RECEIPT_METADATA_LABEL]
                  )
                  .changeAddress(address)
                  .selectUtxosFrom(utxos)
                  .complete();
              }
            );

            record = saveUnsignedTransaction(
              record.receipt_id,
              unsignedTx
            );
          }

          const unsignedTx = record.unsigned_tx;

          if (!unsignedTx) {
            throw new Error(
              "UNSIGNED_TRANSACTION_NOT_FOUND"
            );
          }

          // Automatically sign or reuse the stored
          // signed transaction
          const signedTx =
            record.signed_tx ??
            await runRegistrationOperation(
              record.receipt_id,
              "TRANSACTION_SIGNING_FAILED",
              () => wallet.signTx(unsignedTx, false)
            );

          // Verify transaction integrity and
          // expected backend wallet signer
          const txHash = await runRegistrationOperation(
            record.receipt_id,
            "TRANSACTION_IDENTITY_VERIFICATION_FAILED",
            () => verifyTransactionIdentity(
              unsignedTx,
              signedTx,
              paymentKeyHash
            )
          );

          if (
            record.tx_hash &&
            record.tx_hash !== txHash
          ) {
            record = recordReceiptRegistrationError(
              record.receipt_id,
              "STORED_TRANSACTION_HASH_MISMATCH"
            );

            throw new Error(
              "STORED_TRANSACTION_HASH_MISMATCH"
            );
          }

          // Persist signed transaction before
          // attempting network submission
          record = persistSignedTransactionForSubmission(
            record.receipt_id,
            signedTx,
            txHash
          );

          // Reconcile against the blockchain before
          // attempting submission
          const verification =
            await verifyCardanoCommitment(
              createReceiptEnvelope(record)
            );

          if (
            verification.cardanoCommitmentValid === true &&
            verification.status === "VALID"
          ) {

            record = markReceiptConfirmed(
              record.receipt_id,
              txHash
            );

            return {
              httpStatus: 200,
              body: {
                ...createReceiptEnvelope(record),
                reused: preparation.reused
              }
            };
          }

          if (
            verification.cardanoCommitmentValid === false
          ) {

            const definitiveFailureCodes = new Set([
              "METADATA_LABEL_NOT_FOUND",
              "INVALID_ONCHAIN_METADATA",
              "ONCHAIN_COMMITMENT_MISMATCH"
            ]);

            if (
              verification.status === "INVALID" &&
              verification.txHash === txHash &&
              verification.errorCode !== null &&
              definitiveFailureCodes.has(verification.errorCode)
            ) {
              record = recordIncludedTransactionFailure(
                record.receipt_id,
                txHash,
                verification.errorCode
              );
            } else {
              // Local integrity failures do not prove that
              // a persisted transaction is resolved.
              record = recordReceiptRegistrationError(
                record.receipt_id,
                "CARDANO_VERIFICATION_FAILED"
              );
            }

            return {
              httpStatus: 409,
              body: {
                ...createReceiptEnvelope(record),
                error: "CARDANO_VERIFICATION_FAILED",
                retryable: false
              }
            };
          }

          // Do not submit if verification failed
          // for reasons other than transaction absence
          if (
            verification.errorCode !==
            "TRANSACTION_NOT_FOUND"
          ) {

            record = recordReceiptRegistrationError(
              record.receipt_id,
              "CARDANO_VERIFICATION_UNAVAILABLE"
            );

            return {
              httpStatus: 503,
              body: {
                ...createReceiptEnvelope(record),
                error: "CARDANO_VERIFICATION_UNAVAILABLE",
                retryable: true
              }
            };
          }

          // Submit the exact persisted signed transaction.
          // Keep database persistence outside the submission
          // exception boundary.
          const recoveryAction = getReceiptRecoveryAction(
            record.receipt_id
          );

          if (
            recoveryAction !== "READY_FOR_RECONCILIATION" ||
            !reserveReceiptSubmission(
              record.receipt_id,
              signedTx,
              txHash
            )
          ) {
            record = recordReceiptRegistrationError(
              record.receipt_id,
              "SUBMISSION_REQUIRES_RECONCILIATION"
            );

            return {
              httpStatus: 503,
              body: {
                ...createReceiptEnvelope(record),
                error: "SUBMISSION_REQUIRES_RECONCILIATION",
                retryable: true
              }
            };
          }

          // ATTEMPTED has been durably committed.
          // A crash or ambiguous provider result cannot
          // authorize another submission attempt.
          let submittedHash: string;

          try {
            submittedHash = await provider.submitTx(signedTx);
          } catch {
            record = recordReceiptRegistrationError(
              record.receipt_id,
              "SUBMISSION_REQUIRES_RECONCILIATION"
            );

            return {
              httpStatus: 503,
              body: {
                ...createReceiptEnvelope(record),
                error: "SUBMISSION_REQUIRES_RECONCILIATION",
                retryable: true
              }
            };
          }

          if (submittedHash !== txHash) {
            record = recordReceiptRegistrationError(
              record.receipt_id,
              "SUBMISSION_HASH_MISMATCH"
            );

            return {
              httpStatus: 502,
              body: {
                ...createReceiptEnvelope(record),
                error: "SUBMISSION_HASH_MISMATCH",
                retryable: true
              }
            };
          }

          return {
            httpStatus: 200,
            body: {
              ...createReceiptEnvelope(record),
              reused: preparation.reused
            }
          };
        }
      );

      res.status(result.httpStatus).json(result.body);

    } catch (error) {

      if (error instanceof WalletAvailabilityError) {
        res.status(503).json(error.failure);
        return;
      }

      const errorCode =
        error instanceof Error
          ? error.message
          : "RECEIPT_REGISTRATION_FAILED";

      if (
        errorCode === "WALLET_OPERATION_OWNERSHIP_UNAVAILABLE"
      ) {
        res.status(503).json({
          error: "WALLET_REGISTRATION_BUSY",
          retryable: true
        });
        return;
      }

      if (
        errorCode === "WALLET_OPERATION_RELEASE_FAILED"
      ) {
        res.status(503).json({
          error: "WALLET_OPERATION_RELEASE_FAILED",
          retryable: false
        });
        return;
      }

      if (errorCode === "INVALID_RECEIPT") {

        res.status(400).json({
          error: "INVALID_RECEIPT"
        });
        return;
      }

      if (errorCode === "RECEIPT_CONFLICT") {

        res.status(409).json({
          error: "RECEIPT_CONFLICT"
        });
        return;
      }

      // Avoid exposing wallet credentials or
      // internal transaction details
      console.error("Automated receipt registration failed");

      res.status(500).json({
        error: "RECEIPT_REGISTRATION_FAILED"
      });
    }
  }
);

// Independent Cardano commitment verification endpoint
app.post(
  "/api/cardano/verify-commitment",
  async (req, res) => {

    try {

      const result =
        await verifyCardanoCommitment(req.body);

      res.status(200).json(result);

    } catch {

      console.error(
        "Cardano commitment verification failed"
      );

      res.status(500).json({
        cardanoCommitmentValid: null,
        status: "UNAVAILABLE",
        network: "preprod",
        metadataLabel: RECEIPT_METADATA_LABEL,
        txHash: null,
        computedCommitment: null,
        onChainCommitment: null,
        errorCode: "INTERNAL_VERIFICATION_ERROR"
      });
    }
  }
);

// Start the internal Cardano service
app.listen(3001, "127.0.0.1", () => {

  console.log(
    "Cardano server running at http://127.0.0.1:3001"
  );

  console.log(
    "Registration mode: AUTOMATED_BACKEND_WALLET"
  );
});