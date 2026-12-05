
import { DatabaseSync } from "node:sqlite";
import { isAbsolute, resolve } from "node:path";

function resolveReceiptDatabasePath(): string {
  const configuredPath = process.env.DEEPPROOF_RECEIPT_DB_PATH;

  if (configuredPath === undefined) {
    return resolve(
    /[\\/]dist$/.test(__dirname)
      ? resolve(__dirname, "..")
      : __dirname,
    "deepproof-receipts.db",
  );
  }

  const isWindowsDriveRootRelative =
    process.platform === "win32" &&
    /^[\\/](?![\\/])/.test(configuredPath);

  if (
    configuredPath.trim().length === 0 ||
    !isAbsolute(configuredPath) ||
    isWindowsDriveRootRelative
  ) {
    throw new Error(
      "DEEPPROOF_RECEIPT_DB_PATH must be a non-empty absolute path"
    );
  }

  return resolve(configuredPath);
}

const db = new DatabaseSync(resolveReceiptDatabasePath());

db.exec(`
  PRAGMA journal_mode = WAL;
  PRAGMA foreign_keys = ON;
  PRAGMA busy_timeout = 5000;

  CREATE TABLE IF NOT EXISTS receipts (
    receipt_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL UNIQUE,
    receipt_json TEXT NOT NULL,

    salt TEXT NOT NULL,
    commitment TEXT NOT NULL UNIQUE,

    network TEXT NOT NULL DEFAULT 'preprod',
    metadata_label INTEGER NOT NULL DEFAULT 2026,

    tx_hash TEXT UNIQUE,
    unsigned_tx TEXT,
    signed_tx TEXT,

    status TEXT NOT NULL DEFAULT 'PENDING'
      CHECK (
        status IN (
          'PENDING',
          'CONFIRMED',
          'FAILED',
          'UNAVAILABLE'
        )
      ),

    last_error TEXT,

    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
  );
`);

db.exec(`
  CREATE TABLE IF NOT EXISTS receipt_submission_intents (
    receipt_id TEXT PRIMARY KEY
      REFERENCES receipts(receipt_id),

    tx_hash TEXT NOT NULL UNIQUE,
    signed_tx TEXT NOT NULL,

    state TEXT NOT NULL
      CHECK (state IN ('READY', 'ATTEMPTED')),

    created_at TEXT NOT NULL,
    attempted_at TEXT,

    CHECK (
      (state = 'READY' AND attempted_at IS NULL)
      OR
      (state = 'ATTEMPTED' AND attempted_at IS NOT NULL)
    )
  );
`);

db.exec(`
  CREATE TABLE IF NOT EXISTS receipt_wallet_resolutions (
    receipt_id TEXT PRIMARY KEY
      REFERENCES receipts(receipt_id),

    tx_hash TEXT NOT NULL UNIQUE,
    signed_tx TEXT NOT NULL,

    resolution TEXT NOT NULL
      CHECK (resolution = 'ONCHAIN_INCLUDED'),

    verification_error TEXT NOT NULL
      CHECK (
        verification_error IN (
          'METADATA_LABEL_NOT_FOUND',
          'INVALID_ONCHAIN_METADATA',
          'ONCHAIN_COMMITMENT_MISMATCH'
        )
      ),

    resolved_at TEXT NOT NULL
  );
`);

export const receiptDb = db;

console.log("Receipt database initialised");

