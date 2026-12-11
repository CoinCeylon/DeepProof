import { createRef } from 'react'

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
  within,
} from '@testing-library/react'

import { Plus, Search } from 'lucide-react'

import {
  Button,
  IconButton,
  Card,
  PageHeader,
} from '../../src/components/ui'

describe('Button', () => {
  it('renders a native button with its label', () => {
    render(<Button>Check a Request</Button>)

    expect(
      screen.getByRole('button', {
        name: 'Check a Request',
      }),
    ).toBeInTheDocument()
  })

  it('defaults to type button', () => {
    render(<Button>Continue</Button>)

    expect(screen.getByRole('button'))
      .toHaveAttribute('type', 'button')
  })

  it('supports explicit submit type', () => {
    render(
      <Button type="submit">Submit</Button>,
    )

    expect(screen.getByRole('button'))
      .toHaveAttribute('type', 'submit')
  })

  it.each([
    'primary',
    'secondary',
    'danger',
    'ghost',
  ] as const)('supports %s variant', (variant) => {
    render(
      <Button variant={variant}>Action</Button>,
    )

    expect(screen.getByRole('button'))
      .toHaveClass(`dp-button--${variant}`)
  })

  it.each([
    'sm',
    'md',
    'lg',
  ] as const)('supports %s size', (size) => {
    render(<Button size={size}>Action</Button>)

    expect(screen.getByRole('button'))
      .toHaveClass(`dp-button--${size}`)
  })

  it('supports full-width presentation', () => {
    render(<Button fullWidth>Action</Button>)

    expect(screen.getByRole('button'))
      .toHaveClass('dp-button--full-width')
  })

  it('invokes the supplied click handler', () => {
    const onClick = vi.fn()

    render(
      <Button onClick={onClick}>Action</Button>,
    )

    fireEvent.click(screen.getByRole('button'))

    expect(onClick).toHaveBeenCalledTimes(1)
  })

  it('blocks interaction when disabled', () => {
    const onClick = vi.fn()

    render(
      <Button disabled onClick={onClick}>
        Action
      </Button>,
    )

    const button = screen.getByRole('button')

    expect(button).toBeDisabled()

    fireEvent.click(button)

    expect(onClick).not.toHaveBeenCalled()
  })

  it('disables interaction while loading', () => {
    const onClick = vi.fn()

    render(
      <Button loading onClick={onClick}>
        Submit
      </Button>,
    )

    const button = screen.getByRole('button')

    expect(button).toBeDisabled()
    expect(button).toHaveAttribute(
      'aria-busy',
      'true',
    )

    fireEvent.click(button)

    expect(onClick).not.toHaveBeenCalled()
  })

  it('supports a custom loading label', () => {
    render(
      <Button loading loadingText="Submitting...">
        Submit
      </Button>,
    )

    expect(
      screen.getByRole('button', {
        name: 'Submitting...',
      }),
    ).toBeDisabled()
  })

  it('retains its label without loading text', () => {
    render(<Button loading>Submit</Button>)

    expect(
      screen.getByRole('button', {
        name: 'Submit',
      }),
    ).toBeDisabled()
  })

  it('restores interaction after loading', () => {
    const onClick = vi.fn()

    const { rerender } = render(
      <Button loading onClick={onClick}>
        Submit
      </Button>,
    )

    rerender(
      <Button loading={false} onClick={onClick}>
        Submit
      </Button>,
    )

    const button = screen.getByRole('button')

    expect(button).toBeEnabled()
    expect(button).not.toHaveAttribute('aria-busy')

    fireEvent.click(button)

    expect(onClick).toHaveBeenCalledTimes(1)
  })

  it('keeps decorative icons out of the accessible name', () => {
    render(
      <Button
        leadingIcon={<Plus />}
        trailingIcon={<Search />}
      >
        Action
      </Button>,
    )

    const button = screen.getByRole('button', {
      name: 'Action',
    })

    expect(
      button.querySelectorAll('.dp-button-icon'),
    ).toHaveLength(2)

    expect(
      button.querySelectorAll(
        '.dp-button-icon[aria-hidden="true"]',
      ),
    ).toHaveLength(2)
  })

  it('supports native attributes and custom classes', () => {
    render(
      <Button
        id="action"
        className="custom-action"
        aria-controls="details"
      >
        Action
      </Button>,
    )

    const button = screen.getByRole('button')

    expect(button).toHaveAttribute('id', 'action')
    expect(button).toHaveClass(
      'dp-button',
      'custom-action',
    )
    expect(button).toHaveAttribute(
      'aria-controls',
      'details',
    )
  })

  it('supports a native button ref', () => {
    const ref = createRef<HTMLButtonElement>()

    render(<Button ref={ref}>Action</Button>)

    expect(ref.current)
      .toBe(screen.getByRole('button'))
  })

  it('does not submit a form by default', () => {
    const onSubmit = vi.fn(
      (event: React.FormEvent) =>
        event.preventDefault(),
    )

    render(
      <form onSubmit={onSubmit}>
        <Button>Action</Button>
      </form>,
    )

    fireEvent.click(screen.getByRole('button'))

    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('submits a form when explicitly requested', () => {
    const onSubmit = vi.fn(
      (event: React.FormEvent) =>
        event.preventDefault(),
    )

    render(
      <form onSubmit={onSubmit}>
        <Button type="submit">Submit</Button>
      </form>,
    )

    fireEvent.click(screen.getByRole('button'))

    expect(onSubmit).toHaveBeenCalledTimes(1)
  })
})

describe('IconButton', () => {
  it('renders an accessible icon-only button', () => {
    render(
      <IconButton
        label="Search requests"
        icon={<Search />}
      />,
    )

    const button = screen.getByRole('button', {
      name: 'Search requests',
    })

    expect(button).toHaveAttribute(
      'title',
      'Search requests',
    )
  })

  it('rejects an empty accessible label', () => {
    expect(() =>
      render(
        <IconButton label="   " icon={<Search />} />,
      ),
    ).toThrow('non-empty accessible label')
  })

  it('defaults to a non-submitting ghost button', () => {
    render(
      <IconButton label="Search" icon={<Search />} />,
    )

    const button = screen.getByRole('button')

    expect(button).toHaveClass('dp-button--ghost')
    expect(button).toHaveAttribute('type', 'button')
  })

  it('supports custom variants and sizes', () => {
    render(
      <IconButton
        label="Add"
        icon={<Plus />}
        variant="primary"
        size="lg"
      />,
    )

    expect(screen.getByRole('button')).toHaveClass(
      'dp-button--primary',
      'dp-button--lg',
    )
  })

  it('invokes its click handler', () => {
    const onClick = vi.fn()

    render(
      <IconButton
        label="Add"
        icon={<Plus />}
        onClick={onClick}
      />,
    )

    fireEvent.click(screen.getByRole('button'))

    expect(onClick).toHaveBeenCalledTimes(1)
  })

  it('blocks clicks when disabled', () => {
    const onClick = vi.fn()

    render(
      <IconButton
        label="Add"
        icon={<Plus />}
        disabled
        onClick={onClick}
      />,
    )

    const button = screen.getByRole('button')

    expect(button).toBeDisabled()

    fireEvent.click(button)

    expect(onClick).not.toHaveBeenCalled()
  })

  it('blocks clicks and retains its label while loading', () => {
    const onClick = vi.fn()

    render(
      <IconButton
        label="Search"
        icon={<Search />}
        loading
        onClick={onClick}
      />,
    )

    const button = screen.getByRole('button', {
      name: 'Search',
    })

    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')

    fireEvent.click(button)

    expect(onClick).not.toHaveBeenCalled()
  })

  it('supports accessible toggle attributes', () => {
    render(
      <IconButton
        label="Search"
        icon={<Search />}
        aria-expanded={true}
        aria-controls="search-panel"
      />,
    )

    const button = screen.getByRole('button')

    expect(button).toHaveAttribute(
      'aria-expanded',
      'true',
    )
    expect(button).toHaveAttribute(
      'aria-controls',
      'search-panel',
    )
  })

  it('supports a native button ref', () => {
    const ref = createRef<HTMLButtonElement>()

    render(
      <IconButton
        ref={ref}
        label="Search"
        icon={<Search />}
      />,
    )

    expect(ref.current)
      .toBe(screen.getByRole('button'))
  })
})

describe('Card', () => {
  it('renders arbitrary child content', () => {
    render(
      <Card>
        <h2>Pending requests</h2>
        <p>Three requests</p>
      </Card>,
    )

    expect(
      screen.getByRole('heading', {
        name: 'Pending requests',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByText('Three requests'),
    ).toBeInTheDocument()
  })

  it('uses default variant and padding', () => {
    render(<Card data-testid="card">Content</Card>)

    expect(screen.getByTestId('card')).toHaveClass(
      'dp-card',
      'dp-card--default',
      'dp-card--padding-md',
    )
  })

  it.each([
    'default',
    'elevated',
    'subtle',
  ] as const)('supports %s variant', (variant) => {
    render(
      <Card variant={variant} data-testid="card">
        Content
      </Card>,
    )

    expect(screen.getByTestId('card'))
      .toHaveClass(`dp-card--${variant}`)
  })

  it.each([
    'none',
    'sm',
    'md',
    'lg',
  ] as const)('supports %s padding', (padding) => {
    render(
      <Card padding={padding} data-testid="card">
        Content
      </Card>,
    )

    expect(screen.getByTestId('card'))
      .toHaveClass(`dp-card--padding-${padding}`)
  })

  it('supports native attributes and custom classes', () => {
    render(
      <Card
        role="region"
        aria-label="Request summary"
        className="request-summary"
      >
        Content
      </Card>,
    )

    expect(
      screen.getByRole('region', {
        name: 'Request summary',
      }),
    ).toHaveClass('dp-card', 'request-summary')
  })
})

describe('PageHeader', () => {
  it('renders a level-one page heading', () => {
    render(<PageHeader title="My Requests" />)

    expect(
      screen.getByRole('heading', {
        name: 'My Requests',
        level: 1,
      }),
    ).toBeInTheDocument()
  })

  it('renders an optional description', () => {
    render(
      <PageHeader
        title="My Requests"
        description="Track your requests."
      />,
    )

    expect(
      screen.getByText('Track your requests.'),
    ).toBeInTheDocument()
  })

  it('renders optional interactive actions', () => {
    const onClick = vi.fn()

    render(
      <PageHeader
        title="My Requests"
        actions={
          <Button onClick={onClick}>
            Check a Request
          </Button>
        }
      />,
    )

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Check a Request',
      }),
    )

    expect(onClick).toHaveBeenCalledTimes(1)
  })

  it('omits absent description and action containers', () => {
    const { container } = render(
      <PageHeader title="Dashboard" />,
    )

    expect(
      container.querySelector(
        '.dp-page-header-description',
      ),
    ).not.toBeInTheDocument()

    expect(
      container.querySelector(
        '.dp-page-header-actions',
      ),
    ).not.toBeInTheDocument()
  })

  it('supports multiple actions', () => {
    render(
      <PageHeader
        title="Receipts"
        data-testid="page-header"
        actions={
          <>
            <Button>Verify Receipt</Button>
            <Button variant="secondary">Export</Button>
          </>
        }
      />,
    )

    expect(
      within(
        screen.getByTestId('page-header'),
      ).getAllByRole('button'),
    ).toHaveLength(2)
  })

  it('supports native attributes and custom classes', () => {
    render(
      <PageHeader
        title="Dashboard"
        id="dashboard-header"
        className="custom-header"
        data-testid="page-header"
      />,
    )

    const header = screen.getByTestId('page-header')

    expect(header).toHaveAttribute(
      'id',
      'dashboard-header',
    )

    expect(header).toHaveClass(
      'dp-page-header',
      'custom-header',
    )
  })
})
