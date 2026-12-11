import { describe, expect, it } from 'vitest'
import { decodeRequestEvidence } from '../../src/services/requestEvidenceApi'

const requestId =
  'req_c14ae20d-4a14-41d5-ad51-6195816b6067'

const receiptId =
  'rcpt_ed3672aa-0801-5da1-8f79-56f2e0b4a8d1'

const hash = 'a'.repeat(64)

function confirmed() {
  return {
    requestId,
    digitalSignature: 'VERIFIED',
    requestIntegrity: 'VERIFIED',
    deviceTrustAtSigning: 'VERIFIED',
    deviceTrustAtAcceptance: 'VERIFIED',
    currentDeviceTrust: 'VERIFIED',
    midnightDirect: 'NOT_REQUIRED',
    midnightCorroboration: 'NOT_APPLICABLE',
    proofVerificationMode: null,
    receiptAvailability: 'AVAILABLE',
    receiptId,
    cardanoRegistration: 'CONFIRMED',
    cardanoNetwork: 'preprod',
    cardanoTransactionHash: hash,
  }
}

function pending() {
  return {
    ...confirmed(),
    digitalSignature: 'PENDING',
    deviceTrustAtSigning: 'PENDING',
    deviceTrustAtAcceptance: 'PENDING',
    currentDeviceTrust: 'PENDING',
    midnightCorroboration: 'PENDING',
    receiptAvailability: 'PENDING',
    receiptId: null,
    cardanoRegistration: 'PENDING',
    cardanoNetwork: null,
    cardanoTransactionHash: null,
  }
}

describe('Authoritative request evidence decoder', () => {
  it('decodes confirmed evidence without simulation', () => {
    const result = decodeRequestEvidence(
      confirmed(), requestId,
    )

    expect(result.simulated).toBe(false)
    expect(result.digitalSignature).toBe('Verified')
    expect(result.requestIntegrity).toBe('Verified')
    expect(result.cardanoRegistration).toBe('Confirmed')
    expect(result.receiptId).toBe(receiptId)
    expect(result.transactionHash).toBe(hash)
  })

  it('preserves pending evidence', () => {
    const result = decodeRequestEvidence(
      pending(), requestId,
    )

    expect(result.digitalSignature).toBe('Pending')
    expect(result.cardanoRegistration).toBe('Pending')
  })

  it('preserves unavailable receipt state', () => {
    const result = decodeRequestEvidence({
      ...pending(),
      receiptAvailability: 'NOT_AVAILABLE',
      cardanoRegistration: 'UNAVAILABLE',
    }, requestId)

    expect(result.receiptAvailability).toBe(
      'Not available',
    )
  })

  it('keeps historical and current trust independent', () => {
    const result = decodeRequestEvidence({
      ...confirmed(),
      currentDeviceTrust: 'FAILED',
    }, requestId)

    expect(result.deviceTrustAtSigning).toBe('Verified')
    expect(result.deviceTrustAtAcceptance).toBe('Verified')
    expect(result.currentDeviceTrust).toBe('Failed')
  })

  it('rejects a different request identity', () => {
    expect(() => decodeRequestEvidence(
      confirmed(), 'req_other',
    )).toThrow()
  })

  it('rejects additional private fields', () => {
    expect(() => decodeRequestEvidence({
      ...confirmed(),
      signature: 'private-test-value',
    }, requestId)).toThrow()
  })

  it('rejects missing fields', () => {
    const { receiptId: omitted, ...rest } = confirmed()
    expect(omitted).toBe(receiptId)

    expect(() => decodeRequestEvidence(
      rest, requestId,
    )).toThrow()
  })

  it.each([null, [], true, 42, 'invalid'])(
    'rejects malformed response %j',
    value => {
      expect(() => decodeRequestEvidence(
        value, requestId,
      )).toThrow()
    },
  )

  it.each([
    true,
    null,
    'verified',
    'SUCCESS',
    'UNKNOWN',
  ])('rejects invalid verification state %j', value => {
    expect(() => decodeRequestEvidence({
      ...confirmed(),
      digitalSignature: value,
    }, requestId)).toThrow()
  })

  it.each([
    'abc',
    'A'.repeat(64),
    'g'.repeat(64),
    'a'.repeat(63),
    'a'.repeat(65),
  ])('rejects invalid transaction hash %s', value => {
    expect(() => decodeRequestEvidence({
      ...confirmed(),
      cardanoTransactionHash: value,
    }, requestId)).toThrow()
  })

  it('rejects confirmed registration without hash', () => {
    expect(() => decodeRequestEvidence({
      ...confirmed(),
      cardanoTransactionHash: null,
    }, requestId)).toThrow()
  })

  it('rejects confirmed registration without network', () => {
    expect(() => decodeRequestEvidence({
      ...confirmed(),
      cardanoNetwork: null,
    }, requestId)).toThrow()
  })

  it('rejects available receipt without identity', () => {
    expect(() => decodeRequestEvidence({
      ...confirmed(),
      receiptId: null,
    }, requestId)).toThrow()
  })

  it('rejects stale metadata on pending receipt', () => {
    expect(() => decodeRequestEvidence({
      ...pending(),
      cardanoTransactionHash: hash,
    }, requestId)).toThrow()
  })

  it('rejects direct Midnight verification claims', () => {
    expect(() => decodeRequestEvidence({
      ...confirmed(),
      midnightDirect: 'VERIFIED',
    }, requestId)).toThrow()
  })

  it('preserves request integrity failure', () => {
    const result = decodeRequestEvidence({
      ...confirmed(),
      requestIntegrity: 'FAILED',
    }, requestId)

    expect(result.requestIntegrity).toBe('Failed')
  })
})