export interface StoredReceipt {
  receipt_id: string;
  request_id: string;
  receipt_json: string;
  salt: string;
  commitment: string;
  network: string;
  metadata_label: number;
  tx_hash: string | null;
  unsigned_tx: string | null;
  signed_tx: string | null;
  status: "PENDING" | "CONFIRMED" | "FAILED" | "UNAVAILABLE";
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface NewReceiptRecord {
  receiptId: string;
  requestId: string;
  receipt: Record<string, unknown>;
  salt: string;
  commitment: string;
}

// Retrieve receipt using receipt ID
export function getReceiptById(
  receiptId: string
): StoredReceipt | undefined {
  return db.prepare(`
    SELECT * FROM receipts
    WHERE receipt_id = ?
  `).get(receiptId) as StoredReceipt | undefined;
}

// Retrieve receipt using request ID
export function getReceiptByRequestId(
  requestId: string
): StoredReceipt | undefined {
  return db.prepare(`
    SELECT * FROM receipts
    WHERE request_id = ?
  `).get(requestId) as StoredReceipt | undefined;
}

// Store a new receipt
export function saveReceipt(
  record: NewReceiptRecord
): StoredReceipt {

  const timestamp = new Date()
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");

  db.prepare(`
    INSERT INTO receipts (
      receipt_id,
      request_id,
      receipt_json,
      salt,
      commitment,
      network,
      metadata_label,
      status,
      created_at,
      updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `).run(
    record.receiptId,
    record.requestId,
    JSON.stringify(record.receipt),
    record.salt,
    record.commitment,
    "preprod",
    2026,
    "PENDING",
    timestamp,
    timestamp
  );

  const saved = getReceiptById(record.receiptId);

  if (!saved) {
    throw new Error("Receipt storage failed");
  }

  return saved;
}

export function attachTransactionHash(
  receiptId: string,
  txHash: string
): StoredReceipt {

  if (!/^[a-f0-9]{64}$/.test(txHash)) {
    throw new Error("Invalid transaction hash");
  }

  const timestamp = new Date()
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");

  const result = db.prepare(`
    UPDATE receipts
    SET tx_hash = ?,
        updated_at = ?
    WHERE receipt_id = ?
      AND status IN ('PENDING', 'CONFIRMED')
      AND (tx_hash IS NULL OR tx_hash = ?)
  `).run(
    txHash,
    timestamp,
    receiptId,
    txHash
  );

  if (result.changes !== 1) {
    throw new Error(
      "Receipt not found or transaction hash conflict"
    );
  }

  const updated = getReceiptById(receiptId);

  if (!updated) {
    throw new Error("Receipt update failed");
  }

  return updated;
}

export function markReceiptConfirmed(
  receiptId: string,
  verifiedTxHash: string
): StoredReceipt {

  const timestamp = new Date()
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");

  const result = db.prepare(`
    UPDATE receipts
    SET status = 'CONFIRMED',
        last_error = NULL,
        updated_at = ?
    WHERE receipt_id = ?
      AND status IN ('PENDING', 'CONFIRMED')
      AND tx_hash = ?
  `).run(
    timestamp,
    receiptId,
    verifiedTxHash
  );

  if (result.changes !== 1) {
    throw new Error(
      "Receipt not found or transaction hash mismatch"
    );
  }

  const updated = getReceiptById(receiptId);

  if (!updated) {
    throw new Error("Confirmation update failed");
  }

  return updated;
}

export function saveUnsignedTransaction(
  receiptId: string,
  unsignedTx: string
): StoredReceipt {

  if (
    typeof unsignedTx !== "string" ||
    !/^(?:[a-fA-F0-9]{2})+$/.test(unsignedTx)
  ) {
    throw new Error("Invalid unsigned transaction");
  }

  const timestamp = new Date()
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");

  const result = db.prepare(`
    UPDATE receipts
    SET unsigned_tx = ?,
        updated_at = ?
    WHERE receipt_id = ?
      AND status = 'PENDING'
      AND tx_hash IS NULL
      AND signed_tx IS NULL
      AND (
        unsigned_tx IS NULL
        OR unsigned_tx = ?
      )
  `).run(
    unsignedTx,
    timestamp,
    receiptId,
    unsignedTx
  );

  if (result.changes !== 1) {
    throw new Error(
      "Receipt not found or transaction conflict"
    );
  }

  const updated = getReceiptById(receiptId);

  if (!updated) {
    throw new Error("Transaction storage failed");
  }

  return updated;
}

export function saveSignedTransaction(
  receiptId: string,
  signedTx: string,
  txHash: string
): StoredReceipt {

  if (
    typeof signedTx !== "string" ||
    !/^(?:[a-fA-F0-9]{2})+$/.test(signedTx)
  ) {
    throw new Error("Invalid signed transaction");
  }

  if (!/^[a-f0-9]{64}$/.test(txHash)) {
    throw new Error("Invalid transaction hash");
  }

  const timestamp = new Date()
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");

  const result = db.prepare(`
    UPDATE receipts
    SET signed_tx = ?,
        tx_hash = ?,
        updated_at = ?
    WHERE receipt_id = ?
      AND status = 'PENDING'
      AND unsigned_tx IS NOT NULL
      AND (
        signed_tx IS NULL
        OR signed_tx = ?
      )
      AND (
        tx_hash IS NULL
        OR tx_hash = ?
      )
  `).run(
    signedTx,
    txHash,
    timestamp,
    receiptId,
    signedTx,
    txHash
  );

  if (result.changes !== 1) {
    throw new Error(
      "Receipt not found or signed transaction conflict"
    );
  }

  const updated = getReceiptById(receiptId);

  if (!updated) {
    throw new Error("Signed transaction storage failed");
  }

  return updated;
}

// Persist registration errors without changing receipt identity
// or any persisted transaction information.
export function recordReceiptRegistrationError(
  receiptId: string,
  errorCode: string
): StoredReceipt {

  const permittedErrors = new Set([
    "WALLET_REGISTRATION_BUSY",
    "BACKEND_WALLET_UTXOS_UNAVAILABLE",
    "CARDANO_VERIFICATION_UNAVAILABLE",
    "SUBMISSION_HASH_MISMATCH",
    "SUBMISSION_REQUIRES_RECONCILIATION",
    "CARDANO_VERIFICATION_FAILED",
    "BACKEND_WALLET_INITIALIZATION_FAILED",
    "BACKEND_WALLET_UTXO_LOOKUP_FAILED",
    "TRANSACTION_BUILD_FAILED",
    "TRANSACTION_SIGNING_FAILED",
    "TRANSACTION_IDENTITY_VERIFICATION_FAILED",
    "STORED_TRANSACTION_HASH_MISMATCH"
  ]);

  if (!permittedErrors.has(errorCode)) {
    throw new Error("INVALID_REGISTRATION_ERROR_CODE");
  }

  const timestamp = new Date()
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");

  const result = db.prepare(`
    UPDATE receipts
    SET last_error = CASE
          WHEN ? = 'WALLET_REGISTRATION_BUSY'
            AND last_error IS NOT NULL
          THEN last_error
          ELSE ?
        END,
        updated_at = ?
    WHERE receipt_id = ?
      AND status = 'PENDING'
  `).run(
    errorCode,
    errorCode,
    timestamp,
    receiptId
  );

  if (result.changes !== 1) {
    throw new Error("REGISTRATION_ERROR_PERSISTENCE_FAILED");
  }

  const updated = getReceiptById(receiptId);

  if (!updated) {
    throw new Error("REGISTRATION_ERROR_PERSISTENCE_FAILED");
  }

  return updated;
}

// Record a definitive receipt verification failure.
// This transition does NOT establish transaction resolution
// and must NOT independently release wallet protection.
export function markReceiptVerificationFailed(
  receiptId: string,
  expectedTxHash: string,
  verificationErrorCode: string
): StoredReceipt {

  const permittedFailures = new Set([
    "METADATA_LABEL_NOT_FOUND",
    "INVALID_ONCHAIN_METADATA",
    "ONCHAIN_COMMITMENT_MISMATCH"
  ]);

  if (
    !/^[a-f0-9]{64}$/.test(expectedTxHash) ||
    !permittedFailures.has(verificationErrorCode)
  ) {
    throw new Error("INVALID_PERMANENT_FAILURE_CONTEXT");
  }

  const timestamp = new Date()
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");

  const result = db.prepare(`
    UPDATE receipts
    SET status = 'FAILED',
        last_error = ?,
        updated_at = ?
    WHERE receipt_id = ?
      AND status = 'PENDING'
      AND tx_hash = ?
      AND unsigned_tx IS NOT NULL
      AND signed_tx IS NOT NULL
  `).run(
    verificationErrorCode,
    timestamp,
    receiptId,
    expectedTxHash
  );

  if (result.changes !== 1) {
    throw new Error("PERMANENT_FAILURE_PERSISTENCE_FAILED");
  }

  const updated = getReceiptById(receiptId);

  if (!updated) {
    throw new Error("PERMANENT_FAILURE_PERSISTENCE_FAILED");
  }

  return updated;
}


export interface ReceiptSubmissionIntent {
  receipt_id: string;
  tx_hash: string;
  signed_tx: string;
  state: "READY" | "ATTEMPTED";
  created_at: string;
  attempted_at: string | null;
}

export function getReceiptSubmissionIntent(
  receiptId: string
): ReceiptSubmissionIntent | undefined {
  return db.prepare(`
    SELECT *
    FROM receipt_submission_intents
    WHERE receipt_id = ?
  `).get(receiptId) as ReceiptSubmissionIntent | undefined;
}

function submissionTimestamp(): string {
  return new Date()
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");
}

function validateSubmissionIdentity(
  signedTx: string,
  txHash: string
): void {
  if (
    typeof signedTx !== "string" ||
    !/^(?:[a-fA-F0-9]{2})+$/.test(signedTx)
  ) {
    throw new Error("INVALID_SUBMISSION_SIGNED_TRANSACTION");
  }

  if (
    typeof txHash !== "string" ||
    !/^[a-f0-9]{64}$/.test(txHash)
  ) {
    throw new Error("INVALID_SUBMISSION_TRANSACTION_HASH");
  }
}

/**
 * Atomically persist the signed transaction and READY intent.
 *
 * A previously signed receipt without an intent is legacy
 * state with unknown submission history. Never infer READY.
 */
export function persistSignedTransactionForSubmission(
  receiptId: string,
  signedTx: string,
  txHash: string
): StoredReceipt {
  validateSubmissionIdentity(signedTx, txHash);

  db.exec("BEGIN IMMEDIATE");

  try {
    const before = getReceiptById(receiptId);

    if (
      !before ||
      before.status !== "PENDING" ||
      !before.unsigned_tx
    ) {
      throw new Error("SUBMISSION_RECEIPT_NOT_ELIGIBLE");
    }

    const intent = getReceiptSubmissionIntent(receiptId);

    if (intent) {
      if (
        intent.tx_hash !== txHash ||
        intent.signed_tx !== signedTx ||
        before.tx_hash !== txHash ||
        before.signed_tx !== signedTx
      ) {
        throw new Error("SUBMISSION_IDENTITY_CONFLICT");
      }

      db.exec("COMMIT");
      return before;
    }

    if (before.signed_tx !== null || before.tx_hash !== null) {
      if (
        before.signed_tx !== signedTx ||
        before.tx_hash !== txHash
      ) {
        throw new Error("LEGACY_SUBMISSION_IDENTITY_CONFLICT");
      }

      // Preserve legacy identity without authorizing submission.
      db.exec("COMMIT");
      return before;
    }

    const saved = saveSignedTransaction(
      receiptId,
      signedTx,
      txHash
    );

    db.prepare(`
      INSERT INTO receipt_submission_intents (
        receipt_id,
        tx_hash,
        signed_tx,
        state,
        created_at,
        attempted_at
      )
      VALUES (?, ?, ?, 'READY', ?, NULL)
    `).run(
      receiptId,
      txHash,
      signedTx,
      submissionTimestamp()
    );

    const persisted = getReceiptSubmissionIntent(receiptId);

    if (
      !persisted ||
      persisted.state !== "READY" ||
      persisted.tx_hash !== txHash ||
      persisted.signed_tx !== signedTx
    ) {
      throw new Error("SUBMISSION_INTENT_PERSISTENCE_FAILED");
    }

    db.exec("COMMIT");

    return saved;
  } catch (error) {
    db.exec("ROLLBACK");
    throw error;
  }
}

/**
 * Compare-and-set reservation.
 *
 * Commit ATTEMPTED before allowing any provider call.
 * ATTEMPTED must never transition back to READY.
 */
export function reserveReceiptSubmission(
  receiptId: string,
  signedTx: string,
  txHash: string
): boolean {
  validateSubmissionIdentity(signedTx, txHash);

  db.exec("BEGIN IMMEDIATE");

  try {
    const record = getReceiptById(receiptId);
    const intent = getReceiptSubmissionIntent(receiptId);

    if (
      !record ||
      record.status !== "PENDING" ||
      !record.unsigned_tx ||
      record.signed_tx !== signedTx ||
      record.tx_hash !== txHash ||
      !intent ||
      intent.signed_tx !== signedTx ||
      intent.tx_hash !== txHash ||
      intent.state !== "READY"
    ) {
      db.exec("COMMIT");
      return false;
    }

    const changed = db.prepare(`
      UPDATE receipt_submission_intents
      SET state = 'ATTEMPTED',
          attempted_at = ?
      WHERE receipt_id = ?
        AND tx_hash = ?
        AND signed_tx = ?
        AND state = 'READY'
        AND attempted_at IS NULL
    `).run(
      submissionTimestamp(),
      receiptId,
      txHash,
      signedTx
    );

    if (changed.changes !== 1) {
      throw new Error("SUBMISSION_RESERVATION_FAILED");
    }

    const reserved = getReceiptSubmissionIntent(receiptId);

    if (
      !reserved ||
      reserved.state !== "ATTEMPTED" ||
      !reserved.attempted_at
    ) {
      throw new Error("SUBMISSION_RESERVATION_NOT_DURABLE");
    }

    db.exec("COMMIT");
    return true;
  } catch (error) {
    db.exec("ROLLBACK");
    throw error;
  }
}

/**
 * Recovery classification does not contact a provider
 * or mutate the original receipt.
 */
export function getReceiptRecoveryAction(
  receiptId: string
):
  | "NOT_FOUND"
  | "TERMINAL"
  | "BUILD_REQUIRED"
  | "SIGN_REQUIRED"
  | "READY_FOR_RECONCILIATION"
  | "RECONCILE_ONLY"
  | "INCONSISTENT" {

  const record = getReceiptById(receiptId);

  if (!record) {
    return "NOT_FOUND";
  }

  if (record.status !== "PENDING") {
    return "TERMINAL";
  }

  const intent = getReceiptSubmissionIntent(receiptId);

  if (!record.unsigned_tx) {
    return (
      record.signed_tx || record.tx_hash || intent
    ) ? "INCONSISTENT" : "BUILD_REQUIRED";
  }

  if (!record.signed_tx && !record.tx_hash && !intent) {
    return "SIGN_REQUIRED";
  }

  if (!record.signed_tx || !record.tx_hash) {
    return "INCONSISTENT";
  }

  if (!intent) {
    return "RECONCILE_ONLY";
  }

  if (
    intent.signed_tx !== record.signed_tx ||
    intent.tx_hash !== record.tx_hash
  ) {
    return "INCONSISTENT";
  }

  return intent.state === "READY"
    ? "READY_FOR_RECONCILIATION"
    : "RECONCILE_ONLY";
}

export function recordIncludedTransactionFailure(
  receiptId: string,
  expectedTxHash: string,
  verificationErrorCode: string
): StoredReceipt {
  db.exec("BEGIN IMMEDIATE");

  try {
    const before = getReceiptById(receiptId);

    if (
      !before ||
      before.status !== "PENDING" ||
      before.tx_hash !== expectedTxHash ||
      !before.unsigned_tx ||
      !before.signed_tx
    ) {
      throw new Error(
        "WALLET_RESOLUTION_IDENTITY_MISMATCH"
      );
    }

    const failed = markReceiptVerificationFailed(
      receiptId,
      expectedTxHash,
      verificationErrorCode
    );

    db.prepare(`
      INSERT INTO receipt_wallet_resolutions (
        receipt_id,
        tx_hash,
        signed_tx,
        resolution,
        verification_error,
        resolved_at
      )
      VALUES (?, ?, ?, 'ONCHAIN_INCLUDED', ?, ?)
    `).run(
      receiptId,
      expectedTxHash,
      before.signed_tx,
      verificationErrorCode,
      submissionTimestamp()
    );

    db.exec("COMMIT");

    return failed;
  } catch (error) {
    db.exec("ROLLBACK");
    throw error;
  }
}

export function hasOtherUnresolvedWalletTransaction(
  receiptId: string
): boolean {
  const result = db.prepare(`
    SELECT COUNT(*) AS count
    FROM receipts AS r
    WHERE r.receipt_id != ?
      AND r.status != 'CONFIRMED'
      AND (
        r.unsigned_tx IS NOT NULL
        OR r.signed_tx IS NOT NULL
        OR r.tx_hash IS NOT NULL
      )
      AND NOT (
        r.status = 'FAILED'
        AND EXISTS (
          SELECT 1
          FROM receipt_wallet_resolutions AS w
          WHERE w.receipt_id = r.receipt_id
            AND w.tx_hash = r.tx_hash
            AND w.signed_tx = r.signed_tx
            AND w.verification_error = r.last_error
            AND w.resolution = 'ONCHAIN_INCLUDED'
        )
      )
  `).get(receiptId) as { count: number };

  return result.count > 0;
}

/*
 * CR04: Durable cross-process wallet-operation ownership.
 *
 * All cooperating processes must share the same receipt database.
 * No timeout-based ownership release is permitted.
 * A crashed owner's record remains blocking until authoritative
 * recovery has established that release is safe.
 */

db.exec(`
  CREATE TABLE IF NOT EXISTS receipt_wallet_operation_owner (
    singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
    owner_token TEXT NOT NULL UNIQUE,
    acquired_at TEXT NOT NULL
  )
`);

export function acquireWalletOperationOwnership(
  ownerToken: string,
): boolean {
  if (
    typeof ownerToken !== "string" ||
    ownerToken.trim().length === 0
  ) {
    throw new Error("INVALID_WALLET_OPERATION_OWNER");
  }

  const result = db.prepare(`
    INSERT INTO receipt_wallet_operation_owner (
      singleton_id,
      owner_token,
      acquired_at
    )
    VALUES (1, ?, ?)
    ON CONFLICT(singleton_id) DO NOTHING
  `).run(ownerToken, new Date().toISOString());

  return Number(result.changes) === 1;
}

export function releaseWalletOperationOwnership(
  ownerToken: string,
): void {
  const result = db.prepare(`
    DELETE FROM receipt_wallet_operation_owner
    WHERE singleton_id = 1
      AND owner_token = ?
  `).run(ownerToken);

  if (Number(result.changes) !== 1) {
    throw new Error("WALLET_OPERATION_OWNERSHIP_MISMATCH");
  }
}

export function getWalletOperationOwnership():
  { ownerToken: string; acquiredAt: string } | undefined {
  const row = db.prepare(`
    SELECT
      owner_token AS ownerToken,
      acquired_at AS acquiredAt
    FROM receipt_wallet_operation_owner
    WHERE singleton_id = 1
  `).get();

  if (!row) {
    return undefined;
  }

  return {
    ownerToken: String(row.ownerToken),
    acquiredAt: String(row.acquiredAt),
  };
}