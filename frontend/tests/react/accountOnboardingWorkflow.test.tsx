import { MemoryRouter } from 'react-router'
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
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'

import {
  AccountPreview,
} from '../../src/components/foundation/AccountPreview'

const originalShowModal =
  Object.getOwnPropertyDescriptor(
    HTMLDialogElement.prototype,
    'showModal',
  )

const originalClose =
  Object.getOwnPropertyDescriptor(
    HTMLDialogElement.prototype,
    'close',
  )

beforeAll(() => {
  if (
    typeof HTMLDialogElement.prototype.showModal !==
    'function'
  ) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'showModal',
      {
        configurable: true,
        writable: true,
        value: function (
          this: HTMLDialogElement,
        ) {
          this.setAttribute('open', '')
        },
      },
    )
  }

  if (
    typeof HTMLDialogElement.prototype.close !==
    'function'
  ) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'close',
      {
        configurable: true,
        writable: true,
        value: function (
          this: HTMLDialogElement,
        ) {
          if (this.open) {
            this.removeAttribute('open')
            this.dispatchEvent(
              new Event('close'),
            )
          }
        },
      },
    )
  }
})

beforeEach(() => {
  vi.spyOn(window, 'scrollTo')
    .mockImplementation(() => {})
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

afterAll(() => {
  if (originalShowModal) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'showModal',
      originalShowModal,
    )
  } else {
    Reflect.deleteProperty(
      HTMLDialogElement.prototype,
      'showModal',
    )
  }

  if (originalClose) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'close',
      originalClose,
    )
  } else {
    Reflect.deleteProperty(
      HTMLDialogElement.prototype,
      'close',
    )
  }
})


async function openFrame(name: string) {
  fireEvent.click(
    screen.getByRole('button', { name }),
  )
}

function enterField(
  label: string | RegExp,
  value: string,
) {
  fireEvent.change(
    screen.getByLabelText(label),
    {
      target: { value },
    },
  )
}

describe('Account onboarding workflow', () => {
  it('renders the account registration form', () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    expect(
      screen.getByRole('heading', {
        name: 'Create your account',
      }),
    ).toBeTruthy()

    expect(
      screen.getByLabelText('Full name'),
    ).toBeTruthy()

    expect(
      screen.getByLabelText('Email address'),
    ).toBeTruthy()

    expect(
      screen.getByLabelText(/^Password$/),
    ).toBeTruthy()

    expect(
      screen.getByLabelText('Confirm password'),
    ).toBeTruthy()
  })

  it('creates a fictional account and continues to login', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    enterField('Full name', 'Preview User')

    enterField(
      'Email address',
      'preview@example.com',
    )

    enterField(
      /^Password$/,
      'PreviewPassword123!',
    )

    enterField(
      'Confirm password',
      'PreviewPassword123!',
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Create Account',
      }),
    )

    const dialog =
      await screen.findByRole('dialog')

    expect(
      within(dialog).getByRole('heading', {
        name: 'Account Created Successfully',
      }),
    ).toBeTruthy()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Continue to Log In',
      }),
    )

    await screen.findByRole('heading', {
      name: 'Welcome back',
    })
  })

  it('renders login and supports returning to signup', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('03 - Log In')

    expect(
      screen.getByRole('heading', {
        name: 'Welcome back',
      }),
    ).toBeTruthy()

    const signupLink = screen.getByText(
      'Sign Up',
      { exact: true },
    )

    fireEvent.click(signupLink)

    await screen.findByRole('heading', {
      name: 'Create your account',
    })
  })

  it('keeps demonstration login separate', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('03 - Log In')

    fireEvent.click(
      screen.getByText(
        'Open Demo Login',
        { exact: true },
      ),
    )

    await screen.findByText(
      'Demo Login remains available in the original application.',
    )
  })

  it('registers a fictional device and continues to circle choice', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('04 - Register Device')

    enterField(
      'Device name',
      'Preview laptop',
    )

    enterField(
      'Device type',
      'laptop',
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Register Device',
      }),
    )

    const dialog =
      await screen.findByRole('dialog')

    expect(
      within(dialog).getByRole('heading', {
        name: 'Device Registration Success',
      }),
    ).toBeTruthy()

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Continue to Trusted Circle',
      }),
    )

    await screen.findByRole('heading', {
      name: 'Set up your trusted circle',
    })
  })

  it('supports both circle onboarding choices', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('05A - Circle Choice')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Create Circle',
      }),
    )

    await screen.findByRole('heading', {
      name: 'Create a Trusted Circle',
    })

    fireEvent.click(
      screen.getByText(
        'Back',
        { exact: true },
      ),
    )

    await screen.findByRole('heading', {
      name: 'Set up your trusted circle',
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Join Circle',
      }),
    )

    await screen.findByRole('heading', {
      name: 'Join a Trusted Circle',
    })
  })

  it('rejects an empty circle name', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('05 - Create Circle')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Create Circle',
      }),
    )

    await screen.findByText(
      'Enter a circle name of 1 to 100 characters.',
    )

    expect(
      screen.getByRole('heading', {
        name: 'Create a Trusted Circle',
      }),
    ).toBeTruthy()
  })

  it('creates a fictional circle and opens invitations', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('05 - Create Circle')

    enterField(
      'Circle name',
      'Preview Family Circle',
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Create Circle',
      }),
    )

    await screen.findByRole('heading', {
      name: 'Invite Members',
    })

    expect(
      screen.getByText(
        'Preview Family Circle',
        { exact: true },
      ),
    ).toBeTruthy()
  })

  it('rejects an invalid invitation code', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('05B - Join Circle')

    enterField(
      'Invitation code',
      'invalid',
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Validate & Request to Join',
      }),
    )

    await screen.findByText(
      'Enter a valid circle invitation code.',
    )
  })

  it('submits a valid fictional invitation without granting verification access', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('05B - Join Circle')

    enterField(
      'Invitation code',
      'A'.repeat(43),
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Validate & Request to Join',
      }),
    )

    await screen.findByRole('heading', {
      name: 'Onboarding Status',
    })

    expect(
      screen.getByText(
        /Verification access has not been granted/,
      ),
    ).toBeTruthy()

    expect(
      screen.getByRole('button', {
        name: 'Continue to Dashboard',
      }),
    ).toBeDisabled()
  })

  it('generates and displays a fictional invitation', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('06 - Invite Members')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Generate Invitation Code',
      }),
    )

    await screen.findByText(
      'Invitation generated successfully.',
    )

    const code =
      screen.getByLabelText('Invitation code')

    expect(code).toBeInstanceOf(
      HTMLInputElement,
    )

    expect(
      (code as HTMLInputElement).value,
    ).toBe('A'.repeat(43))

    expect(
      screen.getByRole('button', {
        name: 'Copy Invitation Code',
      }),
    ).toBeTruthy()

    await waitFor(() => {
      expect(
        screen.queryByRole('button', {
          name: 'Generate Invitation Code',
        }),
      ).toBeNull()
    })
  })

  it('allows continuing without creating an invitation', async () => {
    render(<MemoryRouter><AccountPreview /></MemoryRouter>)

    await openFrame('06 - Invite Members')

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Invite Members Later',
      }),
    )

    await screen.findByRole('heading', {
      name: 'Onboarding Status',
    })

    expect(
      screen.queryByLabelText(
        'Invitation code',
      ),
    ).toBeNull()
  })
})
