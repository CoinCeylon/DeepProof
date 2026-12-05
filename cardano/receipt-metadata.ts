export const RECEIPT_METADATA_LABEL = 2026;
export const RECEIPT_METADATA_VERSION = 1;

export function createReceiptMetadata(commitment: string) {
  if (!/^[a-f0-9]{64}$/.test(commitment)) {
    throw new Error("Invalid receipt commitment");
  }

  return {
    [RECEIPT_METADATA_LABEL]: {
      v: RECEIPT_METADATA_VERSION,
      hash: commitment
    }
  };
}