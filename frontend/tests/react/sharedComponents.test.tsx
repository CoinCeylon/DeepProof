import { createRef, useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'

import {
  FormField,
  Input,
  Textarea,
  Select,
  Checkbox,
  RadioGroup,
  StatusBadge,
  Alert,
  Dialog,
  ConfirmationDialog,
  Spinner,
  LoadingState,
  EmptyState,
  ErrorState,
  DataTable,
  DetailList,
  Pagination,
} from '../../src/components/ui'

import type {
  BadgeStatus,
  AlertVariant,
  DataTableColumn,
} from '../../src/components/ui'

describe('FormField', () => {
  it('associates the label with its control', () => {
    render(
      <FormField id="email" label="Email">
        <input id="email" />
      </FormField>,
    )
    expect(screen.getByLabelText('Email')).toHaveAttribute('id', 'email')
  })

  it('renders descriptions and errors', () => {
    render(
      <FormField
        id="email"
        label="Email"
        description="Enter your email"
        error="Invalid email"
        required
      >
        <input id="email" required />
      </FormField>,
    )
    expect(screen.getByText('Enter your email')).toHaveAttribute(
      'id', 'email-description',
    )
    expect(screen.getByRole('alert')).toHaveTextContent('Invalid email')
    expect(screen.getByRole('textbox')).toBeRequired()
  })
})

describe('Input', () => {
  it('renders a labelled input', () => {
    render(<Input label="Name" />)
    expect(screen.getByRole('textbox', { name: 'Name' })).toBeInTheDocument()
  })

  it('generates unique IDs', () => {
    render(<><Input label="First" /><Input label="Second" /></>)
    expect(screen.getByLabelText('First').id).not.toBe(
      screen.getByLabelText('Second').id,
    )
  })

  it('preserves explicit IDs', () => {
    render(<Input id="username" label="Username" />)
    expect(screen.getByLabelText('Username')).toHaveAttribute('id', 'username')
  })

  it('supports native email validation', () => {
    render(<Input label="Email" type="email" required />)
    const input = screen.getByRole('textbox', {
      name: 'Email',
    })
    expect(input).toHaveAttribute('type', 'email')
    expect(input).toBeRequired()
    expect(input).toBeInvalid()
  })

  it('supports password fields', () => {
    render(<Input label="Password" type="password" />)
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password')
  })

  it('associates descriptions and errors', () => {
    render(
      <Input label="Name" description="Full name" error="Required field" />,
    )
    const input = screen.getByRole('textbox')
    expect(input).toHaveAccessibleDescription('Full name Required field')
    expect(input).toHaveAttribute('aria-invalid', 'true')
  })

  it('preserves external descriptions', () => {
    render(
      <>
        <p id="external">External help</p>
        <Input label="Name" aria-describedby="external" description="Local help" />
      </>,
    )
    expect(screen.getByRole('textbox')).toHaveAccessibleDescription(
      'External help Local help',
    )
  })

  it('supports controlled changes', () => {
    function Example() {
      const [value, setValue] = useState('')
      return (
        <Input
          label="Name"
          value={value}
          onChange={(event) => setValue(event.target.value)}
        />
      )
    }

    render(<Example />)
    fireEvent.change(screen.getByRole('textbox'), {
      target: { value: 'Test User' },
    })
    expect(screen.getByRole('textbox')).toHaveValue('Test User')
  })

  it('supports default values', () => {
    render(<Input label="Name" defaultValue="Existing" />)
    expect(screen.getByRole('textbox')).toHaveValue('Existing')
  })

  it('supports disabled controls', () => {
    render(<Input label="Name" disabled />)
    expect(screen.getByRole('textbox')).toBeDisabled()
  })

  it('supports read-only controls', () => {
    render(<Input label="Name" readOnly value="Existing" />)
    expect(screen.getByRole('textbox')).toHaveAttribute('readonly')
  })

  it('forwards the native ref', () => {
    const ref = createRef<HTMLInputElement>()
    render(<Input label="Name" ref={ref} />)
    expect(ref.current).toBe(screen.getByRole('textbox'))
  })

  it('removes resolved validation errors', () => {
    const { rerender } = render(<Input label="Name" error="Invalid" />)
    rerender(<Input label="Name" />)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('textbox')).not.toHaveAttribute('aria-invalid')
  })
})

