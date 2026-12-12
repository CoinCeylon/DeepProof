import { VerificationPreviewNavigation } from './VerificationPreviewNavigation'
import { useState } from 'react'
import { BrandLogo } from '../components/common/BrandLogo'
import { AppFooter } from '../components/layout/AppFooter'
import '../styles/layout.css'

import {
  MyReceipts,
  ReceiptTabs,
  VerifyReceipt,
} from '../components/receipts/ReceiptScreens'

import type {
  ReceiptListItem,
} from '../components/receipts/ReceiptScreens'

import {
  ReceiptVerificationResult,
} from '../components/receipts/ReceiptVerificationResult'

import {
  DEMO_RECEIPTS,
  createDemoReceiptJson,
  createDemoResult,
  inspectDemoMetadata,
  verifyDemoReceipt,
} from './receiptPreviewFixtures'

import '../styles/receiptPreview.css'

function downloadDemoReceipt(
  receipt: ReceiptListItem,
): void {
  const blob = new Blob(
    [createDemoReceiptJson(receipt)],
    { type: 'application/json' },
  )

  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  try {
    link.href = url
    link.download = `${receipt.requestId}-DEMO-receipt.json`
    document.body.appendChild(link)
    link.click()
  } finally {
    link.remove()

    window.setTimeout(() => {
      URL.revokeObjectURL(url)
    }, 1000)
  }
}

export function ReceiptPreview({
  initialReceiptId,
}: {
  readonly initialReceiptId?: string
} = {}) {
  const [active, setActive] =
    useState<'list' | 'verify'>('list')

  const [selected, setSelected] =
    useState<ReceiptListItem | null>(() =>
      DEMO_RECEIPTS.find(
        (receipt) => receipt.receiptId === initialReceiptId,
      ) ?? null,
    )

  const [initialJson, setInitialJson] = useState('')
  const [revision, setRevision] = useState(0)

  function navigate(next: 'list' | 'verify') {
    setSelected(null)
    setInitialJson('')
    setActive(next)
    setRevision((previous) => previous + 1)
  }

  function verifySelected(receipt: ReceiptListItem) {
    setSelected(null)
    setInitialJson(createDemoReceiptJson(receipt))
    setActive('verify')
    setRevision((previous) => previous + 1)
  }

  return (
    <div className="dp-receipt-preview">
      <header className="dp-receipt-preview-header">
        <BrandLogo
          variant="horizontal"
          theme="dark"
          decorative
        />
        <span>Person 4 - Receipt Preview</span>
      </header>

      <main className="dp-receipt-preview-main">
        <VerificationPreviewNavigation active="receipts" />

        <p className="dp-receipt-preview-warning">
          DEMO ONLY - Synthetic receipts and simulated
          verification. No genuine Midnight or Cardano
          verification is performed.
        </p>

        <ReceiptTabs
          active={active}
          onChange={navigate}
        />

        {active === 'list' && (
          <MyReceipts
            receipts={DEMO_RECEIPTS}
            simulated
            onView={setSelected}
            onDownload={downloadDemoReceipt}
            onVerify={verifySelected}
          />
        )}

        {active === 'list' && selected && (
          <section
            className="dp-receipt-preview-detail"
            aria-label="Selected receipt details"
          >
            <button
              type="button"
              onClick={() => setSelected(null)}
            >
              Close receipt details
            </button>

            <ReceiptVerificationResult
              result={createDemoResult(selected)}
              simulated
              onVerifyAnother={() => navigate('verify')}
            />
          </section>
        )}

        {active === 'verify' && (
          <>
            <div className="dp-receipt-preview-controls">
              <button
                type="button"
                onClick={() => {
                  const receipt = DEMO_RECEIPTS[0]

                  if (receipt) {
                    verifySelected(receipt)
                  }
                }}
              >
                Load sample receipt
              </button>

              <button
                type="button"
                onClick={() => navigate('list')}
              >
                Reset preview
              </button>
            </div>

            <VerifyReceipt
              key={revision}
              simulated
              initialJson={initialJson}
              inspectMetadata={inspectDemoMetadata}
              verifyReceipt={verifyDemoReceipt}
            />
          </>
        )}
      </main>

      <AppFooter />
    </div>
  )
}