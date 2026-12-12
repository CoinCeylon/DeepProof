import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'

import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  MemoryRouter,
  Route,
  Routes,
} from 'react-router'

import {
  RequestDetailsPage,
} from '../../src/pages/RequestDetailsPage'

import {
  mockRequestDetails,
  mockWaitingStatus,
} from '../../src/mocks/requestDetailsMockData'

import {
  createServerClockSnapshot,
} from '../../src/utils/time'

import type {
  WaitingStatusResponse,
} from '../../src/types/request'

const mocks = vi.hoisted(() => ({
  auth: vi.fn(),
  details: vi.fn(),
  service: vi.fn(),
  cancel: vi.fn(),
  early: vi.fn(),
  refresh: vi.fn(),
  evidenceRefresh: vi.fn(),
  directoryRefresh: vi.fn(),
}))

vi.mock('../../src/hooks/useAuth', () => ({
  useAuth: mocks.auth,
}))

vi.mock('../../src/hooks/useRequestDetails', () => ({
  useRequestDetails: mocks.details,
}))

vi.mock('../../src/hooks/useRequestService', () => ({
  useRequestService: mocks.service,
}))

vi.mock('../../src/hooks/useRequestDirectory', () => ({
  useRequestDirectory: () => ({
    resolveMemberName: () => 'Test Member',
    resolveCircleName: () => 'Test Circle',
    refresh: mocks.directoryRefresh,
  }),
}))

vi.mock('../../src/hooks/useRequestEvidence', () => ({
  useRequestEvidence: () => ({
    state: { status: 'idle' },
    evidence: undefined,
    refresh: mocks.evidenceRefresh,
  }),
}))

const REQUEST_ID = mockRequestDetails.request.requestId

const SERVER_TIME = '2026-12-09T10:00:00Z'

const EXPIRES_AT = '2026-12-09T10:10:00Z'

const details = {
  ...mockRequestDetails,
  request: {
    ...mockRequestDetails.request,
    createdAt: SERVER_TIME,
  },
  challenge: {
    ...mockRequestDetails.challenge,
    issuedAt: SERVER_TIME,
    expiresAt: EXPIRES_AT,
  },
}

let controller: AbortController

let identity: {
  simulated: boolean
  userId: string
  deviceId: string
  circleId: string
}

let waiting: WaitingStatusResponse

let clock: ReturnType<typeof createServerClockSnapshot>

const dialogPrototype = HTMLDialogElement.prototype

const originalShowModal = Object.getOwnPropertyDescriptor(
  dialogPrototype,
  'showModal',
)

const originalClose = Object.getOwnPropertyDescriptor(
  dialogPrototype,
  'close',
)

let installedShowModal = false
let installedClose = false

beforeAll(() => {
  if (typeof dialogPrototype.showModal !== 'function') {
    Object.defineProperty(dialogPrototype, 'showModal', {
      configurable: true,
      writable: true,
      value: function (this: HTMLDialogElement) {
        this.setAttribute('open', '')
      },
    })

    installedShowModal = true
  }

  if (typeof dialogPrototype.close !== 'function') {
    Object.defineProperty(dialogPrototype, 'close', {
      configurable: true,
      writable: true,
      value: function (this: HTMLDialogElement) {
        this.removeAttribute('open')
      },
    })

    installedClose = true
  }
})

afterAll(() => {
  if (installedShowModal) {
    if (originalShowModal) {
      Object.defineProperty(
        dialogPrototype,
        'showModal',
        originalShowModal,
      )
    } else {
      Reflect.deleteProperty(dialogPrototype, 'showModal')
    }
  }

  if (installedClose) {
    if (originalClose) {
      Object.defineProperty(
        dialogPrototype,
        'close',
        originalClose,
      )
    } else {
      Reflect.deleteProperty(dialogPrototype, 'close')
    }
  }
})

