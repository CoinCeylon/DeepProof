import {
  useEffect,
  useRef,
  useState,
} from 'react'

import {
  Download,
  Eye,
  ShieldCheck,
  Upload,
} from 'lucide-react'

import {
  ReceiptVerificationResult,
} from './ReceiptVerificationResult'

import type {
  ReceiptOriginalOutcome,
  ReceiptResultPresentation,
} from './ReceiptVerificationResult'

import type {
  CardanoRegistrationState,
} from './ReceiptTechnicalDetails'

import {
  EMPTY_RECEIPT_METADATA,
  RECEIPT_METADATA_FIELDS,
  prepareReceiptInput,
  readReceiptFile,
  validateReceiptJson,
} from './receiptInput'

import type {
  ReceiptInputMetadata,
  ReceiptMetadataInspector,
  ReceiptVerificationInput,
} from './receiptInput'

import { formatRequestReference } from '../../utils/requestPresentation'

import '../../styles/receiptScreens.css'

export interface ReceiptListItem {
  readonly receiptId: string
  readonly receiptAvailable?: boolean
  readonly requestId: string
  readonly dateLabel: string
  readonly originalOutcome: ReceiptOriginalOutcome
  readonly registration: CardanoRegistrationState
}

export interface ReceiptListProps {
  readonly embedded?: boolean
  readonly receipts: readonly ReceiptListItem[]
  readonly loading?: boolean
  readonly error?: string
  readonly simulated?: boolean
  readonly onView: (receipt: ReceiptListItem) => void
  readonly onDownload: (
    receipt: ReceiptListItem,
  ) => Promise<void> | void
  readonly onVerify: (receipt: ReceiptListItem) => void
}

export interface VerifyReceiptProps {
  readonly embedded?: boolean
  readonly simulated?: boolean
  readonly initialJson?: string
  readonly inspectMetadata?: ReceiptMetadataInspector
  readonly verifyReceipt: (
    input: ReceiptVerificationInput,
    signal: AbortSignal,
  ) => Promise<ReceiptResultPresentation>
}

const outcomes: Record<ReceiptOriginalOutcome, string> = {
  'directly-authorised': 'Directly Authorised',
  rejected: 'Rejected',
  'not-directly-authorised': 'Not Directly Authorised',
  unverified: 'Unverified',
  unavailable: 'Unavailable',
}

const registrations: Record<CardanoRegistrationState, string> = {
  PENDING: 'Pending',
  CONFIRMED: 'Confirmed',
  FAILED: 'Failed',
  UNAVAILABLE: 'Unavailable',
}

const metadataLabels = {
  salt: 'Salt',
  network: 'Cardano network',
  metadataLabel: 'Metadata label',
  transactionHash: 'Transaction hash',
} as const

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : 'The operation could not be completed.'
}

export function ReceiptPageHeading() {
  return (
    <div className="dp-receipt-page-heading">
      <h1>Receipts</h1>
      <p>
        Access, download and independently verify your
        verification receipts.
      </p>
    </div>
  )
}

export function ReceiptTabs({
  active,
  onChange,
}: {
  readonly active: 'list' | 'verify'
  readonly onChange: (value: 'list' | 'verify') => void
}) {
  return (
    <nav
      className="dp-receipt-tabs"
      aria-label="Receipt navigation"
    >
      <button
        type="button"
        aria-current={active === 'list' ? 'page' : undefined}
        onClick={() => onChange('list')}
      >
        My Receipts
      </button>
      <button
        type="button"
        aria-current={active === 'verify' ? 'page' : undefined}
        onClick={() => onChange('verify')}
      >
        Verify Receipt
      </button>
    </nav>
  )
}

