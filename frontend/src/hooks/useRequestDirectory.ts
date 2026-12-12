import { useEffect, useLayoutEffect, useMemo, useState } from 'react'

import { useAuth } from './useAuth'
import { createAccountFoundationService } from '../services/accountFoundationApi'

type Directory = Awaited<
  ReturnType<ReturnType<typeof createAccountFoundationService>['getCircle']>
>

interface Snapshot {
  scope: string
  signal: AbortSignal
  revision: number
  service: ReturnType<typeof createAccountFoundationService>
  directory: Directory
}

export function useRequestDirectory() {
  const {
    identity,
    status,
    isAuthenticated,
    sessionVersion,
    sessionSignal,
    apiClient,
  } = useAuth()

  const account =
    identity !== null && identity.simulated === false
      ? identity
      : null

  const circleId = account?.circleId
  const userId = account?.userId
  const memberId = account?.memberId
  const deviceId = account?.deviceId

  const enabled =
    status === 'authenticated' &&
    isAuthenticated &&
    account !== null &&
    account.membershipStatus === 'ACTIVE' &&
    account.deviceStatus === 'ACTIVE' &&
    account.circleTrustStatus === 'TRUSTED' &&
    account.verificationAccessGranted === true &&
    Boolean(circleId && userId && memberId && deviceId) &&
    !sessionSignal.aborted

  const scope = JSON.stringify([
    sessionVersion,
    userId,
    deviceId,
    circleId,
    memberId,
  ])

  const service = useMemo(
    () => createAccountFoundationService(apiClient),
    [apiClient],
  )

  const [snapshot, setSnapshot] =
    useState<Snapshot | null>(null)

  const [revision, setRevision] = useState(0)

  useLayoutEffect(() => {
    setSnapshot(null)
  }, [enabled, scope, sessionSignal, service, revision])

  useEffect(() => {
    if (!enabled || !circleId || !userId || !memberId) {
      return
    }

    const controller = new AbortController()

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    void service.getCircle(circleId, signal)
      .then(directory => {
        signal.throwIfAborted()

        if (
          directory.circle.circleId !== circleId ||
          directory.currentMembership.userId !== userId ||
          directory.currentMembership.memberId !== memberId ||
          directory.currentMembership.circleId !== circleId ||
          directory.currentMembership.status !== 'ACTIVE'
        ) {
          throw new Error('Request directory identity mismatch.')
        }

        const seen = new Set<string>()

        for (const member of directory.members) {
          if (
            member.circleId !== circleId ||
            seen.has(member.userId) ||
            !member.fullName.trim()
          ) {
            throw new Error('Invalid request directory member.')
          }

          seen.add(member.userId)
        }

        const seenDevices = new Set<string>()

        for (const device of directory.devices) {
          if (
            seenDevices.has(device.deviceId) ||
            !device.deviceName.trim()
          ) {
            throw new Error('Invalid request directory device.')
          }

          seenDevices.add(device.deviceId)
        }

        signal.throwIfAborted()

        setSnapshot({
          scope,
          signal: sessionSignal,
          revision,
          service,
          directory,
        })
      })
      .catch(() => {
        if (!signal.aborted) {
          setSnapshot(null)
        }
      })

    return () => controller.abort()
  }, [
    enabled,
    circleId,
    userId,
    memberId,
    scope,
    sessionSignal,
    service,
    revision,
  ])

  const directory =
    enabled &&
    snapshot?.scope === scope &&
    snapshot.signal === sessionSignal &&
    snapshot.revision === revision &&
    snapshot.service === service &&
    !sessionSignal.aborted
      ? snapshot.directory
      : null

  function resolveMemberName(
    requestCircleId: string,
    requestUserId: string,
  ): string {
    if (
      directory === null ||
      directory.circle.circleId !== requestCircleId
    ) {
      return 'Name unavailable'
    }

    return directory.members.find(
      member => member.userId === requestUserId,
    )?.fullName ?? 'Name unavailable'
  }

  function resolveCircleName(
    requestCircleId: string,
  ): string {
    return directory?.circle.circleId === requestCircleId
      ? directory.circle.circleName
      : 'Circle name unavailable'
  }

  function resolveCurrentDeviceName(
    requestedDeviceId: string,
  ): string {
    if (
      directory === null ||
      !deviceId ||
      requestedDeviceId !== deviceId ||
      !userId ||
      !memberId ||
      sessionSignal.aborted
    ) {
      return 'Device name unavailable'
    }

    const matches = directory.devices.filter(
      device =>
        device.deviceId === requestedDeviceId &&
        device.userId === userId &&
        device.memberId === memberId &&
        device.isOwnDevice === true &&
        device.isCurrentDevice === true,
    )

    return matches.length === 1
      ? matches[0]!.deviceName
      : 'Device name unavailable'
  }

  function refresh() {
    setRevision(value => value + 1)
  }

  return {
    ready: directory !== null,
    resolveMemberName,
    resolveCircleName,
    resolveCurrentDeviceName,
    refresh,
  }
}

export type RequestDirectory =
  ReturnType<typeof useRequestDirectory>