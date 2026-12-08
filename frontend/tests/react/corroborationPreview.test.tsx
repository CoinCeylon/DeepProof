import {
  act,
  fireEvent,
  render,
  screen,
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
import { Preview } from '../../src/mocks/corroborationPreview'

function renderPreview() {
  return render(
    <MemoryRouter initialEntries={['/inbox']}>
      <Preview />
    </MemoryRouter>,
  )
}

function openReview() {
  fireEvent.click(
    screen.getByRole('button', { name: 'Review' }),
  )
}

function submitSupport() {
  fireEvent.click(
    screen.getByRole('button', { name: 'Supports Request' }),
  )

  fireEvent.click(
    screen.getByRole('button', { name: 'Submit Response' }),
  )
}

describe('Person 4 simulated corroboration workflow', () => {
  beforeEach(() => {
    vi.useFakeTimers()

    if (typeof HTMLDialogElement.prototype.showModal !== 'function') {
      Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
        configurable: true,
        writable: true,
        value: function (this: HTMLDialogElement) {
          this.setAttribute('open', '')
        },
      })
    }

    if (typeof HTMLDialogElement.prototype.close !== 'function') {
      Object.defineProperty(HTMLDialogElement.prototype, 'close', {
        configurable: true,
        writable: true,
        value: function (this: HTMLDialogElement) {
          this.removeAttribute('open')
        },
      })
    }

    vi.spyOn(
      HTMLDialogElement.prototype,
      'showModal',
    ).mockImplementation(function (this: HTMLDialogElement) {
      this.setAttribute('open', '')
    })

    vi.spyOn(
      HTMLDialogElement.prototype,
      'close',
    ).mockImplementation(function (this: HTMLDialogElement) {
      this.removeAttribute('open')
    })
  })

  afterEach(() => {
    vi.clearAllTimers()
    vi.useRealTimers()
  })

  it.each([
    ['accepted', 'Response Accepted'],
    ['rejected', 'Response Not Accepted'],
    ['uncertain', 'Submission Status Uncertain'],
  ])('completes the simulated %s workflow', (scenario, heading) => {
    renderPreview()

    fireEvent.change(
      screen.getByLabelText('Simulated result'),
      { target: { value: scenario } },
    )

    openReview()
    submitSupport()

    expect(
      screen.getByText('Processing Response'),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('button', { name: 'Reset Demo' }),
    ).toBeDisabled()

    expect(
      screen.getByRole('button', { name: 'Supports Request' }),
    ).toBeDisabled()

    act(() => {
      vi.advanceTimersByTime(900)
    })

    expect(screen.getByText(heading)).toBeInTheDocument()

    if (scenario === 'accepted') {
      expect(
        screen.getByText('Supporting response recorded.'),
      ).toBeInTheDocument()

      expect(
        screen.queryByRole('button', { name: 'Supports Request' }),
      ).not.toBeInTheDocument()
    } else {
      expect(
        screen.getByRole('button', { name: 'Supports Request' }),
      ).toBeDisabled()

      fireEvent.click(
        screen.getByRole('button', {
          name: scenario === 'uncertain'
            ? 'Check Status'
            : 'Recheck Eligibility',
        }),
      )

      expect(
        screen.getByRole('button', { name: 'Supports Request' }),
      ).toBeDisabled()
    }
  })

  it('restores the initial scenario and clock on reset', () => {
    renderPreview()

    fireEvent.change(
      screen.getByLabelText('Simulated result'),
      { target: { value: 'uncertain' } },
    )

    fireEvent.click(
      screen.getByRole('button', { name: '+5 min' }),
    )

    fireEvent.click(
      screen.getByRole('button', { name: 'Reset Demo' }),
    )

    expect(
      screen.getByLabelText('Simulated result'),
    ).toHaveValue('accepted')

    expect(screen.getByText('10:15 UTC')).toBeInTheDocument()

    expect(
      screen.getByRole('button', { name: 'Review' }),
    ).toBeEnabled()
  })

  it('cleans up pending simulation on unmount', () => {
    const { unmount } = renderPreview()

    openReview()
    submitSupport()

    const clearTimeoutSpy = vi.spyOn(window, 'clearTimeout')

    unmount()

    expect(clearTimeoutSpy).toHaveBeenCalled()

    act(() => {
      vi.advanceTimersByTime(900)
    })
  })
})