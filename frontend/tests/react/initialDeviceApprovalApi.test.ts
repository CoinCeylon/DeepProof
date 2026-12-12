import { describe, expect, it, vi } from 'vitest'

import { createAccountDeviceService } from '../../src/services/accountDeviceApi'
import type { ApiClient } from '../../src/services/apiClient'

function setup() {
  const request = vi.fn()
  const client = { request } as unknown as ApiClient

  return {
    request,
    service: createAccountDeviceService(client),
  }
}

describe('Initial device approval API', () => {
  it('uses the protected initial-only endpoint', async () => {
    const { service, request } = setup()

    await service.requestInitialDeviceApproval(
      'circle_test',
      'device_test',
    )

    expect(request).toHaveBeenCalledTimes(1)

    expect(request).toHaveBeenCalledWith(
      '/api/circles/circle_test/devices/initial-approval-request',
      expect.any(Function),
      expect.objectContaining({
        method: 'POST',
        expectedStatus: 200,
      }),
    )
  })

  it('preserves the existing manual approval endpoint', async () => {
    const { service, request } = setup()

    await service.requestDeviceApproval(
      'circle_test',
      'device_test',
    )

    expect(request).toHaveBeenCalledTimes(1)

    expect(request).toHaveBeenCalledWith(
      '/api/circles/circle_test/devices/approval-request',
      expect.any(Function),
      expect.objectContaining({
        method: 'POST',
        expectedStatus: 200,
      }),
    )
  })

  it('forwards the session cancellation signal', async () => {
    const { service, request } = setup()
    const controller = new AbortController()

    await service.requestInitialDeviceApproval(
      'circle_test',
      'device_test',
      controller.signal,
    )

    expect(request).toHaveBeenCalledWith(
      expect.any(String),
      expect.any(Function),
      expect.objectContaining({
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
  ])('rejects invalid circle identifier %s', async (id) => {
    const { service, request } = setup()

    await expect(
      service.requestInitialDeviceApproval(id, 'device_test'),
    ).rejects.toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it.each([
    '',
    ' ',
    '../device',
    'device/other',
    'device?query',
    'device#fragment',
    'device%2Fother',
    'a'.repeat(129),
  ])('rejects invalid device identifier %s', async (id) => {
    const { service, request } = setup()

    await expect(
      service.requestInitialDeviceApproval('circle_test', id),
    ).rejects.toThrow()

    expect(request).not.toHaveBeenCalled()
  })

  it.each([401, 403, 409, 429, 503])(
    'propagates HTTP %s without retrying',
    async (status) => {
      const { service, request } = setup()
      const error = Object.assign(
        new Error('Request rejected'),
        { status },
      )

      request.mockRejectedValue(error)

      await expect(
        service.requestInitialDeviceApproval(
          'circle_test',
          'device_test',
        ),
      ).rejects.toBe(error)

      expect(request).toHaveBeenCalledTimes(1)
    },
  )

  it('does not retry after an uncertain network failure', async () => {
    const { service, request } = setup()

    request.mockRejectedValue(
      new Error('Network unavailable'),
    )

    await expect(
      service.requestInitialDeviceApproval(
        'circle_test',
        'device_test',
      ),
    ).rejects.toThrow('Network unavailable')

    expect(request).toHaveBeenCalledTimes(1)
  })

  it.each([null, undefined, [], {}, 'invalid', 123])(
    'rejects malformed approval response %s',
    async (response) => {
      const { service, request } = setup()

      request.mockImplementation(
        (_path, decode) => decode(response),
      )

      await expect(
        service.requestInitialDeviceApproval(
          'circle_test',
          'device_test',
        ),
      ).rejects.toThrow()

      expect(request).toHaveBeenCalledTimes(1)
    },
  )
})
