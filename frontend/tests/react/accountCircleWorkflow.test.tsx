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
  AccountCirclePreview,
} from '../../src/components/foundation/AccountCirclePreview'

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

async function openPreview() {
  render(<AccountCirclePreview />)

  await screen.findByRole(
    'heading',
    { name: 'Circle members' },
  )
}

async function openDevices() {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Devices',
    }),
  )

  await screen.findByRole(
    'heading',
    { name: 'Registered devices' },
  )
}

async function confirmDecision() {
  const dialog =
    await screen.findByRole('dialog')

  fireEvent.click(
    within(dialog).getByRole(
      'button',
      { name: 'Confirm Decision' },
    ),
  )
}

async function selectOrdinaryMember() {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Ordinary Member',
    }),
  )

  await screen.findByRole(
    'heading',
    { name: 'Circle members' },
  )
}

function reportButton(
  deviceName: string,
): HTMLElement {
  const card = screen
    .getByText(deviceName, { exact: true })
    .closest('.account-device-card')

  if (!(card instanceof HTMLElement)) {
    throw new Error(
      `Device card not found: ${deviceName}`,
    )
  }

  return within(card).getByRole(
    'button',
    { name: 'Report Compromised' },
  )
}

describe('Account circle membership workflow', () => {
  it('displays existing members and pending applications', async () => {
    await openPreview()

    expect(
      screen.getByText('Alex', { exact: true }),
    ).toBeTruthy()

    expect(
      screen.getByText('Dilini', { exact: true }),
    ).toBeTruthy()

    expect(
      screen.getByText('Kamal', { exact: true }),
    ).toBeTruthy()

    expect(
      screen.getByRole('button', {
        name: 'Invite Members',
      }),
    ).toBeTruthy()
  })

  it('cancels membership approval without removing the application', async () => {
    await openPreview()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Approve',
      }),
    )

    const dialog =
      await screen.findByRole('dialog')

    fireEvent.click(
      within(dialog).getByRole(
        'button',
        { name: 'Cancel' },
      ),
    )

    await waitFor(() => {
      expect(
        screen.queryByRole('dialog'),
      ).toBeNull()
    })

    expect(
      screen.getByRole('button', {
        name: 'Approve',
      }),
    ).toBeTruthy()
  })

  it('adds an approved member and clears the pending application', async () => {
    await openPreview()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Approve',
      }),
    )

    await confirmDecision()

    await screen.findByText(
      'No pending membership applications.',
    )

    const member = screen
      .getByText('Kamal', { exact: true })
      .closest('.account-member-row')

    expect(member).not.toBeNull()

    expect(
      member?.textContent,
    ).toContain('Active')
  })

  it('rejects an application without adding a member', async () => {
    await openPreview()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Reject',
      }),
    )

    await confirmDecision()

    await screen.findByText(
      'No pending membership applications.',
    )

    expect(
      screen.queryByText(
        'Kamal',
        { exact: true },
      ),
    ).toBeNull()
  })

  it('hides administrator controls for an ordinary member', async () => {
    await openPreview()

    await selectOrdinaryMember()

    expect(
      screen.queryByRole('button', {
        name: 'Invite Members',
      }),
    ).toBeNull()

    expect(
      screen.queryByRole('heading', {
        name: 'Membership applications',
      }),
    ).toBeNull()
  })

  it('opens the existing invitation screen', async () => {
    await openPreview()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Invite Members',
      }),
    )

    expect(
      await screen.findByRole('button', {
        name: 'Generate Invitation Code',
      }),
    ).toBeTruthy()
  })
})

