import { useLocation, useNavigate } from 'react-router'

import {
  MyReceipts,
  ReceiptPageHeading,
  ReceiptTabs,
  VerifyReceipt,
} from '../components/receipts/ReceiptScreens'

import type {
  VerifyReceiptProps,
} from '../components/receipts/ReceiptScreens'

import { ROUTES } from '../routes/paths'

import '../styles/consolidatedReceipts.css'

const verifyReceipt: VerifyReceiptProps['verifyReceipt'] =
  async () => {
    throw new Error(
      'Receipt verification is awaiting backend integration.',
    )
  }

function receiptUnavailable(): never {
  throw new Error(
    'Stored receipt retrieval is not currently available.',
  )
}

export function ConsolidatedReceiptsPage() {
  const location = useLocation()
  const navigate = useNavigate()

  const active =
    location.pathname.replace(/\/+$/, '') === ROUTES.VERIFY_RECEIPT
      ? 'verify'
      : 'list'

  return (
    <section className="consolidated-receipts-page">
      <ReceiptPageHeading />
      <ReceiptTabs
        active={active}
        onChange={(next) => navigate(
          next === 'list'
            ? ROUTES.RECEIPTS
            : ROUTES.VERIFY_RECEIPT,
        )}
      />

      {active === 'list' ? (
        <MyReceipts
          embedded
          receipts={[]}
          error="Receipt listing is unavailable through the current backend API."
          simulated={false}
          onView={receiptUnavailable}
          onDownload={receiptUnavailable}
          onVerify={receiptUnavailable}
        />
      ) : (
        <VerifyReceipt
          embedded
          simulated={false}
          verifyReceipt={verifyReceipt}
        />
      )}
    </section>
  )
}