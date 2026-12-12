import { describe, expect, it } from 'vitest'
import { render, screen, within } from '@testing-library/react'

import {
  VerificationPreviewNavigation,
} from '../../src/mocks/VerificationPreviewNavigation'

describe('Person 4 independent preview navigation', () => {
  it('provides an accessible navigation landmark', () => {
    render(<VerificationPreviewNavigation active="details" />)

    expect(
      screen.getByRole('navigation', {
        name: 'Independent preview navigation',
      }),
    ).toBeTruthy()
  })

  it.each([
    ['My Requests', './my-requests-preview.html'],
    ['Request Details', './request-details-preview.html'],
    ['Corroboration Inbox', './corroboration-preview.html'],
    ['Receipts', './receipt-preview.html'],
  ])('connects %s to the correct preview', (name, href) => {
    render(<VerificationPreviewNavigation active="details" />)

    expect(
      screen.getByRole('link', { name }).getAttribute('href'),
    ).toBe(href)
  })

  it.each([
    ['requests', 'My Requests'],
    ['details', 'Request Details'],
    ['inbox', 'Corroboration Inbox'],
    ['receipts', 'Receipts'],
  ] as const)(
    'marks only the active %s destination',
    (active, name) => {
      render(<VerificationPreviewNavigation active={active} />)

      const navigation = screen.getByRole('navigation', {
        name: 'Independent preview navigation',
      })

      const links = within(navigation).getAllByRole('link')

      expect(
        links.filter(
          (link) => link.getAttribute('aria-current') === 'page',
        ),
      ).toHaveLength(1)

      expect(
        within(navigation)
          .getByRole('link', { name })
          .getAttribute('aria-current'),
      ).toBe('page')
    },
  )

  it('explicitly discloses the independent preview scope', () => {
    render(<VerificationPreviewNavigation active="receipts" />)

    expect(
      screen.getByText('Development preview'),
    ).toBeTruthy()

    expect(
      screen.getByText(/Demo screens only/),
    ).toBeTruthy()
  })
})