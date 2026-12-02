import type { ReactNode } from 'react'

export interface DataTableColumn<T> {
  readonly key: string
  readonly header: string
  readonly render: (row: T) => ReactNode
  readonly align?: 'left' | 'center' | 'right'
}

export interface DataTableProps<T> {
  readonly caption: string
  readonly columns: readonly DataTableColumn<T>[]
  readonly rows: readonly T[]
  readonly getRowKey: (row: T) => string
  readonly emptyMessage?: string
}

export function DataTable<T>({
  caption,
  columns,
  rows,
  getRowKey,
  emptyMessage = 'No records found.',
}: DataTableProps<T>) {
  if (columns.length === 0) {
    throw new Error('DataTable requires at least one column.')
  }

  return (
    <div
      className="dp-table-container"
      role="region"
      aria-label={caption}
      tabIndex={0}
    >
      <table className="dp-data-table">
        <caption>{caption}</caption>

        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={`dp-cell--${column.align ?? 'left'}`}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>

        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td
                colSpan={columns.length}
                className="dp-table-empty"
              >
                {emptyMessage}
              </td>
            </tr>
          ) : (
            rows.map((row) => (
              <tr key={getRowKey(row)}>
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className={`dp-cell--${column.align ?? 'left'}`}
                  >
                    {column.render(row)}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  )
}
