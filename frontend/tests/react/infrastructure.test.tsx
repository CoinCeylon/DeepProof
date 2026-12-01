
import { useState } from 'react'

import {
  act,
  fireEvent,
  render,
  screen,
} from '@testing-library/react'

import {
  describe,
  expect,
  it,
  vi,
} from 'vitest'

function TestCounter() {
  const [count, setCount] = useState(0)

  return (
    <button
      type="button"
      onClick={() => setCount(previous => previous + 1)}
    >
      Count: {count}
    </button>
  )
}

describe('React testing infrastructure', () => {
  it('provides a browser DOM environment', () => {
    expect(window).toBeDefined()
    expect(document).toBeDefined()
    expect(document.body).toBeInTheDocument()
  })

  it('renders a React component', () => {
    render(<h1>DeepProof</h1>)

    expect(
      screen.getByRole('heading', {
        name: 'DeepProof',
      }),
    ).toBeInTheDocument()
  })

  it('supports React state updates', () => {
    render(<TestCounter />)

    const button = screen.getByRole('button', {
      name: 'Count: 0',
    })

    fireEvent.click(button)

    expect(button).toHaveTextContent('Count: 1')
  })

  it('supports asynchronous React updates', async () => {
    render(<TestCounter />)

    await act(async () => {
      fireEvent.click(
        screen.getByRole('button', {
          name: 'Count: 0',
        }),
      )
    })

    expect(
      screen.getByRole('button'),
    ).toHaveTextContent('Count: 1')
  })

  it('supports fake timers', () => {
    vi.useFakeTimers()

    const callback = vi.fn()

    window.setTimeout(callback, 1000)

    vi.advanceTimersByTime(999)

    expect(callback).not.toHaveBeenCalled()

    vi.advanceTimersByTime(1)

    expect(callback).toHaveBeenCalledTimes(1)
  })

  it('supports mocked global fetch', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ ok: true }),
        {
          status: 200,
          headers: {
            'Content-Type': 'application/json',
          },
        },
      ),
    )

    vi.stubGlobal('fetch', fetchMock)

    const response = await fetch('/api/test')

    expect(fetchMock).toHaveBeenCalledTimes(1)

    expect(await response.json()).toEqual({
      ok: true,
    })
  })
})