beforeEach(() => {
  vi.resetAllMocks()

  controller = new AbortController()

  identity = {
    simulated: false,
    userId: details.request.requesterId,
    deviceId: 'device-test',
    circleId: details.request.circleId,
  }

  waiting = {
    ...mockWaitingStatus,
    serverTime: SERVER_TIME,
    expiresAt: EXPIRES_AT,
    corroborationAvailableAt: '2026-12-09T10:05:00Z',
    outcome: 'UNVERIFIED',
    reasonCode: 'AWAITING_RESPONSES',
    canCancel: false,
    canRequestEarlyCorroboration: false,
  }

  clock = createServerClockSnapshot(SERVER_TIME)

  mocks.auth.mockImplementation(() => ({
    identity,
    status: 'authenticated',
    isAuthenticated: true,
    sessionVersion: 1,
    sessionSignal: controller.signal,
  }))

  mocks.details.mockImplementation(() => ({
    state: {
      status: 'success',
      data: {
        details,
        waitingStatus: waiting,
        clock,
      },
    },
    refresh: mocks.refresh,
  }))

  const service = {
    cancelRequest: mocks.cancel,
    requestEarlyCorroboration: mocks.early,
  }

  mocks.service.mockReturnValue(service)

  // Keep the submission pending until test cleanup.
  // No real network request is permitted.
  const pending = (_id: string, signal: AbortSignal) =>
    new Promise<never>((_resolve, reject) => {
      if (signal.aborted) {
        reject(new DOMException('Aborted', 'AbortError'))
        return
      }

      signal.addEventListener(
        'abort',
        () => reject(
          new DOMException('Aborted', 'AbortError'),
        ),
        { once: true },
      )
    })

  mocks.cancel.mockImplementation(pending)
  mocks.early.mockImplementation(pending)
})

afterEach(async () => {
  await act(async () => {
    controller.abort()
    cleanup()
  })
})

function page() {
  return (
    <MemoryRouter
      initialEntries={[`/requests/${REQUEST_ID}`]}
    >
      <Routes>
        <Route
          path="/requests/:requestId"
          element={<RequestDetailsPage />}
        />
      </Routes>
    </MemoryRouter>
  )
}

function cancelButton() {
  return screen.queryByRole('button', {
    name: 'Cancel Request',
  })
}

function earlyButton() {
  return screen.queryByRole('button', {
    name: 'Sender Unavailable',
  })
}

function expectNoMutation() {
  expect(mocks.cancel).not.toHaveBeenCalled()
  expect(mocks.early).not.toHaveBeenCalled()
}

function confirmAction(
  action: 'cancel' | 'corroborate',
) {
  const button = action === 'cancel'
    ? cancelButton()
    : earlyButton()

  expect(button).not.toBeNull()

  fireEvent.click(button!)

  const confirmation = within(
    screen.getByRole('dialog'),
  ).getByRole('button', {
    name: action === 'cancel'
      ? 'Cancel Request'
      : 'Request Corroboration',
  })

  fireEvent.click(confirmation)
}

