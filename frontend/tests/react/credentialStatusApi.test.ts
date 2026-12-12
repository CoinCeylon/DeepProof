import { describe, expect, it, vi } from 'vitest'

import {
  decodeCredentialStatus,
  createCredentialStatusService,
} from '../../src/services/credentialStatusApi'

import type { ApiClient } from '../../src/services/apiClient'

const memberId = 'member_test'

const ready = {
  memberId,
  status: 'READY',
  ready: true,
  credentialId: 'credential_test',
  credentialVersion: 1,
  commitmentVersion: 1,
  expiresAt: '2027-12-08T00:00:00.000001Z',
}

describe('Credential status decoder', () => {
  it('accepts a valid ready credential', () => {
    expect(
      decodeCredentialStatus(ready, memberId),
    ).toEqual(ready)
  })

  it.each(['REVOKED', 'EXPIRED', 'FAILED'])(
    'accepts non-ready credential status %s',
    status => {
      const response = {
        ...ready,
        status,
        ready: false,
      }

      expect(
        decodeCredentialStatus(response, memberId),
      ).toEqual(response)
    },
  )

  it.each(['NOT_PROVISIONED', 'INELIGIBLE'])(
    'accepts absent credential status %s',
    status => {
      const response = {
        memberId,
        status,
        ready: false,
        credentialId: null,
        credentialVersion: null,
        commitmentVersion: null,
        expiresAt: null,
      }

      expect(
        decodeCredentialStatus(response, memberId),
      ).toEqual(response)
    },
  )

  it.each([
    null,
    undefined,
    [],
    {},
    'READY',
    123,
  ])('rejects malformed response %s', response => {
    expect(() =>
      decodeCredentialStatus(response, memberId),
    ).toThrow()
  })

  it.each([
    { memberId: 'member_other' },
    { memberId: '' },
    { status: 'UNKNOWN' },
    { status: 'REVOKED' },
    { status: 'EXPIRED' },
    { ready: false },
    { ready: 'true' },
    { credentialId: null },
    { credentialId: '../credential' },
    { credentialVersion: 0 },
    { credentialVersion: -1 },
    { credentialVersion: 1.5 },
    { credentialVersion: '1' },
    { commitmentVersion: 0 },
    { commitmentVersion: 2 },
    { expiresAt: null },
    { expiresAt: 'invalid' },
    { expiresAt: '2027-12-08' },
    { unexpectedField: true },
  ])('rejects invalid credential data %j', change => {
    expect(() =>
      decodeCredentialStatus(
        { ...ready, ...change },
        memberId,
      ),
    ).toThrow()
  })

  it.each(Object.keys(ready))(
    'rejects missing field %s',
    field => {
      const response: Record<string, unknown> = {
        ...ready,
      }

      delete response[field]

      expect(() =>
        decodeCredentialStatus(response, memberId),
      ).toThrow()
    },
  )

  it.each(['NOT_PROVISIONED', 'INELIGIBLE'])(
    'rejects inconsistent absent status %s',
    status => {
      expect(() =>
        decodeCredentialStatus(
          {
            ...ready,
            status,
            ready: false,
          },
          memberId,
        ),
      ).toThrow()
    },
  )

  it('rejects an impossible calendar date', () => {
    expect(() =>
      decodeCredentialStatus(
        {
          ...ready,
          expiresAt: '2027-02-30T00:00:00Z',
        },
        memberId,
      ),
    ).toThrow()
  })
})

describe('Credential status API', () => {
  function setup() {
    const request = vi.fn(
      async (_path, decode) => decode(ready),
    )

    const service = createCredentialStatusService(
      { request } as unknown as ApiClient,
    )

    return { service, request }
  }

  it('uses the correct authenticated GET endpoint', async () => {
    const { service, request } = setup()

    const controller = new AbortController()

    await expect(
      service.getStatus(
        'circle_test',
        memberId,
        controller.signal,
      ),
    ).resolves.toEqual(ready)

    expect(request).toHaveBeenCalledTimes(1)

    expect(request).toHaveBeenCalledWith(
      '/api/midnight/credentials/circle_test/status',
      expect.any(Function),
      expect.objectContaining({
        method: 'GET',
        expectedStatus: 200,
        signal: controller.signal,
      }),
    )
  })

  it.each([
    '',
    ' ',
    '../circle',
    'circle/other',
    'circle?query',
    'circle#fragment',
    'circle%2Fother',
    'a'.repeat(129),
  ])('rejects invalid circle identifier %s', circle => {
    const { service, request } = setup()

    expect(() =>
      service.getStatus(circle, memberId),
    ).toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it('rejects an invalid membership identifier', () => {
    const { service, request } = setup()

    expect(() =>
      service.getStatus('circle_test', '../member'),
    ).toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it.each([401, 403, 409, 429, 503])(
    'propagates HTTP %s without retry',
    async status => {
      const { service, request } = setup()

      const error = Object.assign(
        new Error('Credential request failed'),
        { status },
      )

      request.mockRejectedValue(error)

      await expect(
        service.getStatus('circle_test', memberId),
      ).rejects.toBe(error)

      expect(request).toHaveBeenCalledTimes(1)
    },
  )
})

describe('Strict credential timestamp boundaries', () => {
  it.each([
    '2027-02-29T00:00:00Z',
    '2027-02-30T00:00:00Z',
    '2027-04-31T00:00:00Z',
    '2027-06-31T00:00:00Z',
    '2027-13-01T00:00:00Z',
    '2027-00-01T00:00:00Z',
    '2027-01-00T00:00:00Z',
    '2027-01-32T00:00:00Z',
    '2027-12-08T24:00:00Z',
    '2027-12-08T00:60:00Z',
    '2027-12-08T00:00:60Z',
    '1900-02-29T00:00:00Z',
    '2100-02-29T00:00:00Z',
    '0000-01-01T00:00:00Z',
    '2027-12-08T00:00:00+00:00',
    '2027-12-08T00:00:00.1234567Z',
    '2027-12-08T00:00:00Z\n',
  ])('rejects invalid UTC timestamp %s', expiresAt => {
    expect(() =>
      decodeCredentialStatus(
        { ...ready, expiresAt },
        memberId,
      ),
    ).toThrow()
  })

  it.each([
    '2028-02-29T00:00:00Z',
    '2000-02-29T00:00:00Z',
    '2027-02-28T23:59:59Z',
    '2027-04-30T00:00:00Z',
    '2027-12-31T23:59:59.999999Z',
    '2027-12-08T00:00:00.1Z',
    '2027-12-08T00:00:00.000001Z',
  ])('accepts valid UTC timestamp %s', expiresAt => {
    expect(
      decodeCredentialStatus(
        { ...ready, expiresAt },
        memberId,
      ).expiresAt,
    ).toBe(expiresAt)
  })
})
