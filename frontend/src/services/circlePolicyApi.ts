export interface CirclePolicy {
  readonly circleId: string
  readonly circleName: string
  readonly policyVersion: number

  readonly membership: {
    readonly eligibleStatus: string
  }

  readonly corroboration: {
    readonly requiredCount: number
    readonly distinctMembersOnly: boolean
    readonly requesterAllowed: boolean
    readonly expectedSenderAllowed: boolean
    readonly requiredRole: string
    readonly requiredPermission: string
    readonly conflictRule: string
  }

  readonly timing: {
    readonly corroborationUnlockMinutes: number
    readonly requestExpiryMinutes: number
    readonly earlyCorroborationAllowed: boolean
    readonly sharedClockRequired: boolean
  }

  readonly proof: {
    readonly midnightRequired: boolean
    readonly failClosed: boolean
    readonly verificationMode: string
  }
}

function invalidPolicy(): never {
  throw new Error('Invalid current circle policy response')
}

function record(
  value: unknown,
  keys: readonly string[],
): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value)
  ) {
    return invalidPolicy()
  }

  const result = value as Record<string, unknown>

  if (
    Object.keys(result).length !== keys.length ||
    !keys.every((key) =>
      Object.prototype.hasOwnProperty.call(result, key),
    )
  ) {
    return invalidPolicy()
  }

  return result
}

function stringValue(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.length === 0 ||
    value.length > 1024 ||
    value.trim() !== value
  ) {
    return invalidPolicy()
  }

  return value
}

function integerValue(
  value: unknown,
  minimum: number,
): number {
  if (
    typeof value !== 'number' ||
    !Number.isSafeInteger(value) ||
    value < minimum
  ) {
    return invalidPolicy()
  }

  return value
}

function booleanValue(value: unknown): boolean {
  if (typeof value !== 'boolean') {
    return invalidPolicy()
  }

  return value
}

export function decodeCirclePolicy(
  value: unknown,
  expectedCircleId: string,
): CirclePolicy {
  const root = record(value, [
    'circleId',
    'circleName',
    'policyVersion',
    'membership',
    'corroboration',
    'timing',
    'proof',
  ])

  const circleId = stringValue(root.circleId)

  if (circleId !== expectedCircleId) {
    return invalidPolicy()
  }

  const membership = record(root.membership, [
    'eligibleStatus',
  ])

  const corroboration = record(root.corroboration, [
    'requiredCount',
    'distinctMembersOnly',
    'requesterAllowed',
    'expectedSenderAllowed',
    'requiredRole',
    'requiredPermission',
    'conflictRule',
  ])

  const timing = record(root.timing, [
    'corroborationUnlockMinutes',
    'requestExpiryMinutes',
    'earlyCorroborationAllowed',
    'sharedClockRequired',
  ])

  const proof = record(root.proof, [
    'midnightRequired',
    'failClosed',
    'verificationMode',
  ])

  const unlock = integerValue(
    timing.corroborationUnlockMinutes,
    0,
  )

  const expiry = integerValue(
    timing.requestExpiryMinutes,
    1,
  )

  if (unlock >= expiry) {
    return invalidPolicy()
  }

  return Object.freeze({
    circleId,
    circleName: stringValue(root.circleName),
    policyVersion: integerValue(root.policyVersion, 1),

    membership: Object.freeze({
      eligibleStatus: stringValue(
        membership.eligibleStatus,
      ),
    }),

    corroboration: Object.freeze({
      requiredCount: integerValue(
        corroboration.requiredCount,
        1,
      ),
      distinctMembersOnly: booleanValue(
        corroboration.distinctMembersOnly,
      ),
      requesterAllowed: booleanValue(
        corroboration.requesterAllowed,
      ),
      expectedSenderAllowed: booleanValue(
        corroboration.expectedSenderAllowed,
      ),
      requiredRole: stringValue(
        corroboration.requiredRole,
      ),
      requiredPermission: stringValue(
        corroboration.requiredPermission,
      ),
      conflictRule: stringValue(
        corroboration.conflictRule,
      ),
    }),

    timing: Object.freeze({
      corroborationUnlockMinutes: unlock,
      requestExpiryMinutes: expiry,
      earlyCorroborationAllowed: booleanValue(
        timing.earlyCorroborationAllowed,
      ),
      sharedClockRequired: booleanValue(
        timing.sharedClockRequired,
      ),
    }),

    proof: Object.freeze({
      midnightRequired: booleanValue(
        proof.midnightRequired,
      ),
      failClosed: booleanValue(proof.failClosed),
      verificationMode: stringValue(
        proof.verificationMode,
      ),
    }),
  })
}

export interface CirclePolicyClient {
  request<T>(
    path: string,
    decode: (value: unknown) => T,
    options: {
      method: 'GET'
      authenticated: true
      expectedStatus: 200
      signal?: AbortSignal
    },
  ): Promise<T>
}

export async function getCurrentCirclePolicy(
  client: CirclePolicyClient,
  circleId: string,
  signal?: AbortSignal,
): Promise<CirclePolicy> {
  stringValue(circleId)

  signal?.throwIfAborted()

  const result = await client.request(
    `/api/circles/${encodeURIComponent(circleId)}/policy`,
    (value) => decodeCirclePolicy(value, circleId),
    {
      method: 'GET',
      authenticated: true,
      expectedStatus: 200,
      ...(signal === undefined ? {} : { signal }),
    },
  )

  signal?.throwIfAborted()

  return result
}
