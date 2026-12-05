import {
  deserializeTx,
  computeAuxiliaryDataHash,
  Ed25519PublicKey,
  Ed25519Signature
} from "@meshsdk/core-cst";
import { resolveTxHash } from "@meshsdk/core";
import { canonicalize } from "json-canonicalize";

import {
  generateReceiptSalt,
  computeReceiptCommitment
} from "./receipt-commitment";

import {
  receiptDb,
  saveReceipt,
  getReceiptByRequestId,
  type StoredReceipt
} from "./receipt-store";

export interface RegistrationPreparationResult {
  reused: boolean;
  record: StoredReceipt;
}

const REQUIRED_RECEIPT_FIELDS = [
  "version",
  "receiptId",
  "requestId",
  "requestHash",
  "outcome",
  "policyVersion",
  "reasonCode",
  "evidence",
  "createdAt"
] as const;

const FINAL_OUTCOME_REASONS: Record<string, readonly string[]> = {
  DIRECTLY_AUTHORISED: [
    "SENDER_CONFIRMED"
  ],
  REJECTED: [
    "SENDER_REJECTED"
  ],
  CORROBORATED_NOT_AUTHORISED: [
    "THRESHOLD_MET"
  ],
  UNVERIFIED: [
    "CORROBORATION_CONFLICT",
    "CORROBORATION_CONCERN",
    "THRESHOLD_NOT_MET",
    "NO_CORROBORATION"
  ]
};

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" &&
    value.trim().length > 0;
}

function isValidPrefixedUuid(
  value: unknown,
  prefix: "rcpt" | "req" | "ch"
): value is string {

  if (typeof value !== "string") {
    return false;
  }

  const pattern = new RegExp(
    `^${prefix}_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`
  );

  return pattern.test(value);
}

function isValidUtcTimestamp(value: unknown): value is string {
  if (
    typeof value !== "string" ||
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(value)
  ) {
    return false;
  }

  const parsed = new Date(value);

  return Number.isFinite(parsed.getTime()) &&
    parsed.toISOString() === value.replace("Z", ".000Z");
}

const REQUIRED_EVIDENCE_FIELDS = [
  "signedPayload",
  "signature",
  "receivedAt",
  "acceptedAt",
  "policyDecisionId"
] as const;

function isRecord(
  value: unknown
): value is Record<string, unknown> {

  return value !== null &&
    typeof value === "object" &&
    !Array.isArray(value);
}

function isValidEd25519Signature(
  value: unknown
): value is string {

  if (
    typeof value !== "string" ||
    !/^[A-Za-z0-9+/]{86}==$/.test(value)
  ) {
    return false;
  }

  const decoded = Buffer.from(value, "base64");

  return decoded.length === 64 &&
    decoded.toString("base64") === value;
}

const REQUIRED_DIRECT_PAYLOAD_FIELDS = [
  "version",
  "requestId",
  "requestHash",
  "requesterId",
  "expectedSenderId",
  "deviceId",
  "decision",
  "challengeId",
  "challengeCommitment",
  "policyVersion",
  "expiresAt",
  "signedAt"
] as const;

function isValidSha256Hash(
  value: unknown
): value is string {

  return typeof value === "string" &&
    /^[a-f0-9]{64}$/.test(value);
}

