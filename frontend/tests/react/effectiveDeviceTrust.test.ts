import { describe, expect, it } from 'vitest'

import {
  effectiveDeviceTrust,
} from '../../src/components/foundation/effectiveDeviceTrust'

type TrustInputs = Parameters<
  typeof effectiveDeviceTrust
>[0]

const active: TrustInputs = {
  deviceStatus: 'ACTIVE',
  circleTrustStatus: 'TRUSTED',
  membershipStatus: 'ACTIVE',
  compromisedAt: null,
}

describe('effective device trust presentation', () => {
  it('shows trusted only when all prerequisites are satisfied', () => {
    expect(effectiveDeviceTrust(active)).toBe('TRUSTED')
  })

  it('never displays a compromised device as trusted', () => {
    expect(effectiveDeviceTrust({
      ...active,
      deviceStatus: 'COMPROMISED',
    })).toBe('COMPROMISED')
  })

  it('preserves compromise precedence over revoked approval', () => {
    expect(effectiveDeviceTrust({
      ...active,
      deviceStatus: 'COMPROMISED',
      circleTrustStatus: 'REVOKED',
    })).toBe('COMPROMISED')
  })

  it('honours a recorded compromise timestamp', () => {
    expect(effectiveDeviceTrust({
      ...active,
      compromisedAt: '2026-12-10T12:00:00Z',
    })).toBe('COMPROMISED')
  })

  it('does not show a suspended device as trusted', () => {
    expect(effectiveDeviceTrust({
      ...active,
      deviceStatus: 'SUSPENDED',
    })).toBe('SUSPENDED')
  })

  it('preserves revoked circle approval', () => {
    expect(effectiveDeviceTrust({
      ...active,
      circleTrustStatus: 'REVOKED',
    })).toBe('REVOKED')
  })

  it('preserves pending circle approval', () => {
    expect(effectiveDeviceTrust({
      ...active,
      circleTrustStatus: 'PENDING_APPROVAL',
    })).toBe('PENDING_APPROVAL')
  })

  it('preserves rejected circle approval', () => {
    expect(effectiveDeviceTrust({
      ...active,
      circleTrustStatus: 'REJECTED',
    })).toBe('REJECTED')
  })

  it('preserves rejection for a suspended device', () => {
    expect(effectiveDeviceTrust({
      ...active,
      deviceStatus: 'SUSPENDED',
      circleTrustStatus: 'REJECTED',
    })).toBe('REJECTED')
  })

  it('preserves pending approval for a suspended device', () => {
    expect(effectiveDeviceTrust({
      ...active,
      deviceStatus: 'SUSPENDED',
      circleTrustStatus: 'PENDING_APPROVAL',
    })).toBe('PENDING_APPROVAL')
  })

  it('preserves revoked approval for a suspended device', () => {
    expect(effectiveDeviceTrust({
      ...active,
      deviceStatus: 'SUSPENDED',
      circleTrustStatus: 'REVOKED',
    })).toBe('REVOKED')
  })

  it('does not trust a suspended member', () => {
    expect(effectiveDeviceTrust({
      ...active,
      membershipStatus: 'SUSPENDED',
    })).toBe('NOT_TRUSTED')
  })

  it('does not trust a removed member', () => {
    expect(effectiveDeviceTrust({
      ...active,
      membershipStatus: 'REMOVED',
    })).toBe('NOT_TRUSTED')
  })

  it('does not modify the original approval record', () => {
    const original: TrustInputs = {
      ...active,
      deviceStatus: 'COMPROMISED',
    }

    effectiveDeviceTrust(original)

    expect(original.circleTrustStatus).toBe('TRUSTED')
  })
})