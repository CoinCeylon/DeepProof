/**
 * DeepProof - Shared Brand Logo
 *
 * Provides consistent branding across
 * application layouts and feature pages.
 */

import horizontalLogo from '../../assets/branding/deepproof-logo.png'
import stackedLogo from '../../assets/branding/deepproof-stacked.png'
import symbolLogo from '../../assets/branding/deepproof-symbol.png'
import iconLogo from '../../assets/branding/deepproof-icon.png'

import '../../styles/branding.css'

export type BrandLogoVariant =
  | 'horizontal'
  | 'stacked'
  | 'symbol'
  | 'icon'

interface BrandLogoProps {
  readonly variant?: BrandLogoVariant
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

  return (
    <img
      src={BRAND_ASSETS[variant]}
      alt={decorative ? '' : 'DeepProof'}
      className={classes}
      draggable={false}
    />
  )
}
