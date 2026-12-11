import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'

import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { MemoryRouter } from 'react-router'

import {
  ConsolidatedReceiptsPage,
} from '../../src/pages/ConsolidatedReceiptsPage'

import { ROUTES } from '../../src/routes/paths'

const mocks = vi.hoisted(() => {
  const request = vi.fn()

  return {
    request,
    auth: {
      identity: {
        userId: 'user-a',
        deviceId: 'device-a',
        memberId: 'member-a',
        circleId: 'circle-a',
        membershipStatus: 'ACTIVE',
        deviceStatus: 'ACTIVE',
        circleTrustStatus: 'TRUSTED',
        verificationAccessGranted: true,
        simulated: false,
      },
      isAuthenticated: true,
      sessionVersion: 1,
      sessionSignal: new AbortController().signal,
      apiClient: { request },
    },
  }
})

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: () => mocks.auth,
}))

const requestId =
  'req_12345678-1234-4234-8234-123456789abc'

const receiptId =
  'rcpt_12345678-1234-4234-8234-123456789abc'

const createdAt = '2026-12-09T10:00:00Z'
const commitment = 'a'.repeat(64)

function envelope() {
  return {
    receipt: {
      version: 1,
      receiptId,
      requestId,
      requestHash: 'b'.repeat(64),
      outcome: 'UNVERIFIED',
      policyVersion: 1,
      reasonCode: 'NO_CORROBORATION',
      evidence: [],
      createdAt,
    },
    salt: 'c'.repeat(64),
    cardano: {
      network: 'preprod',
      metadataLabel: 2026,
      commitment,
      txHash: 'd'.repeat(64),
      status: 'CONFIRMED',
    },
  }
}

function record(
  overrides: Record<string, unknown> = {},
) {
  return {
    requestId,
    receiptId,
    outcome: 'UNVERIFIED',
    reasonCode: 'NO_CORROBORATION',
    policyVersion: 1,
    finalisedAt: createdAt,
    receiptAvailable: true,
    cardanoStatus: 'CONFIRMED',
    ...overrides,
  }
}

