/**
 * DeepProof - Verification Rules Tests
 *
 * Covers read-only policy presentation,
 * navigation, reference information and
 * verification-specific privacy explanations.
 */

import {
  render,
  screen,
} from '@testing-library/react'

import { MemoryRouter } from 'react-router'

import {
  describe,
  expect,
  it,
} from 'vitest'

import {
  CircleRulesPage,
} from '../../src/pages/CircleRulesPage'

// 1. Render helper

function renderPage() {
  return render(
    <MemoryRouter
      initialEntries={['/circle/rules']}
    >
      <CircleRulesPage />
    </MemoryRouter>,
  )
}

// 2. Read-only presentation tests

describe('CircleRulesPage', () => {
  it('displays the circle management heading', () => {
    renderPage()

    expect(
      screen.getByRole('heading', {
        name: 'Circle Management',
      }),
    ).toBeInTheDocument()
  })

  it('displays the verification rules heading', () => {
    renderPage()

    expect(
      screen.getByRole('heading', {
        name: 'Verification Rules',
      }),
    ).toBeInTheDocument()
  })

  it('provides circle management navigation', () => {
    renderPage()

    expect(
      screen.getByRole('link', {
        name: 'Members',
      }),
    ).toHaveAttribute(
      'href',
      '/circle/members',
    )

    expect(
      screen.getByRole('link', {
        name: 'Devices',
      }),
    ).toHaveAttribute(
      'href',
      '/circle/devices',
    )

    expect(
      screen.getByRole('link', {
        name: 'Verification Rules',
      }),
    ).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('displays the verification policy notice', () => {
    renderPage()

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent(
      'About these verification rules',
    )
  })

  it('does not present reference rules as live policy', () => {
    renderPage()

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent(
      "Your circle's own settings are currently unavailable.",
    )

    expect(
      screen.getByRole('status'),
    ).toHaveTextContent(
      'The rules below show how verification normally works in DeepProof.',
    )
  })

  it('displays direct authorisation rules', () => {
    renderPage()

    expect(
      screen.getByRole('heading', {
        name: 'Direct Authorisation Rules',
      }),
    ).toBeInTheDocument()
  })

  it('displays the implemented timing rules', () => {
    renderPage()

    expect(
      screen.getByText('5 minutes'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('10 minutes'),
    ).toBeInTheDocument()
  })

  it('does not expose editable policy fields', () => {
    renderPage()

    expect(
      screen.queryByRole('textbox'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: /save/i,
      }),
    ).not.toBeInTheDocument()
  })

  it('explains Midnight privacy', () => {
    renderPage()

    expect(
      screen.getByRole('heading', {
        name: 'Privacy During Verification',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByText(
        /without revealing private credential information/i,
      ),
    ).toBeInTheDocument()
  })

  it('distinguishes credential verification from direct authorisation', () => {
    renderPage()

    expect(
      screen.getByText(
        /These checks support verification but do not replace approval from the expected sender/i,
      ),
    ).toBeInTheDocument()
  })
})