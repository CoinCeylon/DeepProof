import type { AccountLoginPageProps } from '../../src/pages/AccountLoginPage'

import {
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import {
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'

import {
  AccountLoginPage,
} from '../../src/pages/AccountLoginPage'

import {
  ApiError,
} from '../../src/services/apiClient'

function setup(
  onAuthenticate = vi.fn<AccountLoginPageProps['onAuthenticate']>(async () => {}),
) {
  const onSignUp = vi.fn()
  const onDemoLogin = vi.fn()

  const view = render(
    <AccountLoginPage
      onAuthenticate={onAuthenticate}
      onSignUp={onSignUp}
      onDemoLogin={onDemoLogin}
    />,
  )

  return {
    ...view,
    onAuthenticate,
    onSignUp,
    onDemoLogin,
  }
}

function enterCredentials(
  email = 'user@example.com',
  password = 'SecurePassword123!',
) {
  fireEvent.change(
    screen.getByLabelText('Email address'),
    { target: { value: email } },
  )

  fireEvent.change(
    screen.getByLabelText('Password'),
    { target: { value: password } },
  )
}

function submitLogin() {
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Log In',
    }),
  )
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void

  const promise = new Promise<T>(
    (resolvePromise, rejectPromise) => {
      resolve = resolvePromise
      reject = rejectPromise
    },
  )

  return { promise, resolve, reject }
}

describe('Account login page', () => {
  it('hides demo login when no callback is provided', () => {
    render(
      <AccountLoginPage
        onAuthenticate={vi.fn<AccountLoginPageProps['onAuthenticate']>(async () => {})}
        onSignUp={vi.fn()}
      />,
    )

    expect(
      screen.queryByRole('button', {
        name: 'Open Demo Login',
      }),
    ).not.toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Log In',
      }),
    ).toBeInTheDocument()
  })

  it('renders the login form', () => {
    setup()

    expect(
      screen.getByRole('heading', {
        name: 'Welcome back',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByLabelText('Email address'),
    ).toBeInTheDocument()

    expect(
      screen.getByLabelText('Password'),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Log In',
      }),
    ).toBeEnabled()
  })

  it('submits normalized credentials successfully', async () => {
    const {
      onAuthenticate,
    } = setup()

    enterCredentials(
      '  USER@Example.COM  ',
      'SecurePassword123!',
    )

    submitLogin()

    await waitFor(() => {
      expect(onAuthenticate).toHaveBeenCalledWith(
        {
          email: 'user@example.com',
          password: 'SecurePassword123!',
        },
        expect.any(AbortSignal),
      )
    })

    expect(
      await screen.findByText(
        'Logged in successfully.',
      ),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Logged in',
      }),
    ).toBeDisabled()

    expect(
      screen.getByLabelText('Password'),
    ).toHaveValue('')
  })

  it('rejects an invalid email address', () => {
    const {
      onAuthenticate,
    } = setup()

    enterCredentials(
      'invalid-email',
      'SecurePassword123!',
    )

    submitLogin()

    expect(
      screen.getByRole('alert'),
    ).toHaveTextContent(
      'Please enter a valid email address.',
    )

    expect(onAuthenticate).not.toHaveBeenCalled()
  })

  it('rejects an empty password', () => {
    const {
      onAuthenticate,
    } = setup()

    enterCredentials(
      'user@example.com',
      '',
    )

    submitLogin()

    expect(
      screen.getByRole('alert'),
    ).toHaveTextContent(
      'Please enter your password.',
    )

    expect(onAuthenticate).not.toHaveBeenCalled()
  })

  it('displays an incorrect credentials error for HTTP 401', async () => {
    const {
      onAuthenticate,
    } = setup(
      vi.fn(async () => {
        throw new ApiError({
          status: 401,
          code: 'INVALID_CREDENTIALS',
          message: 'Invalid credentials.',
        })
      }),
    )

    enterCredentials()
    submitLogin()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'Incorrect email address or password.',
    )

    expect(onAuthenticate).toHaveBeenCalledTimes(1)
  })

  it('displays an account restriction error for HTTP 403', async () => {
    setup(
      vi.fn(async () => {
        throw new ApiError({
          status: 403,
          code: 'FORBIDDEN',
          message: 'Access denied.',
        })
      }),
    )

    enterCredentials()
    submitLogin()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'This account or device cannot currently be used for verification.',
    )
  })

  it('displays a rate limit error for HTTP 429', async () => {
    setup(
      vi.fn(async () => {
        throw new ApiError({
          status: 429,
          code: 'RATE_LIMITED',
          message: 'Too many attempts.',
        })
      }),
    )

    enterCredentials()
    submitLogin()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'Too many attempts. Please try again later.',
    )
  })

  it('displays a generic error for unexpected failures', async () => {
    setup(
      vi.fn(async () => {
        throw new Error('Internal implementation detail')
      }),
    )

    enterCredentials()
    submitLogin()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'Unable to log in. Please check your connection and try again.',
    )

    expect(
      screen.queryByText(
        'Internal implementation detail',
      ),
    ).not.toBeInTheDocument()
  })

  it('prevents duplicate submissions while login is pending', async () => {
    const pending = deferred<void>()

    const onAuthenticate = vi.fn(
      () => pending.promise,
    )

    setup(onAuthenticate)

    enterCredentials()
    submitLogin()

    expect(
      await screen.findByRole('button', {
        name: 'Logging in...',
      }),
    ).toBeDisabled()

    fireEvent.submit(
      screen.getByRole('button', {
        name: 'Logging in...',
      }).closest('form')!,
    )

    expect(onAuthenticate).toHaveBeenCalledTimes(1)

    pending.resolve()

    expect(
      await screen.findByText(
        'Logged in successfully.',
      ),
    ).toBeInTheDocument()
  })

  it('aborts the pending login when the component unmounts', async () => {
    const pending = deferred<void>()

    let capturedSignal: AbortSignal | undefined

    const onAuthenticate = vi.fn(
      (
        _input: {
          email: string
          password: string
        },
        signal: AbortSignal,
      ) => {
        capturedSignal = signal
        return pending.promise
      },
    )

    const view = setup(onAuthenticate)

    enterCredentials()
    submitLogin()

    await waitFor(() => {
      expect(capturedSignal).toBeDefined()
    })

    expect(capturedSignal?.aborted).toBe(false)

    view.unmount()

    expect(capturedSignal?.aborted).toBe(true)

    pending.resolve()
  })

  it('keeps signup and demo login as separate actions', () => {
    const {
      onSignUp,
      onDemoLogin,
    } = setup()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Sign Up',
      }),
    )

    expect(onSignUp).toHaveBeenCalledTimes(1)
    expect(onDemoLogin).not.toHaveBeenCalled()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Open Demo Login',
      }),
    )

    expect(onDemoLogin).toHaveBeenCalledTimes(1)
  })
})