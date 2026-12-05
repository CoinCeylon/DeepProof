import { canonicalize } from "json-canonicalize";
import { createHash, randomBytes } from "node:crypto";

const RECEIPT_PREFIX = "DeepProof:receipt:v1:";

export function generateReceiptSalt(): Buffer {
  return randomBytes(32);
}

export function computeReceiptCommitment(
  receipt: Record<string, unknown>,
  salt: Buffer
): string {
  if (salt.length !== 32) {
    throw new Error("Receipt salt must be exactly 32 bytes");
  }

  const canonicalReceipt = canonicalize(receipt);

  return createHash("sha256")
    .update(RECEIPT_PREFIX, "utf8")
    .update(salt)
    .update(canonicalReceipt, "utf8")
    .digest("hex");
}