describe('Textarea', () => {
  it('renders the default row count', () => {
    render(<Textarea label="Description" />)
    expect(screen.getByRole('textbox')).toHaveAttribute('rows', '4')
  })

  it('supports native length constraints', () => {
    render(<Textarea label="Description" maxLength={280} rows={6} />)
    expect(screen.getByRole('textbox')).toHaveAttribute('maxlength', '280')
    expect(screen.getByRole('textbox')).toHaveAttribute('rows', '6')
  })

  it('preserves entered text', () => {
    render(<Textarea label="Description" />)
    fireEvent.change(screen.getByRole('textbox'), {
      target: { value: 'Request details' },
    })
    expect(screen.getByRole('textbox')).toHaveValue('Request details')
  })

  it('associates validation messages', () => {
    render(<Textarea label="Description" error="Too long" />)
    expect(screen.getByRole('textbox')).toHaveAccessibleDescription('Too long')
    expect(screen.getByRole('textbox')).toBeInvalid()
  })

  it('supports disabled and required attributes', () => {
    render(<Textarea label="Description" disabled required />)
    expect(screen.getByRole('textbox')).toBeDisabled()
    expect(screen.getByRole('textbox')).toBeRequired()
  })

  it('forwards the native ref', () => {
    const ref = createRef<HTMLTextAreaElement>()
    render(<Textarea label="Description" ref={ref} />)
    expect(ref.current).toBe(screen.getByRole('textbox'))
  })
})

const options = [
  { value: 'a', label: 'Option A' },
  { value: 'b', label: 'Option B' },
  { value: 'c', label: 'Option C', disabled: true },
] as const

describe('Select', () => {
  it('renders all options', () => {
    render(<Select label="Category" options={options} />)
    expect(screen.getAllByRole('option')).toHaveLength(3)
  })

  it('supports an explicit placeholder selection', () => {
    render(
      <Select
        label="Category"
        options={options}
        placeholder="Choose category"
        defaultValue=""
        required
      />,
    )
    expect(screen.getByRole('combobox')).toHaveValue('')
    expect(screen.getByRole('combobox')).toBeInvalid()
    expect(screen.getByRole('option', { name: 'Choose category' })).toBeDisabled()
  })

  it('preserves disabled options', () => {
    render(<Select label="Category" options={options} />)
    expect(screen.getByRole('option', { name: 'Option C' })).toBeDisabled()
  })

  it('handles selection changes', () => {
    const onChange = vi.fn()
    render(<Select label="Category" options={options} onChange={onChange} />)
    fireEvent.change(screen.getByRole('combobox'), {
      target: { value: 'b' },
    })
    expect(onChange).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('combobox')).toHaveValue('b')
  })

  it('associates error messages', () => {
    render(<Select label="Category" options={options} error="Required" />)
    expect(screen.getByRole('combobox')).toHaveAccessibleDescription('Required')
    expect(screen.getByRole('combobox')).toBeInvalid()
  })

  it('supports disabled controls', () => {
    render(<Select label="Category" options={options} disabled />)
    expect(screen.getByRole('combobox')).toBeDisabled()
  })
})

describe('Checkbox', () => {
  it('renders an accessible checkbox', () => {
    render(<Checkbox label="Accept conditions" />)
    expect(screen.getByRole('checkbox', { name: 'Accept conditions' })).not.toBeChecked()
  })

  it('supports default checked state', () => {
    render(<Checkbox label="Accept conditions" defaultChecked />)
    expect(screen.getByRole('checkbox')).toBeChecked()
  })

  it('handles user interaction', () => {
    const onChange = vi.fn()
    render(<Checkbox label="Accept conditions" onChange={onChange} />)
    fireEvent.click(screen.getByRole('checkbox'))
    expect(screen.getByRole('checkbox')).toBeChecked()
    expect(onChange).toHaveBeenCalledTimes(1)
  })

  it('supports disabled state', () => {
    render(<Checkbox label="Accept conditions" disabled />)
    expect(screen.getByRole('checkbox')).toBeDisabled()
  })

  it('supports required state', () => {
    render(<Checkbox label="Accept conditions" required />)
    expect(screen.getByRole('checkbox')).toBeRequired()
  })

  it('associates descriptions and errors', () => {
    render(
      <Checkbox label="Accept" description="Read conditions" error="Required" />,
    )
    expect(screen.getByRole('checkbox')).toHaveAccessibleDescription(
      'Read conditions Required',
    )
  })
})

