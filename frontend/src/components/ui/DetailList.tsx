import type { ReactNode } from 'react'

export interface DetailItem {
  readonly key: string
  readonly label: string
  readonly value: ReactNode
  readonly monospace?: boolean
}

export interface DetailListProps {
  readonly items: readonly DetailItem[]
  readonly layout?: 'stacked' | 'horizontal'
}

export function DetailList({
  items,
  layout = 'horizontal',
}: DetailListProps) {
  return (
    <dl className={`dp-detail-list dp-detail-list--${layout}`}>
      {items.map((item) => (
        <div className="dp-detail-item" key={item.key}>
          <dt>{item.label}</dt>

          <dd className={item.monospace ? 'dp-text-mono' : undefined}>
            {item.value ?? 'Not available'}
          </dd>
        </div>
      ))}
    </dl>
  )
}