describe('Account circle device workflow', () => {
  it('displays all four registered devices', async () => {
    await openPreview()
    await openDevices()

    for (const name of [
      "Alex's phone",
      "Alex's laptop",
      "Dilini's phone",
      "Dilini's tablet",
    ]) {
      expect(
        screen.getAllByText(
          name,
          { exact: true },
        ).length,
      ).toBeGreaterThan(0)
    }
  })

  it('only exposes compromise reporting for owned devices', async () => {
    await openPreview()
    await openDevices()

    expect(
      screen.getAllByRole('button', {
        name: 'Report Compromised',
      }),
    ).toHaveLength(2)

    expect(
      reportButton("Alex's phone"),
    ).toBeTruthy()

    expect(
      reportButton("Alex's laptop"),
    ).toBeTruthy()
  })

  it('allows an ordinary member to report owned devices', async () => {
    await openPreview()

    await selectOrdinaryMember()
    await openDevices()

    expect(
      screen.getAllByRole('button', {
        name: 'Report Compromised',
      }),
    ).toHaveLength(2)

    expect(
      screen.queryByRole('heading', {
        name: 'Pending device approvals',
      }),
    ).toBeNull()
  })

  it('approves a pending device', async () => {
    await openPreview()
    await openDevices()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Approve Device',
      }),
    )

    await confirmDecision()

    await screen.findByText(
      'No pending device approvals.',
    )

    const tablet = screen
      .getByText(
        "Dilini's tablet",
        { exact: true },
      )
      .closest('.account-device-card')

    expect(
      tablet?.textContent,
    ).toContain('Trusted')
  })

  it('rejects a pending device', async () => {
    await openPreview()
    await openDevices()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Reject',
      }),
    )

    await confirmDecision()

    await screen.findByText(
      'No pending device approvals.',
    )

    const tablet = screen
      .getByText(
        "Dilini's tablet",
        { exact: true },
      )
      .closest('.account-device-card')

    expect(
      tablet?.textContent,
    ).toContain('Rejected')

    expect(
      tablet?.textContent,
    ).toContain('Suspended')
  })

  it('cancels a device compromise report', async () => {
    await openPreview()
    await openDevices()

    fireEvent.click(
      reportButton("Alex's laptop"),
    )

    const dialog =
      await screen.findByRole('dialog')

    fireEvent.click(
      within(dialog).getByRole(
        'button',
        { name: 'Cancel' },
      ),
    )

    await waitFor(() => {
      expect(
        screen.queryByRole('dialog'),
      ).toBeNull()
    })

    expect(
      reportButton("Alex's laptop"),
    ).toBeTruthy()
  })

  it('reports another owned device without ending the current session', async () => {
    await openPreview()
    await openDevices()

    fireEvent.click(
      reportButton("Alex's laptop"),
    )

    const confirmation =
      await screen.findByRole('dialog')

    fireEvent.click(
      within(confirmation).getByRole(
        'button',
        { name: 'Report Compromised' },
      ),
    )

    const result =
      await screen.findByRole(
        'dialog',
        { name: 'Device Reported' },
      )

    fireEvent.click(
      within(result).getByRole(
        'button',
        { name: 'Done' },
      ),
    )

    await waitFor(() => {
      const laptop = screen
        .getByText(
          "Alex's laptop",
          { exact: true },
        )
        .closest('.account-device-card')

      expect(
        laptop?.textContent,
      ).toContain('Compromised')

      expect(
        laptop?.textContent,
      ).toContain('Revoked')
    })

    expect(
      reportButton("Alex's phone"),
    ).toBeTruthy()

    expect(
      screen.getAllByRole('button', {
        name: 'Report Compromised',
      }),
    ).toHaveLength(1)
  })

  it('ends the session after reporting the current device', async () => {
    await openPreview()
    await openDevices()

    fireEvent.click(
      reportButton("Alex's phone"),
    )

    const confirmation =
      await screen.findByRole('dialog')

    fireEvent.click(
      within(confirmation).getByRole(
        'button',
        { name: 'Report Compromised' },
      ),
    )

    await screen.findByRole(
      'heading',
      { name: 'Device Reported' },
    )

    expect(
      screen.queryByRole('heading', {
        name: 'Registered devices',
      }),
    ).toBeNull()

    expect(
      screen.queryByRole('button', {
        name: 'Report Compromised',
      }),
    ).toBeNull()
  })

  it('restores fictional records when the preview is reset', async () => {
    await openPreview()
    await openDevices()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Approve Device',
      }),
    )

    await confirmDecision()

    await screen.findByText(
      'No pending device approvals.',
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Reset Preview',
      }),
    )

    await screen.findByRole(
      'heading',
      { name: 'Circle members' },
    )

    await openDevices()

    expect(
      screen.getByRole('button', {
        name: 'Approve Device',
      }),
    ).toBeTruthy()
  })
})