describe('Connected request page action permissions', () => {
  it.each([
    [false, false],
    [true, false],
    [false, true],
    [true, true],
  ])(
    'honours backend permissions: cancel=%s early=%s',
    (cancel, early) => {
      waiting = {
        ...waiting,
        canCancel: cancel,
        canRequestEarlyCorroboration: early,
      }

      render(page())

      expect(Boolean(cancelButton())).toBe(cancel)
      expect(Boolean(earlyButton())).toBe(early)

      expectNoMutation()
    },
  )

  it('fails closed when permissions are absent', () => {
    delete waiting.canCancel
    delete waiting.canRequestEarlyCorroboration

    render(page())

    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()

    expectNoMutation()
  })

  it('does not submit for a foreign requester', () => {
    waiting.canCancel = true
    waiting.canRequestEarlyCorroboration = true

    identity = {
      ...identity,
      userId: 'other-user',
    }

    render(page())

    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()

    expectNoMutation()
  })

  it('does not submit for a foreign circle', () => {
    waiting.canCancel = true
    waiting.canRequestEarlyCorroboration = true

    identity = {
      ...identity,
      circleId: 'other-circle',
    }

    render(page())

    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()

    expectNoMutation()
  })

  it('does not submit with simulated identity', () => {
    waiting.canCancel = true
    waiting.canRequestEarlyCorroboration = true

    identity = {
      ...identity,
      simulated: true,
    }

    render(page())

    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()

    expectNoMutation()
  })

  it('does not submit without a device identity', () => {
    waiting.canCancel = true
    waiting.canRequestEarlyCorroboration = true

    identity = {
      ...identity,
      deviceId: '',
    }

    render(page())

    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()

    expectNoMutation()
  })

  it('does not submit for an aborted session', () => {
    waiting.canCancel = true
    waiting.canRequestEarlyCorroboration = true

    controller.abort()

    render(page())

    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()

    expectNoMutation()
  })

  it('does not submit after the authoritative deadline', () => {
    waiting.canCancel = true
    waiting.canRequestEarlyCorroboration = true

    waiting.serverTime = EXPIRES_AT

    clock = createServerClockSnapshot(EXPIRES_AT)

    render(page())

    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()

    expectNoMutation()
  })

  it('does not submit for a mismatched waiting status', () => {
    waiting.canCancel = true
    waiting.canRequestEarlyCorroboration = true

    waiting.requestId = 'different-request'

    render(page())

    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()

    expectNoMutation()
  })

  it('invokes the cancellation service exactly once', () => {
    waiting.canCancel = true

    render(page())

    confirmAction('cancel')

    expect(mocks.cancel).toHaveBeenCalledTimes(1)

    expect(mocks.cancel).toHaveBeenCalledWith(
      REQUEST_ID,
      expect.any(AbortSignal),
    )

    expect(mocks.early).not.toHaveBeenCalled()
  })

  it('invokes the early corroboration service exactly once', () => {
    waiting.canRequestEarlyCorroboration = true

    render(page())

    confirmAction('corroborate')

    expect(mocks.early).toHaveBeenCalledTimes(1)

    expect(mocks.early).toHaveBeenCalledWith(
      REQUEST_ID,
      expect.any(AbortSignal),
    )

    expect(mocks.cancel).not.toHaveBeenCalled()
  })

  it.each([
    ['cancel', 'canCancel'],
    ['corroborate', 'canRequestEarlyCorroboration'],
  ] as const)(
    'blocks %s when permission is withdrawn before confirmation',
    (action, field) => {
      waiting.canCancel = true
      waiting.canRequestEarlyCorroboration = true

      const { rerender } = render(page())

      fireEvent.click(
        action === 'cancel'
          ? cancelButton()!
          : earlyButton()!,
      )

      waiting = {
        ...waiting,
        [field]: false,
      }

      rerender(page())

      fireEvent.click(
        within(screen.getByRole('dialog'))
          .getByRole('button', {
            name: action === 'cancel'
              ? 'Cancel Request'
              : 'Request Corroboration',
          }),
      )

      expectNoMutation()
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'blocks further actions while %s is pending',
    (action) => {
      waiting.canCancel = true
      waiting.canRequestEarlyCorroboration = true

      render(page())

      confirmAction(action)

      expect(cancelButton()).toBeNull()
      expect(earlyButton()).toBeNull()

      expect(
        mocks.cancel.mock.calls.length +
        mocks.early.mock.calls.length,
      ).toBe(1)
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'retains the pending submission guard across remount for %s',
    (action) => {
      waiting.canCancel = true
      waiting.canRequestEarlyCorroboration = true

      const first = render(page())

      confirmAction(action)

      first.unmount()

      render(page())

      expect(cancelButton()).toBeNull()
      expect(earlyButton()).toBeNull()

      expect(
        mocks.cancel.mock.calls.length +
        mocks.early.mock.calls.length,
      ).toBe(1)
    },
  )
})

describe('Connected request action reconciliation', () => {
  function enableBothActions() {
    waiting = {
      ...waiting,
      canCancel: true,
      canRequestEarlyCorroboration: true,
    }
  }

  function selectedService(
    action: 'cancel' | 'corroborate',
  ) {
    return action === 'cancel'
      ? mocks.cancel
      : mocks.early
  }

  function totalSubmissions() {
    return (
      mocks.cancel.mock.calls.length +
      mocks.early.mock.calls.length
    )
  }

  function expectActionsBlocked() {
    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()
  }

  function deferredResponse() {
    let resolve!: (value: unknown) => void
    let reject!: (reason: unknown) => void

    const promise = new Promise<unknown>(
      (resolvePromise, rejectPromise) => {
        resolve = resolvePromise
        reject = rejectPromise
      },
    )

    return {
      promise,
      resolve,
      reject,
    }
  }

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'refreshes after successful %s without automatically resubmitting',
    async (action) => {
      enableBothActions()

      const response = deferredResponse()

      selectedService(action)
        .mockReturnValueOnce(response.promise)

      render(page())

      confirmAction(action)

      expect(totalSubmissions()).toBe(1)

      const refreshCount =
        mocks.refresh.mock.calls.length

      await act(async () => {
        response.resolve({
          requestId: REQUEST_ID,
          cancelledBy: details.request.requesterId,
        })
      })

      expect(
        mocks.refresh.mock.calls.length,
      ).toBeGreaterThan(refreshCount)

      expectActionsBlocked()
      expect(totalSubmissions()).toBe(1)
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'retains %s protection when successful response is followed by stale waiting status',
    async (action) => {
      enableBothActions()

      const response = deferredResponse()

      selectedService(action)
        .mockReturnValueOnce(response.promise)

      const view = render(page())

      confirmAction(action)

      await act(async () => {
        response.resolve({
          requestId: REQUEST_ID,
          cancelledBy: details.request.requesterId,
        })
      })

      waiting = {
        ...waiting,
        serverTime: '2026-12-09T10:00:05Z',
      }

      view.rerender(page())

      expectActionsBlocked()
      expect(totalSubmissions()).toBe(1)
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'does not retry %s after an uncertain transport failure',
    async (action) => {
      enableBothActions()

      const response = deferredResponse()

      selectedService(action)
        .mockReturnValueOnce(response.promise)

      const view = render(page())

      confirmAction(action)

      const refreshCount =
        mocks.refresh.mock.calls.length

      await act(async () => {
        response.reject(
          new TypeError('Failed to fetch'),
        )
      })

      expect(
        mocks.refresh.mock.calls.length,
      ).toBeGreaterThan(refreshCount)

      waiting = {
        ...waiting,
        serverTime: '2026-12-09T10:00:05Z',
      }

      view.rerender(page())

      expectActionsBlocked()
      expect(totalSubmissions()).toBe(1)
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'preserves uncertain %s protection after component remount',
    async (action) => {
      enableBothActions()

      const response = deferredResponse()

      selectedService(action)
        .mockReturnValueOnce(response.promise)

      const first = render(page())

      confirmAction(action)

      await act(async () => {
        response.reject(
          new TypeError('Failed to fetch'),
        )
      })

      first.unmount()

      render(page())

      expectActionsBlocked()
      expect(totalSubmissions()).toBe(1)
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'does not release %s protection using another request status',
    async (action) => {
      enableBothActions()

      const response = deferredResponse()

      selectedService(action)
        .mockReturnValueOnce(response.promise)

      const first = render(page())

      confirmAction(action)

      await act(async () => {
        response.reject(
          new TypeError('Failed to fetch'),
        )
      })

      const originalWaiting = waiting

      waiting = {
        ...waiting,
        requestId: 'different-request',
        earlyCorroborationRequestedAt:
          '2026-12-09T10:00:02Z',
      }

      first.rerender(page())

      expectActionsBlocked()

      waiting = {
        ...originalWaiting,
      }

      first.rerender(page())

      first.unmount()

      render(page())

      expectActionsBlocked()
      expect(totalSubmissions()).toBe(1)
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'isolates a new authenticated session from previous %s completion',
    async (action) => {
      enableBothActions()

      const response = deferredResponse()

      selectedService(action)
        .mockReturnValueOnce(response.promise)

      const first = render(page())

      confirmAction(action)

      const previousController = controller

      first.unmount()
      previousController.abort()

      controller = new AbortController()

      render(page())

      expect(cancelButton()).not.toBeNull()
      expect(earlyButton()).not.toBeNull()

      const refreshCount =
        mocks.refresh.mock.calls.length

      await act(async () => {
        response.resolve({
          requestId: REQUEST_ID,
          cancelledBy: details.request.requesterId,
        })
      })

      expect(
        mocks.refresh.mock.calls.length,
      ).toBe(refreshCount)

      expect(cancelButton()).not.toBeNull()
      expect(earlyButton()).not.toBeNull()

      expect(totalSubmissions()).toBe(1)
    },
  )
})


describe('Connected authoritative reconciliation recovery', () => {
  const ACCEPTED_AT = '2026-12-09T10:00:02Z'
  const UPDATED_TIME = '2026-12-09T10:00:05Z'

  function enableBothActions() {
    waiting = {
      ...waiting,
      canCancel: true,
      canRequestEarlyCorroboration: true,
    }
  }

  function deferredEarlyResponse() {
    let resolve!: (value: unknown) => void
    let reject!: (reason: unknown) => void

    const promise = new Promise<unknown>(
      (resolvePromise, rejectPromise) => {
        resolve = resolvePromise
        reject = rejectPromise
      },
    )

    mocks.early.mockReturnValueOnce(promise)

    return { resolve, reject }
  }

  function publishEarlyAcceptance(
    overrides: Partial<WaitingStatusResponse> = {},
  ) {
    waiting = {
      ...waiting,
      requestId: REQUEST_ID,
      requestStatus: 'delivered',
      challengeState: 'issued',
      serverTime: UPDATED_TIME,
      corroborationAvailableAt: ACCEPTED_AT,
      corroborationAvailable: true,
      earlyCorroborationRequestedAt: ACCEPTED_AT,
      outcome: 'UNVERIFIED',
      reasonCode: 'AWAITING_RESPONSES',
      isFinal: false,
      canCancel: true,
      canRequestEarlyCorroboration: false,
      ...overrides,
    }

    clock = createServerClockSnapshot(UPDATED_TIME)
  }

  function expectBlocked() {
    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()
  }

  function expectCancellationAvailable() {
    expect(cancelButton()).not.toBeNull()
    expect(earlyButton()).toBeNull()
    expect(mocks.early).toHaveBeenCalledTimes(1)
    expect(mocks.cancel).not.toHaveBeenCalled()
  }

  it.each([
    'success',
    'uncertain',
  ] as const)(
    'releases early corroboration protection after authoritative acceptance following %s',
    async (settlement) => {
      enableBothActions()

      const response = deferredEarlyResponse()

      const view = render(page())

      confirmAction('corroborate')

      expectBlocked()

      await act(async () => {
        if (settlement === 'success') {
          response.resolve({
            requestId: REQUEST_ID,
            earlyCorroborationRequestedAt: ACCEPTED_AT,
          })
        } else {
          response.reject(
            new TypeError('Failed to fetch'),
          )
        }
      })

      expectBlocked()

      publishEarlyAcceptance()

      view.rerender(page())

      expectCancellationAvailable()

      confirmAction('cancel')

      expect(mocks.cancel).toHaveBeenCalledTimes(1)

      expect(mocks.cancel).toHaveBeenCalledWith(
        REQUEST_ID,
        expect.any(AbortSignal),
      )

      expect(mocks.early).toHaveBeenCalledTimes(1)
    },
  )

  it.each([
    'resolve',
    'reject',
  ] as const)(
    'reactively reconciles delayed %s after component remount',
    async (settlement) => {
      enableBothActions()

      const response = deferredEarlyResponse()

      const first = render(page())

      confirmAction('corroborate')

      expectBlocked()

      first.unmount()

      publishEarlyAcceptance()

      render(page())

      // The old operation has not settled yet.
      expectBlocked()

      await act(async () => {
        if (settlement === 'resolve') {
          response.resolve({
            requestId: REQUEST_ID,
            earlyCorroborationRequestedAt: ACCEPTED_AT,
          })
        } else {
          response.reject(
            new TypeError('Failed to fetch'),
          )
        }
      })

      // No manual rerender after settlement:
      // the external guard store must notify this mount.
      expectCancellationAvailable()

      confirmAction('cancel')

      expect(mocks.cancel).toHaveBeenCalledTimes(1)
      expect(mocks.early).toHaveBeenCalledTimes(1)
    },
  )

  const inconsistentStatuses: Array<
    [string, Partial<WaitingStatusResponse>]
  > = [
    [
      'missing early timestamp',
      { earlyCorroborationRequestedAt: null },
    ],
    [
      'invalid early timestamp',
      { earlyCorroborationRequestedAt: 'invalid' },
    ],
    [
      'timestamp before challenge issuance',
      {
        earlyCorroborationRequestedAt:
          '2026-12-09T09:59:59Z',
      },
    ],
    [
      'timestamp after authoritative server time',
      {
        earlyCorroborationRequestedAt:
          '2026-12-09T10:00:06Z',
      },
    ],
    [
      'timestamp at expiry',
      {
        earlyCorroborationRequestedAt: EXPIRES_AT,
      },
    ],
    [
      'corroboration still unavailable',
      { corroborationAvailable: false },
    ],
    [
      'early permission still granted',
      { canRequestEarlyCorroboration: true },
    ],
    [
      'mismatched policy version',
      {
        policyVersion:
          details.request.policyVersion + 1,
      },
    ],
    [
      'mismatched request identity',
      { requestId: 'different-request' },
    ],
  ]

  it.each(inconsistentStatuses)(
    'retains protection for %s until valid reconciliation',
    async (_label, overrides) => {
      enableBothActions()

      const response = deferredEarlyResponse()

      const view = render(page())

      confirmAction('corroborate')

      await act(async () => {
        response.reject(
          new TypeError('Failed to fetch'),
        )
      })

      expectBlocked()

      publishEarlyAcceptance(overrides)

      view.rerender(page())

      expectBlocked()

      expect(mocks.early).toHaveBeenCalledTimes(1)
      expect(mocks.cancel).not.toHaveBeenCalled()

      // Restore the correct policy and request bindings
      // before publishing a valid authoritative result.
      publishEarlyAcceptance({
        requestId: REQUEST_ID,
        policyVersion: details.request.policyVersion,
      })

      view.rerender(page())

      expectCancellationAvailable()
    },
  )

  it(
    'does not release a cancellation guard using early corroboration acceptance',
    async () => {
      enableBothActions()

      let rejectCancellation!: (reason: unknown) => void

      const cancellationResponse = new Promise<unknown>(
        (_resolve, reject) => {
          rejectCancellation = reject
        },
      )

      mocks.cancel.mockReturnValueOnce(cancellationResponse)

      const view = render(page())

      // Allow the confirmation dialog to render before
      // settling the asynchronous cancellation request.
      confirmAction('cancel')

      expectBlocked()

      expect(mocks.cancel).toHaveBeenCalledTimes(1)
      expect(mocks.cancel).toHaveBeenCalledWith(
        REQUEST_ID,
        expect.any(AbortSignal),
      )

      await act(async () => {
        rejectCancellation(
          new TypeError('Failed to fetch'),
        )
      })

      // An uncertain cancellation must remain protected.
      expectBlocked()

      // Acceptance of a different action cannot establish
      // that the uncertain cancellation has been resolved.
      publishEarlyAcceptance()

      view.rerender(page())

      expectBlocked()

      expect(mocks.cancel).toHaveBeenCalledTimes(1)
      expect(mocks.early).not.toHaveBeenCalled()
    },
  )

  it(
    'does not infer cancellation permission after successful early reconciliation',
    async () => {
      enableBothActions()

      const response = deferredEarlyResponse()

      const view = render(page())

      confirmAction('corroborate')

      await act(async () => {
        response.resolve({
          requestId: REQUEST_ID,
          earlyCorroborationRequestedAt: ACCEPTED_AT,
        })
      })

      publishEarlyAcceptance({
        canCancel: false,
      })

      view.rerender(page())

      expectBlocked()

      expect(mocks.cancel).not.toHaveBeenCalled()

      // A later explicit backend permission is required.
      publishEarlyAcceptance({
        canCancel: true,
      })

      view.rerender(page())

      expectCancellationAvailable()
    },
  )
})

describe('Final request action recovery security', () => {
  const CANCELLED_AT = '2026-12-09T10:00:02Z'
  const UPDATED_TIME = '2026-12-09T10:00:05Z'

  function enableActions() {
    waiting = {
      ...waiting,
      canCancel: true,
      canRequestEarlyCorroboration: true,
    }
  }

  function expectBothBlocked() {
    expect(cancelButton()).toBeNull()
    expect(earlyButton()).toBeNull()
  }

  function publishStatus(
    queryStartedAtMs?: number,
    terminal = false,
  ) {
    clock = createServerClockSnapshot(UPDATED_TIME)

    const currentDetails = terminal
      ? {
          ...details,
          request: {
            ...details.request,
            status: 'cancelled' as const,
          },
          challenge: {
            ...details.challenge,
            state: 'cancelled' as const,
          },
        }
      : details

    mocks.details.mockImplementation(() => ({
      state: {
        status: 'success',
        data: {
          details: currentDetails,
          waitingStatus: waiting,
          clock,
          ...(queryStartedAtMs !== undefined
            ? { queryStartedAtMs }
            : {}),
        },
      },
      refresh: mocks.refresh,
    }))
  }

  function deferredAction(
    action: 'cancel' | 'corroborate',
  ) {
    let resolve!: (value: unknown) => void
    let reject!: (reason: unknown) => void

    const promise = new Promise<unknown>(
      (resolvePromise, rejectPromise) => {
        resolve = resolvePromise
        reject = rejectPromise
      },
    )

    const service =
      action === 'cancel'
        ? mocks.cancel
        : mocks.early

    service.mockReturnValueOnce(promise)

    return { resolve, reject, service }
  }

  async function establishRefusal(
    action: 'cancel' | 'corroborate',
  ) {
    enableActions()

    const response = deferredAction(action)
    const view = render(page())

    confirmAction(action)

    expectBothBlocked()

    const { ApiError } = await import(
      '../../src/services/apiClient'
    )

    const refusalTime = performance.now()

    const now = vi.spyOn(performance, 'now')
      .mockReturnValue(refusalTime)

    try {
      await act(async () => {
        response.reject(
          new ApiError({
            status: 409,
            code: 'LIFECYCLE_CONFLICT',
            message: 'The requested action was refused.',
          }),
        )
      })
    } finally {
      now.mockRestore()
    }

    expectBothBlocked()

    expect(
      screen.getByText(
        /The backend refused this action/,
      ),
    ).toBeTruthy()

    expect(mocks.refresh).toHaveBeenCalled()
    expect(response.service).toHaveBeenCalledTimes(1)

    return {
      view,
      refusalTime,
      service: response.service,
    }
  }

  function publishFreshStatus() {
    publishStatus(performance.now())
  }

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'recovers from definitive %s refusal after fresh status',
    async (action) => {
      const { view, service } =
        await establishRefusal(action)

      publishFreshStatus()
      view.rerender(page())

      expect(cancelButton()).not.toBeNull()
      expect(earlyButton()).not.toBeNull()

      expect(service).toHaveBeenCalledTimes(1)

      expect(
        screen.queryByText(
          /The backend refused this action/,
        ),
      ).toBeNull()
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'blocks a pre-refusal query for %s',
    async (action) => {
      const { view, refusalTime, service } =
        await establishRefusal(action)

      publishStatus(refusalTime - 1)
      view.rerender(page())

      expectBothBlocked()
      expect(service).toHaveBeenCalledTimes(1)

      publishFreshStatus()
      view.rerender(page())

      expect(cancelButton()).not.toBeNull()
      expect(earlyButton()).not.toBeNull()
      expect(service).toHaveBeenCalledTimes(1)
    },
  )

  it.each([
    'cancel',
    'corroborate',
  ] as const)(
    'rejects equal query and refusal timestamps for %s',
    async (action) => {
      const { view, refusalTime, service } =
        await establishRefusal(action)

      publishStatus(refusalTime)
      view.rerender(page())

      expectBothBlocked()
      expect(service).toHaveBeenCalledTimes(1)
    },
  )

  it.each([
    undefined,
    Number.NaN,
    Number.POSITIVE_INFINITY,
  ])(
    'fails closed with missing or invalid freshness metadata: %s',
    async (queryStartedAtMs) => {
      const { view, service } =
        await establishRefusal('cancel')

      publishStatus(queryStartedAtMs)
      view.rerender(page())

      expectBothBlocked()
      expect(service).toHaveBeenCalledTimes(1)
    },
  )

  it(
    'rejects query start after clock observation',
    async () => {
      const { view, service } =
        await establishRefusal('cancel')

      publishStatus(performance.now() + 60000)
      view.rerender(page())

      expectBothBlocked()
      expect(service).toHaveBeenCalledTimes(1)
    },
  )

  it(
    'preserves refusal protection across component remount',
    async () => {
      const { view, refusalTime, service } =
        await establishRefusal('cancel')

      view.unmount()

      publishStatus(refusalTime - 1)

      const remounted = render(page())

      expectBothBlocked()

      publishFreshStatus()
      remounted.rerender(page())

      expect(cancelButton()).not.toBeNull()
      expect(earlyButton()).not.toBeNull()
      expect(service).toHaveBeenCalledTimes(1)
    },
  )

  it(
    'does not infer permission after definitive refusal recovery',
    async () => {
      const { view, service } =
        await establishRefusal('cancel')

      waiting = {
        ...waiting,
        canCancel: false,
        canRequestEarlyCorroboration: true,
      }

      publishFreshStatus()
      view.rerender(page())

      expect(cancelButton()).toBeNull()
      expect(earlyButton()).not.toBeNull()
      expect(service).toHaveBeenCalledTimes(1)
    },
  )

  it(
    'does not reconcile a refusal using a foreign request',
    async () => {
      const { view, service } =
        await establishRefusal('cancel')

      waiting = {
        ...waiting,
        requestId: 'foreign-request',
      }

      publishFreshStatus()
      view.rerender(page())

      expectBothBlocked()

      waiting = {
        ...waiting,
        requestId: REQUEST_ID,
      }

      publishFreshStatus()
      view.rerender(page())

      expect(cancelButton()).not.toBeNull()
      expect(earlyButton()).not.toBeNull()
      expect(service).toHaveBeenCalledTimes(1)
    },
  )

  it(
    'does not reconcile a refusal using another policy version',
    async () => {
      const { view, service } =
        await establishRefusal('cancel')

      waiting = {
        ...waiting,
        policyVersion: details.request.policyVersion + 1,
      }

      publishFreshStatus()
      view.rerender(page())

      expectBothBlocked()

      waiting = {
        ...waiting,
        policyVersion: details.request.policyVersion,
      }

      publishFreshStatus()
      view.rerender(page())

      expect(cancelButton()).not.toBeNull()
      expect(earlyButton()).not.toBeNull()
      expect(service).toHaveBeenCalledTimes(1)
    },
  )

  it(
    'does not release an uncertain cancellation using fresh pending status',
    async () => {
      enableActions()

      const response = deferredAction('cancel')
      const view = render(page())

      confirmAction('cancel')

      await act(async () => {
        response.reject(
          new TypeError('Failed to fetch'),
        )
      })

      publishFreshStatus()
      view.rerender(page())

      expectBothBlocked()
      expect(mocks.cancel).toHaveBeenCalledTimes(1)
      expect(mocks.early).not.toHaveBeenCalled()
    },
  )

  it.each([
    'success',
    'uncertain',
    'refused',
  ] as const)(
    'reconciles terminal cancellation after %s without exposing receipt actions',
    async (settlement) => {
      enableActions()

      const response = deferredAction('cancel')
      const view = render(page())

      confirmAction('cancel')

      expectBothBlocked()

      const { ApiError } = await import(
        '../../src/services/apiClient'
      )

      await act(async () => {
        if (settlement === 'success') {
          response.resolve({
            requestId: REQUEST_ID,
            cancelledAt: CANCELLED_AT,
            cancelledBy: details.request.requesterId,
            cancellationPolicyDecisionId: 'policy-decision-test',
          })
        } else if (settlement === 'uncertain') {
          response.reject(
            new TypeError('Failed to fetch'),
          )
        } else {
          response.reject(
            new ApiError({
              status: 409,
              code: 'LIFECYCLE_CONFLICT',
              message: 'Cancellation refused.',
            }),
          )
        }
      })

      waiting = {
        ...waiting,
        requestStatus: 'cancelled',
        challengeState: 'cancelled',
        serverTime: UPDATED_TIME,
        corroborationAvailable: false,
        outcome: null,
        reasonCode: 'REQUEST_CANCELLED',
        isFinal: true,
        canCancel: false,
        canRequestEarlyCorroboration: false,
      }

      publishStatus(performance.now(), true)
      view.rerender(page())

      expectBothBlocked()

      expect(
        screen.getByText(
          /No verification receipt will be issued/,
        ),
      ).toBeTruthy()

      expect(
        screen.queryByRole('button', {
          name: 'View Receipt',
        }),
      ).toBeNull()

      expect(
        screen.queryByRole('button', {
          name: 'View Verification Record',
        }),
      ).toBeNull()

      expect(
        screen.queryByText(
          /Action accepted by the backend/,
        ),
      ).toBeNull()

      expect(
        screen.queryByText(
          /Action acceptance could not be confirmed/,
        ),
      ).toBeNull()

      expect(
        screen.queryByText(
          /The backend refused this action/,
        ),
      ).toBeNull()

      expect(
        screen.queryByText(
          /A previous submission is awaiting reconciliation/,
        ),
      ).toBeNull()

      expect(mocks.cancel).toHaveBeenCalledTimes(1)
      expect(mocks.early).not.toHaveBeenCalled()
    },
  )
})
