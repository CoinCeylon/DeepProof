/**
 * DeepProof - Homepage Regression Tests
 *
 * Covers public navigation, original Homepage
 * content, expandable technical information
 * and shared footer dialogs.
 */

import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'

import { MemoryRouter } from 'react-router'

import { HomePage } from '../../src/pages/HomePage'

// 1. Render helper

function setup() {
  return render(
    <MemoryRouter>
      <HomePage />
    </MemoryRouter>,
  )
}

// 2. Homepage regression tests

describe('DeepProof homepage', () => {
  beforeEach(() => {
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
            this: HTMLDialogElement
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
            this: HTMLDialogElement
          ) {
            this.removeAttribute('open')
          },
        },
      )
    }

    vi.spyOn(
      HTMLDialogElement.prototype,
      'showModal',
    ).mockImplementation(function (
      this: HTMLDialogElement
    ) {
      this.setAttribute('open', '')
    })

    vi.spyOn(
      HTMLDialogElement.prototype,
      'close',
    ).mockImplementation(function (
      this: HTMLDialogElement
    ) {
      this.removeAttribute('open')
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  // 3. Original Homepage content

  it('displays the public homepage heading', () => {
    setup()

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: /Verify Requests Before You Act/i,
      }),
    ).toBeInTheDocument()
  })

  it('displays the illustrative verification flow', () => {
    setup()

    expect(
      screen.getByText('Sensitive request', {
        exact: true,
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByText(
        'Trusted contact + device',
      ),
    ).toBeInTheDocument()

    expect(
      screen.getByText('Verifiable result', {
        exact: true,
      }),
    ).toBeInTheDocument()
  })

  it('does not display invented request details', () => {
    setup()

    expect(
      screen.queryByText(
        /DP-2048|Expires in 10 minutes/i,
      ),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText(
        /A clear result. Bound to this request./i,
      ),
    ).not.toBeInTheDocument()
  })

  it('preserves the three simple verification steps', () => {
    setup()

    for (const name of [
      'Create a Request',
      'Get a Response',
      'Check the Result',
    ]) {
      expect(
        screen.getByRole('heading', {
          name,
        }),
      ).toBeInTheDocument()
    }
  })

  it('preserves the Why DeepProof section', () => {
    setup()

    expect(
      screen.getByRole('heading', {
        name: 'Why DeepProof?',
      }),
    ).toBeInTheDocument()
  })

  it('preserves all four feature cards', () => {
    setup()

    for (const name of [
      'Impersonation Protection',
      'Trusted Device Responses',
      'Verifiable Receipts',
      'Privacy-Aware Verification',
    ]) {
      expect(
        screen.getByRole('heading', {
          name,
        }),
      ).toBeInTheDocument()
    }
  })

  it('preserves the final call to action', () => {
    setup()

    expect(
      screen.getByRole('heading', {
        level: 2,
        name: 'Verify Before You Act',
      }),
    ).toBeInTheDocument()
  })

  it('explains the limitations of verification', () => {
    setup()

    expect(
      screen.getByText(
        /does not detect fake or altered media/i,
      ),
    ).toBeInTheDocument()
  })

  // 4. Individual technical details

  it('provides three technical details buttons', () => {
    setup()

    expect(
      screen.getAllByRole('button', {
        name: /^Technical details:/i,
      }),
    ).toHaveLength(3)
  })

  it('keeps technical explanations collapsed initially', () => {
    setup()

    const buttons =
      screen.getAllByRole('button', {
        name: /^Technical details:/i,
      })

    for (const button of buttons) {
      expect(button).toHaveAttribute(
        'aria-expanded',
        'false',
      )

      const detailsId =
        button.getAttribute('aria-controls')

      expect(detailsId).not.toBeNull()

      const details = document.getElementById(
        detailsId!,
      )

      expect(details).not.toBeNull()

      expect(details).toHaveAttribute('hidden')
    }
  })

  it('opens the selected technical explanation', () => {
    setup()

    const button = screen.getByRole('button', {
      name: 'Technical details: Create a Request',
    })

    fireEvent.click(button)

    expect(button).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    const details = document.getElementById(
      button.getAttribute('aria-controls')!,
    )

    expect(details).not.toHaveAttribute('hidden')

    expect(details).toBeVisible()

    expect(details).toHaveTextContent(
      'request hash',
    )
  })

  it('closes an expanded technical explanation', () => {
    setup()

    const button = screen.getByRole('button', {
      name: 'Technical details: Create a Request',
    })

    fireEvent.click(button)
    fireEvent.click(button)

    expect(button).toHaveAttribute(
      'aria-expanded',
      'false',
    )

    const details = document.getElementById(
      button.getAttribute('aria-controls')!,
    )

    expect(details).toHaveAttribute('hidden')
  })

  it('opens technical explanations independently', () => {
    setup()

    const createButton =
      screen.getByRole('button', {
        name: 'Technical details: Create a Request',
      })

    const responseButton =
      screen.getByRole('button', {
        name: 'Technical details: Get a Response',
      })

    const resultButton =
      screen.getByRole('button', {
        name: 'Technical details: Check the Result',
      })

    fireEvent.click(responseButton)

    expect(responseButton).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    expect(createButton).toHaveAttribute(
      'aria-expanded',
      'false',
    )

    expect(resultButton).toHaveAttribute(
      'aria-expanded',
      'false',
    )
  })

  it('allows more than one explanation to remain open', () => {
    setup()

    const createButton =
      screen.getByRole('button', {
        name: 'Technical details: Create a Request',
      })

    const responseButton =
      screen.getByRole('button', {
        name: 'Technical details: Get a Response',
      })

    fireEvent.click(createButton)
    fireEvent.click(responseButton)

    expect(createButton).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    expect(responseButton).toHaveAttribute(
      'aria-expanded',
      'true',
    )
  })

  it('preserves simple explanations when details are expanded', () => {
    setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Technical details: Create a Request',
      }),
    )

    expect(
      screen.getByText(
        'Enter the details of a sensitive request and select the expected sender.',
      ),
    ).toBeVisible()
  })

  it('explains verification of the original request', () => {
    setup()

    const button = screen.getByRole('button', {
      name: 'Technical details: Create a Request',
    })

    fireEvent.click(button)

    const details = document.getElementById(
      button.getAttribute('aria-controls')!,
    )

    expect(details).toHaveTextContent(
      'original request',
    )

    expect(details).toHaveTextContent(
      'request hash',
    )
  })

  it('explains protected signing and Midnight', () => {
    setup()

    const button = screen.getByRole('button', {
      name: 'Technical details: Get a Response',
    })

    fireEvent.click(button)

    const details = document.getElementById(
      button.getAttribute('aria-controls')!,
    )

    expect(details).toHaveTextContent(
      'protected device signing',
    )

    expect(details).toHaveTextContent(
      'Midnight',
    )
  })

  it('explains Cardano and the limits of corroboration', () => {
    setup()

    const button = screen.getByRole('button', {
      name: 'Technical details: Check the Result',
    })

    fireEvent.click(button)

    const details = document.getElementById(
      button.getAttribute('aria-controls')!,
    )

    expect(details).toHaveTextContent(
      'Cardano',
    )

    expect(details).toHaveTextContent(
      'Corroboration alone is not direct authorisation.',
    )
  })

  it('does not treat expiry or cancellation as successful verification', () => {
    setup()

    const button = screen.getByRole('button', {
      name: 'Technical details: Check the Result',
    })

    fireEvent.click(button)

    const details = document.getElementById(
      button.getAttribute('aria-controls')!,
    )

    expect(details).toHaveTextContent(
      'Missing responses, expiry and cancellation do not establish successful verification.',
    )
  })

  // 5. Shared footer and information dialogs

  it('renders the shared footer', () => {
    setup()

    const footer =
      screen.getByRole('contentinfo')

    expect(footer).toHaveTextContent(
      'Trust beyond appearances.',
    )

    expect(footer).toHaveTextContent(
      'All rights reserved.',
    )
  })

  it('opens the privacy dialog', () => {
    setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Privacy',
      }),
    )

    const dialog = screen.getByRole('dialog', {
      name: 'Privacy',
    })

    expect(dialog).toHaveAttribute('open')

    expect(
      within(dialog).getByText(
        'Account and request information',
      ),
    ).toBeInTheDocument()
  })

  it('opens the terms dialog', () => {
    setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Terms',
      }),
    )

    const dialog = screen.getByRole('dialog', {
      name: 'Terms of Use',
    })

    expect(dialog).toHaveAttribute('open')

    expect(
      within(dialog).getByText(
        'Purpose of DeepProof',
      ),
    ).toBeInTheDocument()
  })

  it('does not display a redundant close action', () => {
    setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Privacy',
      }),
    )

    const dialog = screen.getByRole('dialog', {
      name: 'Privacy',
    })

    expect(
      within(dialog).queryByRole('button', {
        name: /^Close$/,
      }),
    ).not.toBeInTheDocument()

    expect(
      within(dialog).getByRole('button', {
        name: 'Close dialog',
      }),
    ).toBeInTheDocument()
  })

  it('closes the dialog using the close icon', () => {
    setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Terms',
      }),
    )

    const dialog = screen.getByRole('dialog', {
      name: 'Terms of Use',
    })

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: 'Close dialog',
      }),
    )

    expect(dialog).not.toHaveAttribute('open')
  })

  it('closes the dialog on a native cancel event', () => {
    setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Privacy',
      }),
    )

    const dialog = screen.getByRole('dialog', {
      name: 'Privacy',
    })

    fireEvent(
      dialog,
      new Event('cancel', {
        cancelable: true,
      }),
    )

    expect(dialog).not.toHaveAttribute('open')
  })

  it('does not display a contact navigation link', () => {
    setup()

    const footer = screen.getByRole('navigation', {
      name: 'Footer navigation',
    })

    expect(
      within(footer).queryByRole('link', {
        name: /contact/i,
      }),
    ).not.toBeInTheDocument()

    expect(
      within(footer).queryByRole('button', {
        name: /contact/i,
      }),
    ).not.toBeInTheDocument()
  })

  it('displays three numbered privacy sections', () => {
    setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Privacy',
      }),
    )

    const dialog = screen.getByRole('dialog', {
      name: 'Privacy',
    })

    expect(
      dialog.querySelectorAll(
        '.home-legal-sections > li',
      ),
    ).toHaveLength(3)
  })

  it('displays three numbered terms sections', () => {
    setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Terms',
      }),
    )

    const dialog = screen.getByRole('dialog', {
      name: 'Terms of Use',
    })

    expect(
      dialog.querySelectorAll(
        '.home-legal-sections > li',
      ),
    ).toHaveLength(3)
  })

  // 6. Approved navigation

  it('directs all Get Started links to signup', () => {
    setup()

    const links = screen.getAllByRole('link', {
      name: /Get Started/i,
    })

    expect(links).toHaveLength(3)

    for (const link of links) {
      expect(link).toHaveAttribute(
        'href',
        '/signup',
      )
    }
  })

  it('directs Log in to the login route', () => {
    setup()

    expect(
      screen.getByRole('link', {
        name: /^Log in$/i,
      }),
    ).toHaveAttribute(
      'href',
      '/login',
    )
  })

  it('provides working How It Works section links', () => {
    setup()

    const links = screen.getAllByRole('link', {
      name: /^How It Works$/i,
    })

    expect(links).toHaveLength(2)

    for (const link of links) {
      expect(link).toHaveAttribute(
        'href',
        '#how-it-works',
      )
    }

    expect(
      document.getElementById('how-it-works'),
    ).not.toBeNull()
  })
})