/**
 * DeepProof - Shared Brand Logo
 *
 * Supports both light and dark backgrounds
 * across application layouts and feature pages.
 */

import horizontalLogo from '../../assets/branding/deepproof-logo.png'
import horizontalDarkLogo from '../../assets/branding/deepproof-logo-dark.png'
import stackedLogo from '../../assets/branding/deepproof-stacked.png'
import symbolLogo from '../../assets/branding/deepproof-symbol.png'
import iconLogo from '../../assets/branding/deepproof-icon.png'

import '../../styles/branding.css'

export type BrandLogoVariant =
  | 'horizontal'
  | 'stacked'
  | 'symbol'
  | 'icon'

export type BrandLogoTheme =
  | 'light'
  | 'dark'

interface BrandLogoProps {
  readonly variant?: BrandLogoVariant
  readonly theme?: BrandLogoTheme
  readonly className?: string
  readonly decorative?: boolean
}

const BRAND_ASSETS: Record<
  BrandLogoVariant,
  string
> = {
  horizontal: horizontalLogo,
  stacked: stackedLogo,
  symbol: symbolLogo,
  icon: iconLogo,
}

export function BrandLogo({
  variant = 'horizontal',
  theme = 'light',
  className,
  decorative = false,
}: BrandLogoProps) {
  const classes = [
    'brand-logo',
    `brand-logo--${variant}`,
    className,
  ]
    .filter(Boolean)
    .join(' ')

  const logo =
    variant === 'horizontal' && theme === 'dark'
      ? horizontalDarkLogo
      : BRAND_ASSETS[variant]

  return (
    <img
      src={logo}
      alt={decorative ? '' : 'DeepProof'}
      className={classes}
      draggable={false}
    />
  )
}