import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from './Button'

export interface PaginationProps {
  readonly page: number
  readonly pageCount: number
  readonly onPageChange: (page: number) => void
  readonly disabled?: boolean
  readonly label?: string
}

export function Pagination({
  page,
  pageCount,
  onPageChange,
  disabled = false,
  label = 'Pagination',
}: PaginationProps) {
  if (
    !Number.isSafeInteger(pageCount) ||
    pageCount < 0 ||
    !Number.isSafeInteger(page) ||
    page < 1 ||
    page > Math.max(1, pageCount)
  ) {
    throw new Error('Invalid pagination state.')
  }

  if (pageCount <= 1) {
    return null
  }

  return (
    <nav className="dp-pagination" aria-label={label}>
      <Button
        variant="secondary"
        size="sm"
        disabled={disabled || page === 1}
        leadingIcon={<ChevronLeft size={16} />}
        onClick={() => onPageChange(page - 1)}
      >
        Previous
      </Button>

      <span
        className="dp-pagination-summary"
        aria-live="polite"
      >
        Page {page} of {pageCount}
      </span>

      <Button
        variant="secondary"
        size="sm"
        disabled={disabled || page === pageCount}
        trailingIcon={<ChevronRight size={16} />}
        onClick={() => onPageChange(page + 1)}
      >
        Next
      </Button>
    </nav>
  )
}
