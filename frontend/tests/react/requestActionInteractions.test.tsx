import {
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
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  RequestActions,
} from '../../src/components/requests/RequestActions'







const REQUEST_ID =
  'req_12345678-1234-4234-8234-123456789abc'

const EXPIRES_AT = '2026-12-09T10:10:00Z'

// Native HTML dialog methods are unavailable in some
// DOM test environments. Preserve actual dialog state
// without replacing the production Dialog component.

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

function installDialogCompatibility() {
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
      value: function (
        this: HTMLDialogElement,
        returnValue?: string,
      ) {
        if (!this.hasAttribute('open')) {
          return
        }

        if (returnValue !== undefined) {
          this.returnValue = returnValue
        }

        this.removeAttribute('open')
      },
    })

    installedClose = true
  }
}

beforeAll(() => {
  installDialogCompatibility()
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

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

function actionProps(
  canCancel: boolean,
  canRequestCorroboration: boolean,
) {
  return {
    requestId: REQUEST_ID,
    expiresAt: EXPIRES_AT,
    canCancel,
    canRequestCorroboration,
    onAction: vi.fn(),
  }
}

function openCancel() {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Cancel Request',
    }),
  )
}

function openEarly() {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Sender Unavailable',
    }),
  )
}

function confirmCancel() {
  fireEvent.click(
    within(screen.getByRole('dialog'))
      .getByRole('button', {
        name: 'Cancel Request',
      }),
  )
}

function confirmEarly() {
  fireEvent.click(
    within(screen.getByRole('dialog'))
      .getByRole('button', {
        name: 'Request Corroboration',
      }),
  )
}

describe('Request action permission interactions', () => {
  it.each([
    [false, false],
    [true, false],
    [false, true],
    [true, true],
  ])(
    'renders independent permissions: cancel=%s early=%s',
    (cancel, early) => {
      const props = actionProps(cancel, early)

      render(<RequestActions {...props} />)

      expect(
        Boolean(screen.queryByRole('button', {
          name: 'Cancel Request',
        })),
      ).toBe(cancel)

      expect(
        Boolean(screen.queryByRole('button', {
          name: 'Sender Unavailable',
        })),
      ).toBe(early)

      expect(props.onAction).not.toHaveBeenCalled()
    },
  )

  it('does not cancel merely by opening the dialog', () => {
    const props = actionProps(true, false)

    render(<RequestActions {...props} />)

    openCancel()

    expect(screen.getByRole('dialog')).toBeTruthy()

    expect(props.onAction).not.toHaveBeenCalled()
  })

  it('does not request corroboration merely by opening the dialog', () => {
    const props = actionProps(false, true)

    render(<RequestActions {...props} />)

    openEarly()

    expect(screen.getByRole('dialog')).toBeTruthy()

    expect(props.onAction).not.toHaveBeenCalled()
  })

  it('submits only cancellation after confirmation', () => {
    const props = actionProps(true, true)

    render(<RequestActions {...props} />)

    openCancel()
    confirmCancel()

    expect(props.onAction).toHaveBeenCalledTimes(1)

    expect(props.onAction).toHaveBeenCalledWith('cancel')

    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('submits only early corroboration after confirmation', () => {
    const props = actionProps(true, true)

    render(<RequestActions {...props} />)

    openEarly()
    confirmEarly()

    expect(props.onAction).toHaveBeenCalledTimes(1)

    expect(props.onAction).toHaveBeenCalledWith('corroborate')

    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('does not submit when cancellation is dismissed', () => {
    const props = actionProps(true, false)

    render(<RequestActions {...props} />)

    openCancel()

    fireEvent.click(
      within(screen.getByRole('dialog'))
        .getByRole('button', {
          name: 'Keep Request',
        }),
    )

    expect(props.onAction).not.toHaveBeenCalled()

    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('does not submit when early corroboration is dismissed', () => {
    const props = actionProps(false, true)

    render(<RequestActions {...props} />)

    openEarly()

    fireEvent.click(
      within(screen.getByRole('dialog'))
        .getByRole('button', {
          name: 'Cancel',
        }),
    )

    expect(props.onAction).not.toHaveBeenCalled()

    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('blocks cancellation if permission is withdrawn while the dialog is open', () => {
    const props = actionProps(true, true)

    const { rerender } = render(
      <RequestActions {...props} />,
    )

    openCancel()

    rerender(
      <RequestActions
        {...props}
        canCancel={false}
      />,
    )

    confirmCancel()

    expect(props.onAction).not.toHaveBeenCalled()

    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('blocks early corroboration if permission is withdrawn while the dialog is open', () => {
    const props = actionProps(true, true)

    const { rerender } = render(
      <RequestActions {...props} />,
    )

    openEarly()

    rerender(
      <RequestActions
        {...props}
        canRequestCorroboration={false}
      />,
    )

    confirmEarly()

    expect(props.onAction).not.toHaveBeenCalled()

    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('does not substitute early permission for withdrawn cancellation permission', () => {
    const props = actionProps(true, false)

    const { rerender } = render(
      <RequestActions {...props} />,
    )

    openCancel()

    rerender(
      <RequestActions
        {...props}
        canCancel={false}
        canRequestCorroboration={true}
      />,
    )

    confirmCancel()

    expect(props.onAction).not.toHaveBeenCalled()
  })

  it('does not substitute cancellation permission for withdrawn early permission', () => {
    const props = actionProps(false, true)

    const { rerender } = render(
      <RequestActions {...props} />,
    )

    openEarly()

    rerender(
      <RequestActions
        {...props}
        canCancel={true}
        canRequestCorroboration={false}
      />,
    )

    confirmEarly()

    expect(props.onAction).not.toHaveBeenCalled()
  })
})