function validateDirectSignedPayload(
  payload: unknown
): asserts payload is Record<string, unknown> {

  if (!isRecord(payload)) {
    throw new Error("INVALID_RECEIPT");
  }

  const fields = Object.keys(payload);

  if (
    fields.length !== REQUIRED_DIRECT_PAYLOAD_FIELDS.length ||
    !REQUIRED_DIRECT_PAYLOAD_FIELDS.every(
      field => Object.hasOwn(payload, field)
    )
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    payload.version !== 1 ||
    !isValidPrefixedUuid(payload.requestId, "req") ||
    !isValidSha256Hash(payload.requestHash) ||
    !isNonEmptyString(payload.requesterId) ||
    !isNonEmptyString(payload.expectedSenderId) ||
    !isNonEmptyString(payload.deviceId) ||
    !isValidPrefixedUuid(payload.challengeId, "ch") ||
    !isValidSha256Hash(payload.challengeCommitment) ||
    typeof payload.policyVersion !== "number" ||
    !Number.isSafeInteger(payload.policyVersion) ||
    payload.policyVersion < 1 ||
    !isValidUtcTimestamp(payload.expiresAt) ||
    !isValidUtcTimestamp(payload.signedAt)
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    payload.decision !== "CONFIRMED" &&
    payload.decision !== "REJECTED"
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    payload.requesterId === payload.expectedSenderId
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (payload.signedAt >= payload.expiresAt) {
    throw new Error("INVALID_RECEIPT");
  }
}

const REQUIRED_CORROBORATION_PAYLOAD_FIELDS = [
  ...REQUIRED_DIRECT_PAYLOAD_FIELDS,
  "corroboratorId",
  "response"
] as const;

function validateCorroborationSignedPayload(
  payload: unknown
): asserts payload is Record<string, unknown> {

  if (!isRecord(payload)) {
    throw new Error("INVALID_RECEIPT");
  }

  const fields = Object.keys(payload);

  if (
    fields.length !==
      REQUIRED_CORROBORATION_PAYLOAD_FIELDS.length ||
    !REQUIRED_CORROBORATION_PAYLOAD_FIELDS.every(
      field => Object.hasOwn(payload, field)
    )
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    payload.version !== 1 ||
    !isValidPrefixedUuid(payload.requestId, "req") ||
    !isValidSha256Hash(payload.requestHash) ||
    !isNonEmptyString(payload.requesterId) ||
    !isNonEmptyString(payload.expectedSenderId) ||
    !isNonEmptyString(payload.corroboratorId) ||
    !isNonEmptyString(payload.deviceId) ||
    !isValidPrefixedUuid(payload.challengeId, "ch") ||
    !isValidSha256Hash(payload.challengeCommitment) ||
    typeof payload.policyVersion !== "number" ||
    !Number.isSafeInteger(payload.policyVersion) ||
    payload.policyVersion < 1 ||
    !isValidUtcTimestamp(payload.expiresAt) ||
    !isValidUtcTimestamp(payload.signedAt)
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (payload.decision !== "CORROBORATED") {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    payload.response !== "SUPPORTS_REQUEST" &&
    payload.response !== "RAISES_CONCERN"
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    payload.requesterId === payload.expectedSenderId
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (payload.signedAt >= payload.expiresAt) {
    throw new Error("INVALID_RECEIPT");
  }
}

function validatePortableEvidence(
  evidence: unknown
): asserts evidence is Record<string, unknown> {

  if (!isRecord(evidence)) {
    throw new Error("INVALID_RECEIPT");
  }

  const fields = Object.keys(evidence);

  if (
    fields.length !== REQUIRED_EVIDENCE_FIELDS.length ||
    !REQUIRED_EVIDENCE_FIELDS.every(
      field => Object.hasOwn(evidence, field)
    )
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    !isRecord(evidence.signedPayload) ||
    !isValidEd25519Signature(evidence.signature) ||
    !isValidUtcTimestamp(evidence.receivedAt) ||
    !isValidUtcTimestamp(evidence.acceptedAt) ||
    !isNonEmptyString(evidence.policyDecisionId)
  ) {
    throw new Error("INVALID_RECEIPT");
  }


  if (evidence.receivedAt > evidence.acceptedAt) {
    throw new Error("INVALID_RECEIPT");
  }

  const payload = evidence.signedPayload;

  if (
    payload.decision === "CONFIRMED" ||
    payload.decision === "REJECTED"
  ) {
    validateDirectSignedPayload(payload);

  } else if (
    payload.decision === "CORROBORATED"
  ) {
    validateCorroborationSignedPayload(payload);

  } else {
    throw new Error("INVALID_RECEIPT");
  }
}

function validateEvidenceRequestBinding(
  evidence: Record<string, unknown>,
  receipt: Record<string, unknown>
): void {

  const payload = evidence.signedPayload;

  if (!isRecord(payload)) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    payload.requestId !== receipt.requestId ||
    payload.requestHash !== receipt.requestHash ||
    payload.policyVersion !== receipt.policyVersion
  ) {
    throw new Error("INVALID_RECEIPT");
  }
}

function validateEvidenceTimestampConsistency(
  evidence: Record<string, unknown>,
  receipt: Record<string, unknown>
): void {

  const payload = evidence.signedPayload;

  if (!isRecord(payload)) {
    throw new Error("INVALID_RECEIPT");
  }

  const signedAt = payload.signedAt;
  const receivedAt = evidence.receivedAt;
  const acceptedAt = evidence.acceptedAt;
  const expiresAt = payload.expiresAt;
  const createdAt = receipt.createdAt;

  if (
    !isValidUtcTimestamp(signedAt) ||
    !isValidUtcTimestamp(receivedAt) ||
    !isValidUtcTimestamp(acceptedAt) ||
    !isValidUtcTimestamp(expiresAt) ||
    !isValidUtcTimestamp(createdAt)
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    signedAt > receivedAt ||
    receivedAt > acceptedAt ||
    signedAt >= expiresAt ||
    receivedAt >= expiresAt ||
    acceptedAt >= expiresAt ||
    acceptedAt > createdAt
  ) {
    throw new Error("INVALID_RECEIPT");
  }
}

function compareIdentifiers(
  left: string,
  right: string
): number {

  const leftBytes = Buffer.from(left, "utf8");
  const rightBytes = Buffer.from(right, "utf8");

  return Buffer.compare(leftBytes, rightBytes);
}

function validateEvidenceOrdering(
  evidenceList: unknown[]
): void {

  let corroborationStarted = false;
  let previousCorroboratorId: string | null = null;

  for (const evidence of evidenceList) {

    if (!isRecord(evidence)) {
      throw new Error("INVALID_RECEIPT");
    }

    const payload = evidence.signedPayload;

    if (!isRecord(payload)) {
      throw new Error("INVALID_RECEIPT");
    }

    if (
      payload.decision === "CONFIRMED" ||
      payload.decision === "REJECTED"
    ) {

      if (corroborationStarted) {
        throw new Error("INVALID_RECEIPT");
      }

    } else if (
      payload.decision === "CORROBORATED"
    ) {

      corroborationStarted = true;

      const corroboratorId = payload.corroboratorId;

      if (!isNonEmptyString(corroboratorId)) {
        throw new Error("INVALID_RECEIPT");
      }

      if (
        previousCorroboratorId !== null &&
        compareIdentifiers(
          previousCorroboratorId,
          corroboratorId
        ) > 0
      ) {
        throw new Error("INVALID_RECEIPT");
      }

      previousCorroboratorId = corroboratorId;

    } else {
      throw new Error("INVALID_RECEIPT");
    }
  }
}

function validateEvidenceUniqueness(
  evidenceList: unknown[]
): void {

  let directDecisionFound = false;

  const acceptedCorroboratorIds = new Set<string>();
  const acceptedPolicyDecisionIds = new Set<string>();

  for (const evidence of evidenceList) {

    if (!isRecord(evidence)) {
      throw new Error("INVALID_RECEIPT");
    }

    // Every accepted evidence record must reference
    // a distinct policy decision.
    const policyDecisionId = evidence.policyDecisionId;

    if (!isNonEmptyString(policyDecisionId)) {
      throw new Error("INVALID_RECEIPT");
    }

    if (acceptedPolicyDecisionIds.has(policyDecisionId)) {
      throw new Error("INVALID_RECEIPT");
    }

    acceptedPolicyDecisionIds.add(policyDecisionId);

    const payload = evidence.signedPayload;

    if (!isRecord(payload)) {
      throw new Error("INVALID_RECEIPT");
    }

    if (
      payload.decision === "CONFIRMED" ||
      payload.decision === "REJECTED"
    ) {

      if (directDecisionFound) {
        throw new Error("INVALID_RECEIPT");
      }

      directDecisionFound = true;

    } else if (
      payload.decision === "CORROBORATED"
    ) {

      const corroboratorId = payload.corroboratorId;

      if (!isNonEmptyString(corroboratorId)) {
        throw new Error("INVALID_RECEIPT");
      }

      if (
        acceptedCorroboratorIds.has(corroboratorId)
      ) {
        throw new Error("INVALID_RECEIPT");
      }

      acceptedCorroboratorIds.add(corroboratorId);

    } else {
      throw new Error("INVALID_RECEIPT");
    }
  }
}
function validateOutcomeEvidenceConsistency(
  receipt: Record<string, unknown>
): void {

  if (!Array.isArray(receipt.evidence)) {
    throw new Error("INVALID_RECEIPT");
  }

  let directDecision: "CONFIRMED" | "REJECTED" | null = null;

  let supportCount = 0;
  let concernCount = 0;

  for (const evidence of receipt.evidence) {

    if (!isRecord(evidence)) {
      throw new Error("INVALID_RECEIPT");
    }

    const payload = evidence.signedPayload;

    if (!isRecord(payload)) {
      throw new Error("INVALID_RECEIPT");
    }

    if (
      payload.decision === "CONFIRMED" ||
      payload.decision === "REJECTED"
    ) {

      if (directDecision !== null) {
        throw new Error("INVALID_RECEIPT");
      }

      directDecision = payload.decision;

    } else if (
      payload.decision === "CORROBORATED"
    ) {

      if (payload.response === "SUPPORTS_REQUEST") {
        supportCount++;

      } else if (
        payload.response === "RAISES_CONCERN"
      ) {
        concernCount++;

      } else {
        throw new Error("INVALID_RECEIPT");
      }

    } else {
      throw new Error("INVALID_RECEIPT");
    }
  }

  // Direct sender confirmation takes precedence.

  if (directDecision === "CONFIRMED") {

    if (
      receipt.outcome !== "DIRECTLY_AUTHORISED" ||
      receipt.reasonCode !== "SENDER_CONFIRMED"
    ) {
      throw new Error("INVALID_RECEIPT");
    }

    return;
  }

  // Direct sender rejection takes precedence.

  if (directDecision === "REJECTED") {

    if (
      receipt.outcome !== "REJECTED" ||
      receipt.reasonCode !== "SENDER_REJECTED"
    ) {
      throw new Error("INVALID_RECEIPT");
    }

    return;
  }

  // Without a direct decision, finalisation
  // must not occur before the signed deadline.

  for (const evidence of receipt.evidence) {

    const payload = evidence.signedPayload;

    if (
      !isValidUtcTimestamp(receipt.createdAt) ||
      !isValidUtcTimestamp(payload.expiresAt) ||
      receipt.createdAt < payload.expiresAt
    ) {
      throw new Error("INVALID_RECEIPT");
    }
  }

  // Mixed support and concern evidence.

  if (supportCount > 0 && concernCount > 0) {

    if (
      receipt.outcome !== "UNVERIFIED" ||
      receipt.reasonCode !== "CORROBORATION_CONFLICT"
    ) {
      throw new Error("INVALID_RECEIPT");
    }

    return;
  }

  // Concern evidence without support.

  if (supportCount === 0 && concernCount > 0) {

    if (
      receipt.outcome !== "UNVERIFIED" ||
      receipt.reasonCode !== "CORROBORATION_CONCERN"
    ) {
      throw new Error("INVALID_RECEIPT");
    }

    return;
  }

  // No accepted evidence.

  if (supportCount === 0 && concernCount === 0) {

    if (
      receipt.outcome !== "UNVERIFIED" ||
      receipt.reasonCode !== "NO_CORROBORATION"
    ) {
      throw new Error("INVALID_RECEIPT");
    }

    return;
  }

  // Support evidence without concerns.
  // The exact threshold requires the original policy.

  if (supportCount > 0 && concernCount === 0) {

    const thresholdMet =
      receipt.outcome === "CORROBORATED_NOT_AUTHORISED" &&
      receipt.reasonCode === "THRESHOLD_MET";

    const thresholdNotMet =
      receipt.outcome === "UNVERIFIED" &&
      receipt.reasonCode === "THRESHOLD_NOT_MET";

    if (!thresholdMet && !thresholdNotMet) {
      throw new Error("INVALID_RECEIPT");
    }

    return;
  }

  throw new Error("INVALID_RECEIPT");
}

const SHARED_EVIDENCE_CONTEXT_FIELDS = [
  "requesterId",
  "expectedSenderId",
  "challengeId",
  "challengeCommitment",
  "expiresAt"
] as const;

function validateSharedEvidenceContext(
  evidenceList: unknown[]
): void {

  let referencePayload:
    Record<string, unknown> | null = null;

  for (const evidence of evidenceList) {

    if (!isRecord(evidence)) {
      throw new Error("INVALID_RECEIPT");
    }

    const payload = evidence.signedPayload;

    if (!isRecord(payload)) {
      throw new Error("INVALID_RECEIPT");
    }

    if (referencePayload === null) {

      referencePayload = payload;

      continue;
    }

    for (const field of SHARED_EVIDENCE_CONTEXT_FIELDS) {

      if (payload[field] !== referencePayload[field]) {
        throw new Error("INVALID_RECEIPT");
      }
    }
  }
}

function validateDirectDecisionChronology(
  evidenceList: unknown[]
): void {

  let directAcceptedAt: string | null = null;

  const corroborationAcceptedTimes: string[] = [];

  for (const evidence of evidenceList) {

    if (!isRecord(evidence)) {
      throw new Error("INVALID_RECEIPT");
    }

    const payload = evidence.signedPayload;

    if (
      !isRecord(payload) ||
      !isValidUtcTimestamp(evidence.acceptedAt)
    ) {
      throw new Error("INVALID_RECEIPT");
    }

    if (
      payload.decision === "CONFIRMED" ||
      payload.decision === "REJECTED"
    ) {

      if (directAcceptedAt !== null) {
        throw new Error("INVALID_RECEIPT");
      }

      directAcceptedAt = evidence.acceptedAt;

    } else if (
      payload.decision === "CORROBORATED"
    ) {

      corroborationAcceptedTimes.push(
        evidence.acceptedAt
      );

    } else {
      throw new Error("INVALID_RECEIPT");
    }
  }

  if (directAcceptedAt === null) {
    return;
  }

  for (const acceptedAt of corroborationAcceptedTimes) {

    if (acceptedAt > directAcceptedAt) {
      throw new Error("INVALID_RECEIPT");
    }
  }
}

export function validateReceiptStructure(
  receipt: unknown
): asserts receipt is Record<string, unknown> {

  if (
    !receipt ||
    typeof receipt !== "object" ||
    Array.isArray(receipt)
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  const data = receipt as Record<string, unknown>;

  const fields = Object.keys(data);

  if (
    fields.length !== REQUIRED_RECEIPT_FIELDS.length ||
    !REQUIRED_RECEIPT_FIELDS.every(
      field => Object.hasOwn(data, field)
    )
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    data.version !== 1 ||
    !isValidPrefixedUuid(data.receiptId, "rcpt") ||
    !isValidPrefixedUuid(data.requestId, "req") ||
    typeof data.requestHash !== "string" ||
    !/^[a-f0-9]{64}$/.test(data.requestHash) ||
    typeof data.policyVersion !== "number" ||
    !Number.isSafeInteger(data.policyVersion) ||
    data.policyVersion < 1 ||
    !Array.isArray(data.evidence) ||
    !isValidUtcTimestamp(data.createdAt)
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  if (
    typeof data.outcome !== "string" ||
    !Object.hasOwn(FINAL_OUTCOME_REASONS, data.outcome) ||
    typeof data.reasonCode !== "string"
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  const permittedReasons =
    FINAL_OUTCOME_REASONS[data.outcome];

  if (!permittedReasons.includes(data.reasonCode)) {
    throw new Error("INVALID_RECEIPT");
  }

  for (const evidence of data.evidence) {

    validatePortableEvidence(evidence);

    validateEvidenceRequestBinding(
      evidence,
      data
    );

    validateEvidenceTimestampConsistency(
      evidence,
      data
    );
  }

  validateSharedEvidenceContext(data.evidence);

  validateEvidenceOrdering(data.evidence);

  validateEvidenceUniqueness(data.evidence);

  validateDirectDecisionChronology(data.evidence);

  validateOutcomeEvidenceConsistency(data);
}

export function prepareReceiptRegistration(
  receipt: Record<string, unknown>
): RegistrationPreparationResult {


  // Validate the complete receipt structure
  validateReceiptStructure(receipt);

  const receiptId = receipt.receiptId;
  const requestId = receipt.requestId;

  // Explicit type narrowing for TypeScript
  if (
    typeof receiptId !== "string" ||
    typeof requestId !== "string"
  ) {
    throw new Error("INVALID_RECEIPT");
  }

  // Prevent concurrent duplicate receipt creation
  receiptDb.exec("BEGIN IMMEDIATE");

  try {

    // Check for an existing registration
    const existing = getReceiptByRequestId(requestId);

    if (existing) {

      const storedReceipt = JSON.parse(
        existing.receipt_json
      );

      // Ensure the original receipt has not changed
      if (
        existing.receipt_id !== receiptId ||
        canonicalize(storedReceipt) !==
          canonicalize(receipt)
      ) {
        throw new Error("RECEIPT_CONFLICT");
      }

      // Reuse the existing registration
      receiptDb.exec("COMMIT");

      return {
        reused: true,
        record: existing
      };
    }

    // Generate salt only for a new receipt
    const salt = generateReceiptSalt();

    const commitment = computeReceiptCommitment(
      receipt,
      salt
    );

    // Persist the receipt before transaction building
    const record = saveReceipt({
      receiptId,
      requestId,
      receipt,
      salt: salt.toString("hex"),
      commitment
    });

    receiptDb.exec("COMMIT");

    return {
      reused: false,
      record
    };

  } catch (error) {

    receiptDb.exec("ROLLBACK");

    throw error;
  }
}

export function verifyTransactionIdentity(
  unsignedTx: string,
  signedTx: string,
  expectedPaymentKeyHash: string
): string {

  if (!/^[a-f0-9]{56}$/.test(expectedPaymentKeyHash)) {
    throw new Error("INVALID_EXPECTED_PAYMENT_KEY_HASH");
  }

  const hexPattern = /^(?:[a-fA-F0-9]{2})+$/;

  if (
    typeof unsignedTx !== "string" ||
    !hexPattern.test(unsignedTx)
  ) {
    throw new Error("INVALID_UNSIGNED_TRANSACTION");
  }

  if (
    typeof signedTx !== "string" ||
    !hexPattern.test(signedTx)
  ) {
    throw new Error("INVALID_SIGNED_TRANSACTION");
  }

  let unsignedHash: string;
  let signedHash: string;

  try {
    unsignedHash = resolveTxHash(unsignedTx);
    signedHash = resolveTxHash(signedTx);
  } catch {
    throw new Error("TRANSACTION_DESERIALIZATION_FAILED");
  }

  if (
    !/^[a-f0-9]{64}$/.test(unsignedHash) ||
    !/^[a-f0-9]{64}$/.test(signedHash)
  ) {
    throw new Error("INVALID_TRANSACTION_HASH");
  }

  if (unsignedHash !== signedHash) {
    throw new Error("TRANSACTION_BODY_MISMATCH");
  }


  const original = deserializeTx(unsignedTx);
  const signed = deserializeTx(signedTx);

  const originalMetadata = original.auxiliaryData();
  const signedMetadata = signed.auxiliaryData();

  if (!originalMetadata || !signedMetadata) {
    throw new Error("TRANSACTION_METADATA_MISSING");
  }

  if (
    originalMetadata.toCbor() !==
    signedMetadata.toCbor()
  ) {
    throw new Error("TRANSACTION_METADATA_MISMATCH");
  }
  // Retrieve the auxiliary data hashes recorded
// inside the original and signed transaction bodies.
const originalMetadataHash =
  original.body().auxiliaryDataHash();

const signedMetadataHash =
  signed.body().auxiliaryDataHash();

// Both transaction bodies must contain
// an auxiliary data hash.
if (!originalMetadataHash || !signedMetadataHash) {
  throw new Error("AUXILIARY_DATA_HASH_MISSING");
}

// Independently calculate the auxiliary data hashes.
const computedOriginalMetadataHash =
  computeAuxiliaryDataHash(
    originalMetadata.toCore()
  );

const computedSignedMetadataHash =
  computeAuxiliaryDataHash(
    signedMetadata.toCore()
  );

// Ensure the metadata is cryptographically bound
// to its respective transaction body.
if (
  computedOriginalMetadataHash !== originalMetadataHash ||
  computedSignedMetadataHash !== signedMetadataHash
) {
  throw new Error("AUXILIARY_DATA_HASH_MISMATCH");
}

  // Both transactions must have a valid transaction flag.
if (!original.isValid() || !signed.isValid()) {
  throw new Error("TRANSACTION_VALIDITY_MISMATCH");
}

// Extract the verification-key witnesses.
const witnesses = signed.witnessSet().vkeys();

if (!witnesses || witnesses.values().length === 0) {
  throw new Error("TRANSACTION_WITNESS_MISSING");
}

let expectedSignerFound = false;

for (const witness of witnesses.values()) {

  const publicKey =
    Ed25519PublicKey.fromHex(witness.vkey());

  const signature =
    Ed25519Signature.fromHex(witness.signature());

  const signatureValid =
    publicKey.verify(signature, signedHash);

  if (!signatureValid) {
    throw new Error("INVALID_TRANSACTION_SIGNATURE");
  }

  const signerKeyHash = publicKey.hash().hex();

  if (signerKeyHash === expectedPaymentKeyHash) {
    expectedSignerFound = true;
  }
}

if (!expectedSignerFound) {
  throw new Error("EXPECTED_BACKEND_SIGNER_MISSING");
}

return signedHash;
}
