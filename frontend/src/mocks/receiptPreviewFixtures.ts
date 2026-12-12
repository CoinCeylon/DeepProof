import type {
  ReceiptListItem,
} from '../components/receipts/ReceiptScreens'

import type {
  ReceiptResultPresentation,
} from '../components/receipts/ReceiptVerificationResult'

import {
  createUnavailableReceiptChecks,
} from '../components/receipts/receiptVerification'

import type {
  ReceiptCheckResults,
} from '../components/receipts/receiptVerification'

import {
  validateReceiptJson,
} from '../components/receipts/receiptInput'

import type {
  ReceiptInputMetadata,
  ReceiptVerificationInput,
} from '../components/receipts/receiptInput'

export const DEMO_RECEIPTS: readonly ReceiptListItem[] = [
  {
    receiptId: 'DEMO-RECEIPT-1041',
    requestId: 'DP-1041',
    dateLabel: 'Today 10:15',
    originalOutcome: 'directly-authorised',
    registration: 'CONFIRMED',
  },
  {
    receiptId: 'DEMO-RECEIPT-1040',
    requestId: 'DP-1040',
    dateLabel: 'Yesterday',
    originalOutcome: 'rejected',
    registration: 'PENDING',
  },
  {
    receiptId: 'DEMO-RECEIPT-1038',
    requestId: 'DP-1038',
    dateLabel: 'Yesterday',
    originalOutcome: 'not-directly-authorised',
    registration: 'CONFIRMED',
  },
]

/**
 * Synthetic preview format only.
 * Not the production portable receipt schema.
 */
export function createDemoReceiptJson(
  receipt: ReceiptListItem,
): string {
  return JSON.stringify({
    demoOnly: true,
    format: 'deepproof-ui-preview-v1',
    receiptId: receipt.receiptId,
    requestId: receipt.requestId,
    originalOutcome: receipt.originalOutcome,
    salt: 'DEMO-NOT-A-REAL-SALT',
    network: 'preprod',
    metadataLabel: '2026',
    transactionHash:
      receipt.registration === 'CONFIRMED'
        ? 'DEMO-NOT-A-REAL-TRANSACTION'
        : null,
  }, null, 2)
}

export function inspectDemoMetadata(
  raw: string,
): ReceiptInputMetadata {
  validateReceiptJson(raw)

  const known = DEMO_RECEIPTS.find(
    (receipt) => createDemoReceiptJson(receipt) === raw,
  )

  if (!known) {
    return {}
  }

  return {
    salt: 'DEMO-NOT-A-REAL-SALT',
    network: 'preprod',
    metadataLabel: '2026',
    ...(known.registration === 'CONFIRMED'
      ? {
          transactionHash:
            'DEMO-NOT-A-REAL-TRANSACTION',
        }
      : {}),
  }
}

const passedChecks: ReceiptCheckResults = {
  signatureValid: 'passed',
  requestBindingValid: 'passed',
  validWhenSigned: 'passed',
  trustedNow: 'passed',
  cardanoCommitmentValid: 'passed',
  historicalAcceptanceValid: 'passed',
  outcomeConsistencyValid: 'passed',
}

export function createDemoResult(
  receipt: ReceiptListItem,
): ReceiptResultPresentation {
  const confirmed =
    receipt.registration === 'CONFIRMED'

  return {
    requestId: receipt.requestId,
    validity: confirmed ? 'valid' : 'unavailable',
    originalOutcome: receipt.originalOutcome,
    currentTrust: 'trusted',
    checks: {
      ...passedChecks,
      cardanoCommitmentValid:
        confirmed ? 'passed' : 'unavailable',
    },
    metadata: {
      receiptId: receipt.receiptId,
      receiptVersion: '1.0',
      policyVersion: 1,
      commitment: 'DEMO-NOT-A-REAL-COMMITMENT',
      network: 'Preprod testnet',
      metadataLabel: '2026',
      registration: receipt.registration,
      ...(confirmed
        ? {
            transactionHash:
              'DEMO-NOT-A-REAL-TRANSACTION',
          }
        : {}),
      saltIncluded: true,
      midnightDirect: 'Not Required',
      midnightCorroboration:
        receipt.originalOutcome === 'not-directly-authorised' ||
        receipt.originalOutcome === 'directly-authorised'
          ? 'Verified (simulated)'
          : 'Not applicable',
    },
  }
}

export async function verifyDemoReceipt(
  input: ReceiptVerificationInput,
  signal: AbortSignal,
): Promise<ReceiptResultPresentation> {
  signal.throwIfAborted()

  validateReceiptJson(input.originalJson)

  const receipt = DEMO_RECEIPTS.find(
    (item) =>
      createDemoReceiptJson(item) === input.originalJson,
  )

  if (
    !receipt ||
    Object.keys(input.supplementalMetadata).length > 0
  ) {
    return {
      requestId: 'Unverified receipt',
      validity: 'unavailable',
      originalOutcome: 'unavailable',
      currentTrust: 'unavailable',
      checks: createUnavailableReceiptChecks(),
      metadata: {},
    }
  }

  return createDemoResult(receipt)
}