describe('RadioGroup', () => {
  it('renders a named group', () => {
    render(
      <RadioGroup
        name="decision"
        label="Decision"
        options={options}
        value="a"
        onChange={vi.fn()}
      />,
    )
    expect(screen.getByRole('group', { name: 'Decision' })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Option A' })).toBeChecked()
  })

  it('passes the selected value to its callback', () => {
    const onChange = vi.fn()
    render(
      <RadioGroup
        name="decision"
        label="Decision"
        options={options}
        value="a"
        onChange={onChange}
      />,
    )
    fireEvent.click(screen.getByRole('radio', { name: 'Option B' }))
    expect(onChange).toHaveBeenCalledWith('b')
  })

  it('supports disabled individual options', () => {
    render(
      <RadioGroup
        name="decision"
        label="Decision"
        options={options}
        value="a"
        onChange={vi.fn()}
      />,
    )
    expect(screen.getByRole('radio', { name: 'Option C' })).toBeDisabled()
  })

  it('disables the entire group', () => {
    render(
      <RadioGroup
        name="decision"
        label="Decision"
        options={options}
        value="a"
        onChange={vi.fn()}
        disabled
      />,
    )
    for (const radio of screen.getAllByRole('radio')) {
      expect(radio).toBeDisabled()
    }
  })

  it('associates group errors and descriptions', () => {
    render(
      <RadioGroup
        name="decision"
        label="Decision"
        options={options}
        value=""
        onChange={vi.fn()}
        description="Select one option"
        error="Selection required"
        required
      />,
    )
    expect(screen.getByRole('group')).toHaveAccessibleDescription(
      'Select one option Selection required',
    )
    expect(screen.getByRole('alert')).toHaveTextContent('Selection required')
  })
})

describe('StatusBadge', () => {
  const cases: readonly [BadgeStatus, string, string][] = [
    ['DIRECTLY_AUTHORISED', 'Directly Authorised', 'authorised'],
    ['REJECTED', 'Rejected', 'rejected'],
    ['CORROBORATED_NOT_AUTHORISED', 'Not Directly Authorised', 'not-authorised'],
    ['UNVERIFIED', 'Unverified', 'unverified'],
    ['pending', 'Awaiting Verification', 'pending'],
    ['cancelled', 'Cancelled', 'cancelled'],
  ]

  it.each(cases)('renders %s correctly', (status, label, tone) => {
    render(<StatusBadge status={status} />)
    expect(screen.getByText(label)).toHaveClass(`dp-status-badge--${tone}`)
  })

  it('supports native attributes', () => {
    render(<StatusBadge status="pending" className="custom" data-testid="badge" />)
    expect(screen.getByTestId('badge')).toHaveClass('custom')
  })
})

describe('Alert', () => {
  const variants: readonly AlertVariant[] = [
    'success', 'error', 'warning', 'info',
  ]

  it.each(variants)('renders the %s variant', (variant) => {
    render(<Alert variant={variant} title="Notice">Message</Alert>)
    const alert = screen.getByRole(variant === 'error' ? 'alert' : 'status')
    expect(alert).toHaveClass(`dp-alert--${variant}`)
    expect(alert).toHaveTextContent('Notice')
    expect(alert).toHaveTextContent('Message')
  })

  it('defaults to information', () => {
    render(<Alert>Information</Alert>)
    expect(screen.getByRole('status')).toHaveClass('dp-alert--info')
  })

  it('supports an explicit role', () => {
    render(<Alert role="alert">Important</Alert>)
    expect(screen.getByRole('alert')).toHaveTextContent('Important')
  })
})

describe('Dialog', () => {
  // Native modal behaviour is verified separately in Playwright.
  function mockDialogMethods() {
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

    vi.spyOn(HTMLDialogElement.prototype, 'showModal').mockImplementation(
      function (this: HTMLDialogElement) {
        this.setAttribute('open', '')
      },
    )
    vi.spyOn(HTMLDialogElement.prototype, 'close').mockImplementation(
      function (this: HTMLDialogElement) {
        this.removeAttribute('open')
      },
    )
  }

  it('opens when requested', () => {
    mockDialogMethods()
    render(
      <Dialog open title="Review" onClose={vi.fn()}>
        Content
      </Dialog>,
    )
    expect(screen.getByRole('dialog', { name: 'Review' })).toHaveAttribute('open')
  })

  it('closes when the controlled state changes', () => {
    mockDialogMethods()
    const onClose = vi.fn()
    const { rerender } = render(
      <Dialog open title="Review" onClose={onClose}>Content</Dialog>,
    )
    rerender(
      <Dialog open={false} title="Review" onClose={onClose}>Content</Dialog>,
    )
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('associates the accessible description', () => {
    mockDialogMethods()
    render(
      <Dialog open title="Review" description="Read carefully" onClose={vi.fn()}>
        Content
      </Dialog>,
    )
    expect(screen.getByRole('dialog')).toHaveAccessibleDescription('Read carefully')
  })

  it('requests dismissal using the close button', () => {
    mockDialogMethods()
    const onClose = vi.fn()
    render(
      <Dialog open title="Review" onClose={onClose}>Content</Dialog>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Close dialog' }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('disables the close button when requested', () => {
    mockDialogMethods()
    render(
      <Dialog open title="Review" closeDisabled onClose={vi.fn()}>
        Content
      </Dialog>,
    )
    expect(screen.getByRole('button', { name: 'Close dialog' })).toBeDisabled()
  })

  it('renders confirmation actions', () => {
    mockDialogMethods()
    const onConfirm = vi.fn()
    const onCancel = vi.fn()
    render(
      <ConfirmationDialog
        open
        title="Cancel request?"
        description="Review before continuing."
        confirmLabel="Cancel Request"
        cancelLabel="Keep Request"
        variant="danger"
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Cancel Request' }))
    expect(onConfirm).toHaveBeenCalledTimes(1)
    fireEvent.click(screen.getByRole('button', { name: 'Keep Request' }))
    expect(onCancel).toHaveBeenCalledTimes(1)
  })

  it('disables confirmation and dismissal while loading', () => {
    mockDialogMethods()
    render(
      <ConfirmationDialog
        open
        title="Review"
        description="Please wait"
        confirmLabel="Confirm"
        loading
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    )
    for (const button of within(screen.getByRole('dialog')).getAllByRole('button')) {
      expect(button).toBeDisabled()
    }
  })

  it('renders confirmation errors', () => {
    mockDialogMethods()
    render(
      <ConfirmationDialog
        open
        title="Review"
        description="Check details"
        confirmLabel="Confirm"
        error="Operation failed"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('Operation failed')
  })
})

describe('Spinner', () => {
  it('provides an accessible loading label', () => {
    render(<Spinner />)
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('supports a custom label', () => {
    render(<Spinner label="Checking receipt" />)
    expect(screen.getByRole('status', { name: 'Checking receipt' })).toBeInTheDocument()
  })

  it('hides decorative spinners from assistive technology', () => {
    const { container } = render(<Spinner decorative />)
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true')
  })
})

describe('LoadingState', () => {
  it('renders the default message', () => {
    render(<LoadingState />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading...')
  })

  it('renders custom loading information', () => {
    render(<LoadingState message="Checking" description="Please wait" />)
    expect(screen.getByRole('status')).toHaveTextContent('Checking')
    expect(screen.getByRole('status')).toHaveTextContent('Please wait')
  })
})

describe('EmptyState', () => {
  it('renders a meaningful heading', () => {
    render(<EmptyState title="No requests" description="Create a request" />)
    expect(screen.getByRole('heading', { name: 'No requests' })).toBeInTheDocument()
    expect(screen.getByText('Create a request')).toBeInTheDocument()
  })

  it('renders supplied actions', () => {
    const action = vi.fn()
    render(
      <EmptyState title="No requests" action={<button onClick={action}>Create</button>} />,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Create' }))
    expect(action).toHaveBeenCalledTimes(1)
  })
})

describe('ErrorState', () => {
  it('renders the default error', () => {
    render(<ErrorState />)
    expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('invokes only the supplied retry callback', () => {
    const retry = vi.fn()
    render(<ErrorState onRetry={retry} />)
    expect(retry).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }))
    expect(retry).toHaveBeenCalledTimes(1)
  })

  it('disables retry while an operation is pending', () => {
    const retry = vi.fn()
    render(<ErrorState onRetry={retry} retrying />)
    const button = screen.getByRole('button')
    expect(button).toBeDisabled()
    fireEvent.click(button)
    expect(retry).not.toHaveBeenCalled()
  })
})

interface TestRow {
  id: string
  name: string
  count: number
}

const columns: readonly DataTableColumn<TestRow>[] = [
  { key: 'name', header: 'Name', render: (row) => row.name },
  { key: 'count', header: 'Count', render: (row) => row.count, align: 'right' },
]

const rows: readonly TestRow[] = [
  { id: '1', name: 'First', count: 0 },
  { id: '2', name: 'Second', count: 3 },
]

describe('DataTable', () => {
  it('renders a named semantic table', () => {
    render(
      <DataTable caption="Records" columns={columns} rows={rows} getRowKey={(row) => row.id} />,
    )
    expect(screen.getByRole('table', { name: 'Records' })).toBeInTheDocument()
    expect(screen.getAllByRole('columnheader')).toHaveLength(2)
    expect(screen.getAllByRole('row')).toHaveLength(3)
  })

  it('preserves zero values', () => {
    render(
      <DataTable caption="Records" columns={columns} rows={rows} getRowKey={(row) => row.id} />,
    )
    expect(screen.getByRole('cell', { name: '0' })).toHaveTextContent('0')
  })

  it('supports column alignment', () => {
    render(
      <DataTable caption="Records" columns={columns} rows={rows} getRowKey={(row) => row.id} />,
    )
    expect(screen.getByRole('columnheader', { name: 'Count' })).toHaveClass('dp-cell--right')
  })

  it('renders an empty message across all columns', () => {
    render(
      <DataTable caption="Records" columns={columns} rows={[]} getRowKey={(row) => row.id} />,
    )
    expect(screen.getByText('No records found.')).toHaveAttribute('colspan', '2')
  })

  it('provides a keyboard-focusable scroll region', () => {
    render(
      <DataTable caption="Records" columns={columns} rows={rows} getRowKey={(row) => row.id} />,
    )
    expect(screen.getByRole('region', { name: 'Records' })).toHaveAttribute('tabindex', '0')
  })
})

describe('DetailList', () => {
  it('renders labels and values', () => {
    render(<DetailList items={[{ key: 'id', label: 'Request ID', value: 'req_test' }]} />)
    expect(screen.getByText('Request ID').tagName).toBe('DT')
    expect(screen.getByText('req_test').tagName).toBe('DD')
  })

  it('preserves zero and handles null values', () => {
    render(
      <DetailList items={[
        { key: 'count', label: 'Count', value: 0 },
        { key: 'missing', label: 'Missing', value: null },
      ]} />,
    )
    expect(screen.getByText('0')).toBeInTheDocument()
    expect(screen.getByText('Not available')).toBeInTheDocument()
  })

  it('supports monospace technical values', () => {
    render(
      <DetailList items={[
        { key: 'hash', label: 'Hash', value: 'abc123', monospace: true },
      ]} />,
    )
    expect(screen.getByText('abc123')).toHaveClass('dp-text-mono')
  })

  it('supports stacked layout', () => {
    const { container } = render(<DetailList items={[]} layout="stacked" />)
    expect(container.firstElementChild).toHaveClass('dp-detail-list--stacked')
  })
})

describe('Pagination', () => {
  it.each([0, 1])('hides navigation for %s pages', (pageCount) => {
    render(<Pagination page={1} pageCount={pageCount} onPageChange={vi.fn()} />)
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  })

  it('disables previous on the first page', () => {
    render(<Pagination page={1} pageCount={3} onPageChange={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Next' })).toBeEnabled()
  })

  it('disables next on the last page', () => {
    render(<Pagination page={3} pageCount={3} onPageChange={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
  })

  it('requests adjacent pages', () => {
    const onPageChange = vi.fn()
    render(<Pagination page={2} pageCount={4} onPageChange={onPageChange} />)
    fireEvent.click(screen.getByRole('button', { name: 'Previous' }))
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(onPageChange.mock.calls).toEqual([[1], [3]])
  })

  it('disables navigation while loading', () => {
    render(<Pagination page={2} pageCount={4} onPageChange={vi.fn()} disabled />)
    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
  })

  it('announces the current page', () => {
    render(<Pagination page={2} pageCount={4} onPageChange={vi.fn()} />)
    expect(screen.getByText('Page 2 of 4')).toHaveAttribute('aria-live', 'polite')
  })
})
