import type { ApiClient } from './apiClient'

export const CREDENTIAL_STATUSES = [
  'NOT_PROVISIONED',
  'INELIGIBLE',
  'REVOKED',
  'EXPIRED',
  'FAILED',
  'READY',
] as const

export type CredentialStatus =
  typeof CREDENTIAL_STATUSES[number]

export interface CredentialStatusResponse {
  readonly memberId: string
  readonly status: CredentialStatus
  readonly ready: boolean
  readonly credentialId: string | null
  readonly credentialVersion: number | null
  readonly commitmentVersion: number | null
  readonly expiresAt: string | null
}

function invalid(): never {
  throw new Error('Invalid credential status response.')
}

function identifier(value: unknown): string {
  if (
    typeof value !== 'string' ||
    !/^[A-Za-z0-9_-]{1,128}$/.test(value)
  ) {
    return invalid()
  }

  return value
}

function version(value: unknown): number {
  if (
    typeof value !== 'number' ||
    !Number.isSafeInteger(value) ||
    value < 1
  ) {
    return invalid()
  }

  return value
}

function timestamp(value: unknown): string {
  if (typeof value !== 'string') {
    return invalid()
  }

  const match =
    /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?Z$/.exec(value)

  if (!match || match[0] !== value) {
    return invalid()
  }

  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const hour = Number(match[4])
  const minute = Number(match[5])
  const second = Number(match[6])

  if (
    year < 1 ||
    month < 1 ||
    month > 12 ||
    day < 1 ||
    hour > 23 ||
    minute > 59 ||
    second > 59
  ) {
    return invalid()
  }

  const leapYear =
    year % 4 === 0 &&
    (year % 100 !== 0 || year % 400 === 0)

  const daysPerMonth = [
    31,
    leapYear ? 29 : 28,
    31,
    30,
    31,
    30,
    31,
    31,
    30,
    31,
    30,
    31,
  ]

  const maximumDay = daysPerMonth[month - 1]

  if (
    maximumDay === undefined ||
    day > maximumDay ||
    !Number.isFinite(Date.parse(value))
  ) {
    return invalid()
  }

  return value
}

export function decodeCredentialStatus(
  value: unknown,
  expectedMemberId: string,
): CredentialStatusResponse {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    return invalid()
  }

  const record = value as Record<string, unknown>

  const fields = [
    'memberId',
    'status',
    'ready',
    'credentialId',
    'credentialVersion',
    'commitmentVersion',
    'expiresAt',
  ]

  if (
    Object.keys(record).length !== fields.length ||
    fields.some(
      field =>
        !Object.prototype.hasOwnProperty.call(record, field),
    )
  ) {
    return invalid()
  }

  const memberId = identifier(record.memberId)

  if (memberId !== identifier(expectedMemberId)) {
    return invalid()
  }

  if (
    typeof record.status !== 'string' ||
    !CREDENTIAL_STATUSES.includes(
      record.status as CredentialStatus,
    )
  ) {
    return invalid()
  }

  const status = record.status as CredentialStatus

  if (
    typeof record.ready !== 'boolean' ||
    record.ready !== (status === 'READY')
  ) {
    return invalid()
  }

  const absent =
    status === 'NOT_PROVISIONED' ||
    status === 'INELIGIBLE'

  if (absent) {
    if (
      record.credentialId !== null ||
      record.credentialVersion !== null ||
      record.commitmentVersion !== null ||
      record.expiresAt !== null
    ) {
      return invalid()
    }

    return {
      memberId,
      status,
      ready: false,
      credentialId: null,
      credentialVersion: null,
      commitmentVersion: null,
      expiresAt: null,
    }
  }

  const credentialId = identifier(record.credentialId)

  const credentialVersion = version(
    record.credentialVersion,
  )

  const commitmentVersion = version(
    record.commitmentVersion,
  )

  const expiresAt = timestamp(record.expiresAt)

  if (
    status === 'READY' &&
    commitmentVersion !== 1
  ) {
    return invalid()
  }

  return {
    memberId,
    status,
    ready: record.ready,
    credentialId,
    credentialVersion,
    commitmentVersion,
    expiresAt,
  }
}

export function createCredentialStatusService(
  client: ApiClient,
) {
  return {
    getStatus(
      circleId: string,
      memberId: string,
      signal?: AbortSignal,
    ) {
      const circle = identifier(circleId)
      const member = identifier(memberId)

      return client.request(
        `/api/midnight/credentials/${encodeURIComponent(circle)}/status`,
        value => decodeCredentialStatus(value, member),
        {
          method: 'GET',
          expectedStatus: 200,
          ...(signal ? { signal } : {}),
        },
      )
    },
  }
}
