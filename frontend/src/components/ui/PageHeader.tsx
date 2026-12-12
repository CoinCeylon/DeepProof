import type {
  ComponentPropsWithRef,
  ReactNode,
} from 'react'

export interface PageHeaderProps
  extends Omit<
    ComponentPropsWithRef<'div'>,
    'title' | 'children'
  > {
  readonly title: string
  readonly description?: ReactNode
  readonly actions?: ReactNode
}

export function PageHeader({
  title,
  description,
  actions,
  className,
  ...props
}: PageHeaderProps) {
  const classes = [
    'dp-page-header',
    className,
  ].filter(Boolean).join(' ')

  return (
    <div
      {...props}
      className={classes}
    >
      <div className="dp-page-header-content">
        <h1 className="dp-page-header-title">
          {title}
        </h1>

        {description != null && (
          <div className="dp-page-header-description">
            {description}
          </div>
        )}
      </div>

      {actions != null && (
        <div className="dp-page-header-actions">
          {actions}
        </div>
      )}
    </div>
  )
}