export function MyReceipts({
  embedded: embeddedLayout = false,
  receipts,
  loading = false,
  error,
  simulated = false,
  onView,
  onDownload,
  onVerify,
}: ReceiptListProps) {
  const [downloadError, setDownloadError] = useState('')
  const [downloading, setDownloading] = useState(false)
  const downloadLock = useRef(false)

  async function download(receipt: ReceiptListItem) {
    if (downloadLock.current) {
      return
    }

    downloadLock.current = true
    setDownloading(true)
    setDownloadError('')

    try {
      await onDownload(receipt)
    } catch {
      setDownloadError(
        'Receipt download failed. Please try again.',
      )
    } finally {
      downloadLock.current = false
      setDownloading(false)
    }
  }

  return (
    <section
      className="dp-receipt-screen"
      aria-label="My Receipts"
    >
      {!embeddedLayout && (<>
<h1>Receipts</h1>
      <p className="dp-receipt-subtitle">
        Access, download and independently verify your
        verification receipts.
      </p>
</>)}

      {simulated && !embeddedLayout && (
        <p className="dp-receipt-notice">
          DEMO ONLY - Simulated receipt records.
        </p>
      )}

      {loading && (
        <p role="status">Loading receipts...</p>
      )}

      {error && <p role="alert">{error}</p>}

      {downloadError && (
        <p role="alert">{downloadError}</p>
      )}

      {!loading && !error && (
        <div className="dp-receipt-panel">
          {receipts.length === 0 ? (
            <p>No receipts available.</p>
          ) : (
            <>
              <div
                className="dp-receipt-table-scroll"
                role="region"
                aria-label="Receipt records table"
                tabIndex={0}
              >
                <table className="dp-receipt-table">
                  <caption className="dp-receipt-sr-only">
                    Available verification receipts
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Request ID</th>
                      <th scope="col">Date</th>
                      <th scope="col">Original Outcome</th>
                      <th scope="col">Cardano Registration</th>
                      <th scope="col">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {receipts.map((receipt) => (
                      <tr key={receipt.requestId}>
                        <td data-label="Request ID">
                          <span
                            className="dp-receipt-request-reference"
                            title={receipt.requestId}
                            aria-label={receipt.requestId}
                          >
                            {formatRequestReference(receipt.requestId)}
                          </span>
                        </td>
                        <td data-label="Date">{receipt.dateLabel}</td>
                        <td data-label="Original outcome">
                          {outcomes[receipt.originalOutcome] ??
                            'Unavailable'}
                        </td>
                        <td data-label="Cardano registration">
                          <span
                            className="dp-receipt-registration-status"
                            data-registration={receipt.registration}
                          >
                            {registrations[receipt.registration] ??
                              'Unavailable'}
                          </span>
                        </td>
                        <td data-label="Actions">
                          <div className="dp-receipt-row-actions">
                            <button
                              type="button"
                              aria-label={`View ${receipt.requestId}`}
                              onClick={() => onView(receipt)}
                            >
                              <Eye size={16} aria-hidden="true" />
                              View
                            </button>
                            <button
                              type="button"
                              disabled={downloading || receipt.receiptAvailable === false}
                              aria-label={`Download ${receipt.requestId}`}
                              onClick={() => void download(receipt)}
                            >
                              <Download size={16} aria-hidden="true" />
                              Download
                            </button>
                            <button
                              type="button"
                              disabled={receipt.receiptAvailable === false}
                              aria-label={`Verify ${receipt.requestId}`}
                              onClick={() => onVerify(receipt)}
                            >
                              <ShieldCheck
                                size={16}
                                aria-hidden="true"
                              />
                              Verify
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <p className="dp-receipt-table-footer">
                Showing {receipts.length}{' '}
                {receipts.length === 1 ? 'receipt' : 'receipts'}
              </p>
            </>
          )}
        </div>
      )}
    </section>
  )
}

export function VerifyReceipt({
  embedded: embeddedLayout = false,
  simulated = false,
  initialJson = '',
  inspectMetadata,
  verifyReceipt,
}: VerifyReceiptProps) {
  const [mode, setMode] = useState<'file' | 'manual'>(
    initialJson ? 'manual' : 'file',
  )
  const [raw, setRaw] = useState(initialJson)
  const [filename, setFilename] = useState('')
  const [metadata, setMetadata] = useState<
    ReceiptInputMetadata
  >(EMPTY_RECEIPT_METADATA)
  const [embedded, setEmbedded] = useState<
    ReceiptInputMetadata
  >(() => {
    if (!initialJson || !inspectMetadata) {
      return {}
    }

    try {
      validateReceiptJson(initialJson)
      return inspectMetadata(initialJson)
    } catch {
      return {}
    }
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [reading, setReading] = useState(false)
  const [result, setResult] =
    useState<ReceiptResultPresentation | null>(null)

  const operation = useRef(0)
  const controller = useRef<AbortController | null>(null)
  const submissionLock = useRef(false)
  const fileInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    return () => {
      operation.current += 1
      controller.current?.abort()
    }
  }, [])

  function invalidate() {
    operation.current += 1
    controller.current?.abort()
    controller.current = null
    submissionLock.current = false
    setBusy(false)
    setReading(false)
    setResult(null)
    setError('')
  }

  function updateJson(value: string) {
    invalidate()
    setRaw(value)
    setEmbedded({})
    setMetadata(EMPTY_RECEIPT_METADATA)

    if (inspectMetadata && value.trim()) {
      try {
        validateReceiptJson(value)
        setEmbedded(inspectMetadata(value))
      } catch {
        // Partial manual input is validated on submission.
      }
    }
  }

  const restoreFileFocus = useRef(false)

  useEffect(() => {
    if (mode === 'file' && restoreFileFocus.current) {
      restoreFileFocus.current = false
      fileInput.current?.focus()
    }
  }, [mode])

  function reset() {
    restoreFileFocus.current = true
    invalidate()
    setRaw('')
    setFilename('')
    setMetadata(EMPTY_RECEIPT_METADATA)
    setEmbedded({})
    setMode('file')

    if (fileInput.current) {
      fileInput.current.value = ''
      fileInput.current.focus()
      restoreFileFocus.current = false
    }
  }

  function changeMode(next: 'file' | 'manual') {
    invalidate()
    setRaw('')
    setFilename('')
    setMetadata(EMPTY_RECEIPT_METADATA)
    setEmbedded({})
    setMode(next)
  }

  async function loadFile(file: File) {
    invalidate()
    const current = operation.current

    setRaw('')
    setFilename('')
    setMetadata(EMPTY_RECEIPT_METADATA)
    setEmbedded({})
    setReading(true)

    try {
      const text = await readReceiptFile(file)
      validateReceiptJson(text)

      const included = inspectMetadata?.(text) ?? {}

      if (operation.current !== current) {
        return
      }

      setRaw(text)
      setFilename(file.name)
      setEmbedded(included)
    } catch (failure) {
      if (operation.current === current) {
        setError(errorMessage(failure))
      }
    } finally {
      if (operation.current === current) {
        setReading(false)
      }
    }
  }

  async function submit() {
    if (submissionLock.current || reading) {
      return
    }

    setError('')
    setResult(null)

    let input: ReceiptVerificationInput

    try {
      input = prepareReceiptInput(
        raw,
        metadata,
        inspectMetadata,
      )
    } catch (failure) {
      setError(errorMessage(failure))
      return
    }

    submissionLock.current = true
    setBusy(true)

    const current = ++operation.current
    const abortController = new AbortController()

    controller.current = abortController

    try {
      const response = await verifyReceipt(
        input,
        abortController.signal,
      )

      if (
        operation.current === current &&
        !abortController.signal.aborted
      ) {
        setResult(response)
      }
    } catch {
      if (
        operation.current === current &&
        !abortController.signal.aborted
      ) {
        setError(
          'Receipt verification could not be completed. No verification result is available.',
        )
      }
    } finally {
      if (operation.current === current) {
        submissionLock.current = false
        controller.current = null
        setBusy(false)
      }
    }
  }

  return (
    <section
      className="dp-receipt-screen"
      aria-label="Verify Receipt"
    >
      {!embeddedLayout && (<>
<h1>Receipts</h1>

      <p className="dp-receipt-subtitle">
        Independently verify a receipt and its associated
        Cardano commitment.
      </p>
</>)}

      {simulated && !embeddedLayout && (
        <p className="dp-receipt-notice">
          DEMO ONLY - Live receipt verification is not enabled.
        </p>
      )}

      <form
        className="dp-receipt-panel dp-receipt-input"
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        {mode === 'file' ? (
          <>
            <h2>Upload portable receipt JSON</h2>

            <div
              className="dp-receipt-dropzone"
              onDragOver={(event) => {
                event.preventDefault()
              }}
              onDrop={(event) => {
                event.preventDefault()

                if (event.dataTransfer.files.length !== 1) {
                  invalidate()
                  setRaw('')
                  setFilename('')
                  setMetadata(EMPTY_RECEIPT_METADATA)
                  setEmbedded({})
                  setError('Choose exactly one receipt JSON file.')
                  return
                }

                const file = event.dataTransfer.files[0]

                if (file) {
                  void loadFile(file)
                }
              }}
            >
              <Upload size={28} aria-hidden="true" />

              <p
                className="dp-receipt-selected-filename"
                aria-live="polite"
              >
                {filename || 'Drag and drop a JSON file or browse'}
              </p>

              {filename && (
                <p className="dp-receipt-file-selection-notice">
                  File selected. Verification has not yet been performed.
                </p>
              )}

              <label
                className="dp-receipt-file-picker-label"
                htmlFor="dp-receipt-file"
              >
                {filename ? 'Change File' : 'Choose JSON File'}
              </label>

              <input
                ref={fileInput}
                id="dp-receipt-file"
                className="dp-receipt-native-file-input"
                type="file"
                accept=".json,application/json"
                onChange={(event) => {
                  const file = event.target.files?.[0]
                  event.target.value = ''

                  if (file) {
                    void loadFile(file)
                  }
                }}
              />


            </div>

            <p className="dp-receipt-help">
              Upload the complete portable receipt JSON, including
              the original receipt, salt and required Cardano
              commitment information. A receipt ID or transaction
              hash alone is not sufficient.
            </p>

            <button
              type="button"
              className="dp-receipt-manual-entry-button"
              onClick={() => changeMode('manual')}
            >
              Enter receipt manually
            </button>
          </>
        ) : (
          <>
            <h2>Manual receipt entry</h2>

            <p className="dp-receipt-manual-guidance">
              Paste the complete portable receipt JSON.
              Preserve the original signed evidence and receipt
              information. Supplementary values must not conflict
              with information already included in the receipt.
            </p>

            <button
              type="button"
              onClick={() => changeMode('file')}
            >
              Use file upload instead
            </button>

            <label htmlFor="dp-receipt-json">
              Complete portable receipt JSON
            </label>

            <textarea
              id="dp-receipt-json"
              rows={8}
              value={raw}
              spellCheck={false}
              onChange={(event) => updateJson(event.target.value)}
            />

            <p className="dp-receipt-help">
              Provide only metadata missing from the original
              receipt. Included metadata cannot be overridden.
            </p>
          </>
        )}

        {inspectMetadata && raw.trim() && (
          <fieldset className="dp-receipt-metadata">
            <legend>Receipt metadata</legend>

            {RECEIPT_METADATA_FIELDS.map((field) => {
              const included = embedded[field] !== undefined

              return (
                <div key={field}>
                  <label htmlFor={`dp-receipt-${field}`}>
                    {metadataLabels[field]}
                  </label>

                  <input
                    id={`dp-receipt-${field}`}
                    type={field === 'salt' ? 'password' : 'text'}
                    autoComplete="off"
                    readOnly={included}
                    value={
                      included
                        ? embedded[field] ?? ''
                        : metadata[field] ?? ''
                    }
                    onChange={(event) => {
                      invalidate()

                      setMetadata((previous) => ({
                        ...previous,
                        [field]: event.target.value,
                      }))
                    }}
                  />

                  {included && (
                    <small>Included in portable JSON</small>
                  )}
                </div>
              )
            })}
          </fieldset>
        )}

        {!inspectMetadata && (
          <p className="dp-receipt-help">
            Supplemental metadata entry requires the
            authoritative receipt schema.
          </p>
        )}

        {reading && <p role="status">Reading receipt...</p>}

        {error && (
          <p className="dp-receipt-error" role="alert">
            {error}
          </p>
        )}

        <div className="dp-receipt-form-actions">
          <button type="button" onClick={reset}>
            Clear
          </button>

          <button
            type="submit"
            className="dp-receipt-primary"
            disabled={busy || reading}
          >
            {busy ? 'Verifying...' : 'Verify Receipt'}
          </button>
        </div>
      </form>

      {result && (
        <ReceiptVerificationResult
          result={result}
          simulated={simulated}
          onVerifyAnother={reset}
        />
      )}
    </section>
  )
}