function report() {
  return {
    signatureValid: true,
    requestBindingValid: true,
    validWhenSigned: true,
    historicalAcceptanceValid: true,
    outcomeConsistencyValid: true,
    trustedNow: false,
    cardanoCommitmentValid: true,
    cardanoVerification: {
      cardanoCommitmentValid: true,
      status: 'VALID',
      network: 'preprod',
      metadataLabel: 2026,
      txHash: 'd'.repeat(64),
      computedCommitment: commitment,
      onChainCommitment: commitment,
      errorCode: null,
    },
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void

  const promise = new Promise<T>(yes => {
    resolve = yes
  })

  return { promise, resolve }
}

let session: AbortController
let rows: Record<string, unknown>[]
let stored: () => Promise<unknown>
let verification: () => Promise<unknown>

function mountPage() {
  return (
    <MemoryRouter initialEntries={[ROUTES.RECEIPTS]}>
      <ConsolidatedReceiptsPage />
    </MemoryRouter>
  )
}

function switchAccount() {
  session.abort()
  session = new AbortController()

  mocks.auth = {
    ...mocks.auth,
    identity: {
      ...mocks.auth.identity,
      userId: 'user-b',
      deviceId: 'device-b',
      memberId: 'member-b',
      circleId: 'circle-b',
    },
    sessionVersion: mocks.auth.sessionVersion + 1,
    sessionSignal: session.signal,
  }
}

async function viewButton() {
  return screen.findByRole('button', {
    name: `View ${requestId}`,
  })
}

async function selectStoredVerification() {
  fireEvent.click(
    await screen.findByRole('button', {
      name: `Verify ${requestId}`,
    }),
  )

  return screen.findByLabelText(
    'Complete portable receipt JSON',
  )
}

describe('Connected receipt workflow', () => {
  beforeEach(() => {
    session = new AbortController()

    mocks.auth = {
      ...mocks.auth,
      identity: {
        userId: 'user-a',
        deviceId: 'device-a',
        memberId: 'member-a',
        circleId: 'circle-a',
        membershipStatus: 'ACTIVE',
        deviceStatus: 'ACTIVE',
        circleTrustStatus: 'TRUSTED',
        verificationAccessGranted: true,
        simulated: false,
      },
      isAuthenticated: true,
      sessionVersion: 1,
      sessionSignal: session.signal,
    }

    rows = [record()]
    stored = async () => envelope()
    verification = async () => report()

    mocks.request.mockReset()

    mocks.request.mockImplementation(
      async (
        path: string,
        decode: (value: unknown) => unknown,
      ) => {
        if (path.startsWith('/api/receipts?')) {
          return decode({ receipts: rows })
        }

        if (path === `/api/receipts/${requestId}`) {
          return decode(await stored())
        }

        if (path === '/api/receipts/verify') {
          return decode(await verification())
        }

        throw new Error(`Unexpected path: ${path}`)
      },
    )
  })

  afterEach(() => {
    cleanup()
    session.abort()
    vi.restoreAllMocks()
  })

  it('loads authenticated receipt history', async () => {
    render(mountPage())

    await viewButton()

    expect(mocks.request).toHaveBeenCalledWith(
      '/api/receipts?limit=20&offset=0',
      expect.any(Function),
      expect.objectContaining({
        authenticated: true,
        method: 'GET',
      }),
    )
  })

  it.each([
    'simulated',
    'unauthenticated',
    'aborted',
  ])('blocks receipt retrieval when %s', async condition => {
    if (condition === 'simulated') {
      mocks.auth.identity.simulated = true
    }

    if (condition === 'unauthenticated') {
      mocks.auth.isAuthenticated = false
    }

    if (condition === 'aborted') {
      session.abort()
    }

    render(mountPage())

    expect(
      screen.getByText(
        'Receipt access requires an authenticated account.',
      ),
    ).toBeTruthy()

    expect(
      screen.getByRole('navigation', {
        name: 'Receipt navigation',
      }),
    ).toBeTruthy()

    await act(async () => {
      await Promise.resolve()
    })

    expect(mocks.request).not.toHaveBeenCalled()
  })

  it('retrieves the matching stored receipt', async () => {
    render(mountPage())

    fireEvent.click(await viewButton())

    await screen.findByRole('heading', {
      name: 'Receipt Details',
    })

    expect(
      screen.getByText(receiptId),
    ).toBeTruthy()

    expect(
      screen.getByText('Portable receipt JSON'),
    ).toBeTruthy()
  })

  it('blocks unavailable receipt downloads and verification', async () => {
    rows = [
      record({
        receiptId: null,
        receiptAvailable: false,
        cardanoStatus: 'UNAVAILABLE',
      }),
    ]

    render(mountPage())

    await viewButton()

    const download = screen.getByRole(
      'button',
      { name: `Download ${requestId}` },
    ) as HTMLButtonElement

    const verify = screen.getByRole(
      'button',
      { name: `Verify ${requestId}` },
    ) as HTMLButtonElement

    expect(download.disabled).toBe(true)
    expect(verify.disabled).toBe(true)

    fireEvent.click(await viewButton())

    await screen.findByRole('heading', {
      name: 'Receipt Details',
    })

    expect(mocks.request).toHaveBeenCalledTimes(1)

    expect(
      screen.queryByText('Portable receipt JSON'),
    ).toBeNull()
  })

  it('rejects a mismatched stored receipt', async () => {
    stored = async () => {
      const value = envelope()

      value.receipt.receiptId =
        'rcpt_22345678-1234-4234-8234-123456789abc'

      return value
    }

    render(mountPage())

    fireEvent.click(await viewButton())

    await screen.findByText(
      'Unable to retrieve this receipt.',
    )

    expect(
      screen.queryByText('Portable receipt JSON'),
    ).toBeNull()
  })

  it('does not expose an earlier account receipt after switching', async () => {
    const page = render(mountPage())

    fireEvent.click(await viewButton())

    await screen.findByText('Portable receipt JSON')

    rows = []

    switchAccount()

    page.rerender(mountPage())

    await screen.findByText('No receipts available.')

    expect(
      screen.queryByText(receiptId),
    ).toBeNull()
  })

  it('discards delayed stored receipt retrieval after account switch', async () => {
    const pending = deferred<unknown>()

    stored = () => pending.promise

    const page = render(mountPage())

    fireEvent.click(await viewButton())

    await screen.findByText('Retrieving receipt...')

    rows = []

    switchAccount()
    page.rerender(mountPage())

    await screen.findByText('No receipts available.')

    await act(async () => {
      pending.resolve(envelope())
      await pending.promise
    })

    expect(
      screen.queryByText('Portable receipt JSON'),
    ).toBeNull()

    expect(screen.queryByText(receiptId)).toBeNull()
  })

  it('discards retrieval after changing receipt tabs', async () => {
    const pending = deferred<unknown>()

    stored = () => pending.promise

    render(mountPage())

    fireEvent.click(await viewButton())

    await screen.findByText('Retrieving receipt...')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Verify Receipt',
      }),
    )

    await screen.findByText(
      'Upload portable receipt JSON',
    )

    await act(async () => {
      pending.resolve(envelope())
      await pending.promise
    })

    expect(
      screen.queryByText('Portable receipt JSON'),
    ).toBeNull()
  })

  it('loads the original envelope into verification', async () => {
    render(mountPage())

    const input = await selectStoredVerification()

    expect(
      JSON.parse((input as HTMLTextAreaElement).value),
    ).toEqual(envelope())
  })

  it('refreshes receipt history without registering a receipt', async () => {
    render(mountPage())

    await viewButton()

    rows = []

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Refresh Status',
      }),
    )

    await screen.findByText('No receipts available.')

    expect(mocks.request).toHaveBeenCalledTimes(2)

    for (const call of mocks.request.mock.calls) {
      expect(call[0]).toBe(
        '/api/receipts?limit=20&offset=0',
      )
    }
  })

  it('reports retrieval failure without inventing receipt data', async () => {
    stored = async () => {
      throw new Error('Service unavailable')
    }

    render(mountPage())

    fireEvent.click(await viewButton())

    await screen.findByText(
      'Unable to retrieve this receipt.',
    )

    expect(
      screen.queryByText('Portable receipt JSON'),
    ).toBeNull()
  })

  it('does not duplicate simultaneous stored receipt retrieval', async () => {
    const pending = deferred<unknown>()

    stored = () => pending.promise

    render(mountPage())

    const button = await viewButton()

    fireEvent.click(button)
    fireEvent.click(button)

    await waitFor(() => {
      expect(mocks.request).toHaveBeenCalledTimes(2)
    })

    await act(async () => {
      pending.resolve(envelope())
      await pending.promise
    })

    await screen.findByText('Portable receipt JSON')
  })

  async function submitStoredReceipt() {
    const input = await selectStoredVerification()

    const form = input.closest('form')

    if (form !== null) {
      fireEvent.submit(form)
    } else {
      const buttons = screen.getAllByRole('button', {
        name: /^Verify Receipt$/i,
      })

      const submit = buttons.find(
        button =>
          button instanceof HTMLButtonElement &&
          button.type === 'submit',
      )

      if (!submit) {
        throw new Error(
          'Verification submission control not found.',
        )
      }

      fireEvent.click(submit)
    }

    await waitFor(() => {
      expect(
        mocks.request.mock.calls.some(
          call => call[0] === '/api/receipts/verify',
        ),
      ).toBe(true)
    })
  }


  async function submitIndependentReceipt(
    supplied = envelope(),
  ) {
    // Manual entry is collapsed by default.
    // Open the actual interface before finding its input.

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Enter receipt manually',
      }),
    )

    const input = await screen.findByRole('textbox')

    fireEvent.change(input, {
      target: {
        value: JSON.stringify(supplied),
      },
    })

    const form = input.closest('form')

    if (form !== null) {
      fireEvent.submit(form)
    } else {
      const submit = screen
        .getAllByRole('button', {
          name: /^Verify Receipt$/i,
        })
        .find(
          button =>
            button instanceof HTMLButtonElement &&
            button.type === 'submit',
        )

      if (!submit) {
        throw new Error('Verification submit not found')
      }

      fireEvent.click(submit)
    }
  }

  function mountIndependentVerification() {
    return (
      <MemoryRouter
        initialEntries={[ROUTES.VERIFY_RECEIPT]}
      >
        <ConsolidatedReceiptsPage />
      </MemoryRouter>
    )
  }

  function registrationRetrievalCalls() {
    return mocks.request.mock.calls.filter(
      call => call[0] === `/api/receipts/${requestId}`,
    )
  }

  it('retrieves registration from a direct verification route', async () => {
    render(mountIndependentVerification())

    await submitIndependentReceipt()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(mocks.request).toHaveBeenCalledWith(
      '/api/receipts?limit=20&offset=0',
      expect.any(Function),
      expect.objectContaining({
        authenticated: true,
        method: 'GET',
        signal: expect.anything(),
      }),
    )

    expect(registrationRetrievalCalls()).toHaveLength(1)

    expect(mocks.request).toHaveBeenCalledWith(
      `/api/receipts/${requestId}`,
      expect.any(Function),
      expect.objectContaining({
        authenticated: true,
        method: 'GET',
        signal: expect.anything(),
      }),
    )
  })

  it('does not retrieve registration for an absent history item', async () => {
    rows = []

    render(mountIndependentVerification())

    await submitIndependentReceipt()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(registrationRetrievalCalls()).toHaveLength(0)
  })

  it('does not retrieve an unavailable stored receipt', async () => {
    rows = [
      record({
        receiptAvailable: false,
        receiptId: null,
        cardanoStatus: 'UNAVAILABLE',
      }),
    ]

    render(mountIndependentVerification())

    await submitIndependentReceipt()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(registrationRetrievalCalls()).toHaveLength(0)
  })

  it('preserves verification when registration retrieval fails', async () => {
    stored = async () => {
      throw new Error('Registration lookup unavailable')
    }

    render(mountIndependentVerification())

    await submitIndependentReceipt()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(registrationRetrievalCalls()).toHaveLength(1)
  })

  it('preserves verification when fresh history retrieval fails', async () => {
    const originalImplementation =
      mocks.request.getMockImplementation()

    if (!originalImplementation) {
      throw new Error('Missing request mock')
    }

    mocks.request.mockImplementation(
      async (...args) => {
        if (
          typeof args[0] === 'string' &&
          args[0].startsWith('/api/receipts?')
        ) {
          throw new Error('History unavailable')
        }

        return originalImplementation(...args)
      },
    )

    render(mountIndependentVerification())

    await submitIndependentReceipt()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(registrationRetrievalCalls()).toHaveLength(0)
  })

  it('discards delayed registration retrieval after account switching', async () => {
    const pending = deferred<unknown>()

    stored = () => pending.promise

    const page = render(
      mountIndependentVerification(),
    )

    await submitIndependentReceipt()

    await waitFor(() => {
      expect(registrationRetrievalCalls()).toHaveLength(1)
    })

    const retrievalCall =
      registrationRetrievalCalls()[0]

    if (retrievalCall === undefined) {
      throw new Error('Expected registration retrieval call.')
    }

    const retrievalOptions = retrievalCall[2]

    rows = []
    switchAccount()

    page.rerender(
      mountIndependentVerification(),
    )

    await act(async () => {
      pending.resolve(envelope())
      await pending.promise
    })

    expect(retrievalOptions.signal.aborted).toBe(true)

    expect(
      screen.queryByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).toBeNull()
  })


  // Registration provenance and bounded history lookup.
  // These are isolated automated fixtures, not live
  // Cardano transactions or production account records.

  function unrelatedHistoryPage(page: number) {
    return Array.from({ length: 20 }, (_, index) => {
      const suffix = String(
        page * 20 + index + 1,
      ).padStart(12, '0')

      return record({
        requestId:
          `req_87654321-4321-4321-8321-${suffix}`,
        receiptId:
          `rcpt_87654321-4321-4321-8321-${suffix}`,
        finalisedAt: new Date(
          Date.parse(createdAt) -
            (page * 20 + index + 1) * 1000,
        ).toISOString().replace('.000Z', 'Z'),
      })
    })
  }

  function configureHistoryPages(
    pages: Record<number, unknown[]>,
  ) {
    const original =
      mocks.request.getMockImplementation()

    if (!original) {
      throw new Error('Missing request mock')
    }

    mocks.request.mockImplementation(
      async (...args) => {
        const path = args[0]

        if (
          typeof path === 'string' &&
          path.startsWith('/api/receipts?')
        ) {
          const query = new URLSearchParams(
            path.split('?')[1],
          )

          const offset = Number(
            query.get('offset'),
          )

          const decode = args[1]

          return decode({
            receipts: pages[offset] ?? [],
          })
        }

        return original(...args)
      },
    )
  }

  function historyLookupPaths() {
    return mocks.request.mock.calls
      .map(call => call[0])
      .filter(
        path =>
          typeof path === 'string' &&
          path.startsWith('/api/receipts?'),
      )
  }

  async function waitForIndependentResult() {
    return screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })
  }

  function registrationDisplayValue() {
    const label = screen.getByText(
      'Cardano registration',
      { exact: true },
    )

    const row = label.closest('div')
    const value = row?.querySelector('dd')

    if (!value) {
      throw new Error(
        'Registration value not found in technical details',
      )
    }

    return value.textContent?.trim()
  }

  it('displays authenticated confirmed registration after independent verification', async () => {
    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(registrationRetrievalCalls()).toHaveLength(1)
    expect(registrationDisplayValue()).toBe('Confirmed')

    expect(
      screen.getByRole('link', {
        name: 'View transaction on Cardano explorer',
      }).getAttribute('href'),
    ).toBe(
      `https://preprod.cardanoscan.io/transaction/${'d'.repeat(64)}`,
    )
  })

  it('does not treat uploaded confirmed registration as authoritative', async () => {
    rows = []

    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(registrationRetrievalCalls()).toHaveLength(0)
    expect(registrationDisplayValue()).toBe('Not available')

    expect(
      screen.getByText(
        'Confirmed - commitment verified',
        { exact: true },
      ),
    ).toBeTruthy()
  })

  it('uses authenticated registration instead of an older uploaded status', async () => {
    const original = envelope()

    const supplied = {
      ...original,
      cardano: {
        ...original.cardano,
        status: 'PENDING',
      },
    }

    render(mountIndependentVerification())

    await submitIndependentReceipt(supplied)
    await waitForIndependentResult()

    expect(registrationRetrievalCalls()).toHaveLength(1)
    expect(registrationDisplayValue()).toBe('Confirmed')
  })

  it('does not establish registration from a different stored salt', async () => {
    stored = async () => ({
      ...envelope(),
      salt: 'e'.repeat(64),
    })

    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(registrationRetrievalCalls()).toHaveLength(1)
    expect(registrationDisplayValue()).toBe('Not available')
  })

  it('requires both request and receipt identifiers to match', async () => {
    rows = [
      record({
        receiptId:
          'rcpt_87654321-4321-4321-8321-000000000001',
      }),
    ]

    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(registrationRetrievalCalls()).toHaveLength(0)
    expect(registrationDisplayValue()).toBe('Not available')
  })

  it('retrieves a matching receipt on the second history page', async () => {
    configureHistoryPages({
      0: unrelatedHistoryPage(0),
      20: [record()],
    })

    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(historyLookupPaths()).toEqual([
      '/api/receipts?limit=20&offset=0',
      '/api/receipts?limit=20&offset=20',
    ])

    expect(registrationRetrievalCalls()).toHaveLength(1)
    expect(registrationDisplayValue()).toBe('Confirmed')
  })

  it('retrieves a matching receipt on the fifth permitted page', async () => {
    configureHistoryPages({
      0: unrelatedHistoryPage(0),
      20: unrelatedHistoryPage(1),
      40: unrelatedHistoryPage(2),
      60: unrelatedHistoryPage(3),
      80: [record()],
    })

    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(historyLookupPaths()).toEqual([
      '/api/receipts?limit=20&offset=0',
      '/api/receipts?limit=20&offset=20',
      '/api/receipts?limit=20&offset=40',
      '/api/receipts?limit=20&offset=60',
      '/api/receipts?limit=20&offset=80',
    ])

    expect(registrationRetrievalCalls()).toHaveLength(1)
    expect(registrationDisplayValue()).toBe('Confirmed')
  })

  it('never requests a sixth supplementary history page', async () => {
    configureHistoryPages({
      0: unrelatedHistoryPage(0),
      20: unrelatedHistoryPage(1),
      40: unrelatedHistoryPage(2),
      60: unrelatedHistoryPage(3),
      80: unrelatedHistoryPage(4),
      100: [record()],
    })

    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(historyLookupPaths()).toEqual([
      '/api/receipts?limit=20&offset=0',
      '/api/receipts?limit=20&offset=20',
      '/api/receipts?limit=20&offset=40',
      '/api/receipts?limit=20&offset=60',
      '/api/receipts?limit=20&offset=80',
    ])

    expect(registrationRetrievalCalls()).toHaveLength(0)
    expect(registrationDisplayValue()).toBe('Not available')

    expect(
      screen.getByText(
        'Confirmed - commitment verified',
        { exact: true },
      ),
    ).toBeTruthy()
  })

  it('stops supplementary lookup after a short history page', async () => {
    configureHistoryPages({
      0: unrelatedHistoryPage(0).slice(0, 3),
      20: [record()],
    })

    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(historyLookupPaths()).toEqual([
      '/api/receipts?limit=20&offset=0',
    ])

    expect(registrationRetrievalCalls()).toHaveLength(0)
    expect(registrationDisplayValue()).toBe('Not available')
  })

  it('stops supplementary lookup after an empty subsequent page', async () => {
    configureHistoryPages({
      0: unrelatedHistoryPage(0),
      20: [],
      40: [record()],
    })

    render(mountIndependentVerification())

    await submitIndependentReceipt()
    await waitForIndependentResult()

    expect(historyLookupPaths()).toEqual([
      '/api/receipts?limit=20&offset=0',
      '/api/receipts?limit=20&offset=20',
    ])

    expect(registrationRetrievalCalls()).toHaveLength(0)
    expect(registrationDisplayValue()).toBe('Not available')
  })

  it.each([
    [true, 'Valid'],
    [false, 'Invalid'],
    [null, 'Unavailable'],
  ] as const)(
    'displays authoritative backend validity %s',
    async (value, expectedLabel) => {
      verification = async () => ({
        ...report(),
        overallReceiptValid: value,
      })

      render(mountIndependentVerification())

      await submitIndependentReceipt()

      const result = await waitForIndependentResult()

      const label = Array.from(
        result.querySelectorAll('dt'),
      ).find(
        item => item.textContent?.trim() === 'Receipt validity',
      )

      expect(label).toBeDefined()

      expect(label?.nextElementSibling?.textContent?.trim())
        .toBe(expectedLabel)
    },
  )

  it('keeps legacy connected verification unavailable', async () => {
    verification = async () => report()

    render(mountIndependentVerification())

    await submitIndependentReceipt()

    const result = await waitForIndependentResult()

    const label = Array.from(
      result.querySelectorAll('dt'),
    ).find(
      item => item.textContent?.trim() === 'Receipt validity',
    )

    expect(label).toBeDefined()

    expect(label?.nextElementSibling?.textContent?.trim())
      .toBe('Unavailable')
  })

  it('does not replace authoritative validity with current distrust', async () => {
    verification = async () => ({
      ...report(),
      trustedNow: false,
      overallReceiptValid: true,
    })

    render(mountIndependentVerification())

    await submitIndependentReceipt()

    const result = await waitForIndependentResult()

    const labels = Array.from(
      result.querySelectorAll('dt'),
    )

    const validity = labels.find(
      item => item.textContent?.trim() === 'Receipt validity',
    )

    const trust = labels.find(
      item => item.textContent?.trim() === 'Current device trust',
    )

    expect(validity).toBeDefined()
    expect(trust).toBeDefined()

    expect(validity?.nextElementSibling?.textContent?.trim())
      .toBe('Valid')

    expect(trust?.nextElementSibling?.textContent?.trim())
      .toBe('Not trusted')
  })


  it('submits the complete original stored envelope', async () => {
    render(mountPage())

    await submitStoredReceipt()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(mocks.request).toHaveBeenCalledWith(
      '/api/receipts/verify',
      expect.any(Function),
      expect.objectContaining({
        authenticated: true,
        method: 'POST',
        body: envelope(),
      }),
    )
  })

  it('preserves historical trust when current trust fails', async () => {
    render(mountPage())

    await submitStoredReceipt()

    await screen.findByRole('region', {
      name: 'Receipt Verification Result',
    })

    expect(
      screen.getByText(
        /This does not change the historical trust recorded at signing/i,
      ),
    ).toBeTruthy()

    const historical = document.querySelector(
      '[data-check="validWhenSigned"]',
    )

    const current = document.querySelector(
      '[data-check="trustedNow"]',
    )

    expect(historical).not.toBeNull()
    expect(current).not.toBeNull()
    expect(current?.textContent).toMatch(/Failed/i)
    expect(historical?.textContent).not.toMatch(/\bFailed\b/i)
  })

  it('discards delayed verification after account switching', async () => {
    const pending = deferred<unknown>()

    verification = () => pending.promise

    const page = render(mountPage())

    await submitStoredReceipt()

    rows = []
    switchAccount()
    page.rerender(mountPage())

    await act(async () => {
      pending.resolve(report())
      await pending.promise
    })

    expect(
      screen.queryByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).toBeNull()

    expect(
      screen.queryByText(
        /Current device trust validation failed/i,
      ),
    ).toBeNull()
  })

  it('discards delayed verification after clearing input', async () => {
    const pending = deferred<unknown>()

    verification = () => pending.promise

    render(mountPage())

    await submitStoredReceipt()

    fireEvent.click(
      screen.getByRole('button', { name: 'Clear' }),
    )

    await act(async () => {
      pending.resolve(report())
      await pending.promise
    })

    expect(
      screen.queryByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).toBeNull()
  })

  it('does not display a fabricated result on verification failure', async () => {
    verification = async () => {
      throw new Error('Verification service unavailable')
    }

    render(mountPage())

    await submitStoredReceipt()

    await waitFor(() => {
      expect(
        screen.getAllByRole('alert').length,
      ).toBeGreaterThan(0)
    })

    expect(
      screen.queryByRole('region', {
        name: 'Receipt Verification Result',
      }),
    ).toBeNull()
  })

  it('downloads the original portable receipt JSON', async () => {
    const createUrl = vi.fn(
      (_blob: Blob) => 'blob:receipt-test',
    )

    const revokeUrl = vi.fn()

    const previousCreate = Object.getOwnPropertyDescriptor(
      URL,
      'createObjectURL',
    )

    const previousRevoke = Object.getOwnPropertyDescriptor(
      URL,
      'revokeObjectURL',
    )

    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      value: createUrl,
    })

    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      value: revokeUrl,
    })

    const clicked: string[] = []

    vi.spyOn(
      HTMLAnchorElement.prototype,
      'click',
    ).mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      clicked.push(this.download)
    })

    try {
      render(mountPage())

      fireEvent.click(
        await screen.findByRole('button', {
          name: `Download ${requestId}`,
        }),
      )

      await screen.findByText(
        'Receipt downloaded successfully.',
      )

      expect(createUrl).toHaveBeenCalledTimes(1)

      const blob = createUrl.mock.calls[0]?.[0]

      expect(blob).toBeDefined()
      expect(blob?.type).toBe('application/json')

      if (!blob) {
        throw new Error('Receipt download Blob missing.')
      }

      const json = await new Promise<string>(
        (resolve, reject) => {
          const reader = new FileReader()

          reader.onload = () =>
            resolve(String(reader.result))

          reader.onerror = () =>
            reject(reader.error)

          reader.readAsText(blob)
        },
      )

      expect(JSON.parse(json)).toEqual(envelope())

      expect(clicked).toEqual([
        `${receiptId}.json`,
      ])

      expect(revokeUrl).toHaveBeenCalledWith(
        'blob:receipt-test',
      )
    } finally {
      if (previousCreate) {
        Object.defineProperty(
          URL, 'createObjectURL', previousCreate,
        )
      } else {
        Reflect.deleteProperty(URL, 'createObjectURL')
      }

      if (previousRevoke) {
        Object.defineProperty(
          URL, 'revokeObjectURL', previousRevoke,
        )
      } else {
        Reflect.deleteProperty(URL, 'revokeObjectURL')
      }
    }
  })

  it('does not download a receipt after its session is aborted', async () => {
    const pending = deferred<unknown>()

    stored = () => pending.promise

    const click = vi.spyOn(
      HTMLAnchorElement.prototype,
      'click',
    ).mockImplementation(() => {})

    const page = render(mountPage())

    fireEvent.click(
      await screen.findByRole('button', {
        name: `Download ${requestId}`,
      }),
    )

    await screen.findByText('Retrieving receipt...')

    rows = []
    switchAccount()
    page.rerender(mountPage())

    await act(async () => {
      pending.resolve(envelope())
      await pending.promise
    })

    expect(click).not.toHaveBeenCalled()

    expect(
      screen.queryByText(
        'Receipt downloaded successfully.',
      ),
    ).toBeNull()
  })

  it('does not navigate to verification after account switching', async () => {
    const pending = deferred<unknown>()

    stored = () => pending.promise

    const page = render(mountPage())

    fireEvent.click(
      await screen.findByRole('button', {
        name: `Verify ${requestId}`,
      }),
    )

    await screen.findByText('Retrieving receipt...')

    rows = []
    switchAccount()
    page.rerender(mountPage())

    await act(async () => {
      pending.resolve(envelope())
      await pending.promise
    })

    expect(
      screen.queryByLabelText(
        'Complete portable receipt JSON',
      ),
    ).toBeNull()
  })

})
