/**
 * Internal input contract, not an authoritative backend schema.
 * Preserve the original JSON text without reserialising it.
 */

export const MAX_RECEIPT_BYTES = 1024 * 1024

export const RECEIPT_METADATA_FIELDS = [
  'salt',
  'network',
  'metadataLabel',
  'transactionHash',
] as const

export type ReceiptMetadataField =
  typeof RECEIPT_METADATA_FIELDS[number]

export type ReceiptInputMetadata = Readonly<
  Partial<Record<ReceiptMetadataField, string>>
>

export interface ReceiptVerificationInput {
  readonly originalJson: string
  readonly supplementalMetadata: ReceiptInputMetadata
}

export type ReceiptMetadataInspector = (
  originalJson: string,
) => ReceiptInputMetadata

export const EMPTY_RECEIPT_METADATA = {
  salt: '',
  network: '',
  metadataLabel: '',
  transactionHash: '',
} as const

function rejectDuplicateJsonKeys(raw: string): void {
  const stack: Array<Set<string> | null> = []
  let index = 0

  while (index < raw.length) {
    const character = raw[index]

    if (character === '{') {
      stack.push(new Set<string>())
      index += 1
      continue
    }

    if (character === '[') {
      stack.push(null)
      index += 1
      continue
    }

    if (character === '}' || character === ']') {
      stack.pop()
      index += 1
      continue
    }

    if (character !== '"') {
      index += 1
      continue
    }

    const start = index
    index += 1

    while (index < raw.length) {
      if (raw[index] === '\\') {
        index += 2
        continue
      }

      if (raw[index] === '"') {
        index += 1
        break
      }

      index += 1
    }

    let next = index

    while (
      next < raw.length &&
      /\s/.test(raw[next] ?? '')
    ) {
      next += 1
    }

    if (raw[next] !== ':') {
      continue
    }

    const keys = stack[stack.length - 1]

    if (!keys) {
      continue
    }

    const key: unknown = JSON.parse(
      raw.slice(start, index),
    )

    if (typeof key !== 'string') {
      throw new Error('Invalid JSON object key.')
    }

    if (keys.has(key)) {
      throw new Error(
        'Receipt JSON contains duplicate object keys.',
      )
    }

    keys.add(key)
  }
}

export function validateReceiptJson(raw: string): void {
  if (!raw.trim()) {
    throw new Error('Provide the complete portable receipt JSON.')
  }

  if (
    new TextEncoder().encode(raw).length >
    MAX_RECEIPT_BYTES
  ) {
    throw new Error('Receipt JSON exceeds the 1 MB input limit.')
  }

  let parsed: unknown

  try {
    parsed = JSON.parse(raw)
  } catch {
    throw new Error('Receipt JSON is malformed.')
  }

  if (
    typeof parsed !== 'object' ||
    parsed === null ||
    Array.isArray(parsed)
  ) {
    throw new Error('Receipt JSON must contain an object.')
  }

  rejectDuplicateJsonKeys(raw)

  if (Object.keys(parsed).length === 0) {
    throw new Error('Receipt JSON must not be empty.')
  }
}

export function prepareReceiptInput(
  originalJson: string,
  manualMetadata: ReceiptInputMetadata,
  inspectMetadata?: ReceiptMetadataInspector,
): ReceiptVerificationInput {
  validateReceiptJson(originalJson)

  const supplied = RECEIPT_METADATA_FIELDS.some(
    (field) => Boolean(manualMetadata[field]?.trim()),
  )

  if (supplied && !inspectMetadata) {
    throw new Error(
      'Supplemental metadata cannot be safely checked until the receipt schema is configured.',
    )
  }

  const embedded = inspectMetadata?.(originalJson) ?? {}
  const supplemental: Partial<
    Record<ReceiptMetadataField, string>
  > = {}

  for (const field of RECEIPT_METADATA_FIELDS) {
    const entered = manualMetadata[field]?.trim()
    const existing = embedded[field]

    if (
      existing !== undefined &&
      (
        typeof existing !== 'string' ||
        existing.trim().length === 0
      )
    ) {
      throw new Error(
        `Invalid embedded metadata: ${field}.`,
      )
    }

    if (!entered) {
      continue
    }

    if (existing !== undefined) {
      if (existing !== entered) {
        throw new Error(
          `Conflicting receipt metadata: ${field}.`,
        )
      }

      continue
    }

    supplemental[field] = entered
  }

  return {
    originalJson,
    supplementalMetadata: supplemental,
  }
}

export function validateReceiptFile(file: File): void {
  if (!file.name.toLowerCase().endsWith('.json')) {
    throw new Error('Choose a JSON receipt file.')
  }

  if (file.size > MAX_RECEIPT_BYTES) {
    throw new Error('Receipt JSON exceeds the 1 MB input limit.')
  }

  if (file.size === 0) {
    throw new Error('The selected receipt file is empty.')
  }
}

export function readReceiptFile(file: File): Promise<string> {
  validateReceiptFile(file)

  return new Promise((resolve, reject) => {
    const reader = new FileReader()

    reader.onerror = () => {
      reject(new Error('Unable to read the receipt file.'))
    }

    reader.onabort = () => {
      reject(new Error('Receipt file reading was interrupted.'))
    }

    reader.onload = () => {
      if (typeof reader.result !== 'string') {
        reject(new Error('Unable to read receipt JSON.'))
        return
      }

      resolve(reader.result)
    }

    reader.readAsText(file)
  })
}