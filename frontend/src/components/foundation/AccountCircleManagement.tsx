import {
  useEffect,
  useRef,
  useState,
} from 'react'

import {
  Users,
  Smartphone,
  ShieldCheck,
  ShieldAlert,
  RefreshCw,
  UserPlus,
  CheckCircle,
} from 'lucide-react'

import { Button } from '../ui/Button'
import { Card } from '../ui/Card'
import { Dialog } from '../ui/Dialog'
import { ConfirmationDialog } from '../ui/ConfirmationDialog'

import type {
  AccountFoundationService,
} from '../../services/accountFoundationApi'

import type {
  AccountDeviceService,
} from '../../services/accountDeviceApi'

import type {
  AccountFoundationIdentity,
  AccountCircleView,
  AccountCircleDevice,
  PendingMembershipApplication,
  PendingDeviceApproval,
  ApprovalDecision,
  AccountDeviceCompromiseResponse,
} from '../../types/accountFoundation'

import { ApiError } from '../../services/apiClient'

import './accountCircleManagement.css'

export type AccountCircleTab =
  | 'members'
  | 'devices'

export interface AccountCircleManagementProps {
  identity: AccountFoundationIdentity

  sessionSignal: AbortSignal

  foundationService: Pick<
    AccountFoundationService,
    'getCircle' |
    'getMembershipApplications' |
    'decideMembershipApplication'
  >

  deviceService: Pick<
    AccountDeviceService,
    'getPendingApprovals' |
    'decideDeviceApproval' |
    'reportCompromised'
  >

  tab: AccountCircleTab

  onTabChange: (
    tab: AccountCircleTab,
  ) => void

  onInvite: () => void
  onVerificationRules: () => void

  onSessionInvalidated: (
    result: AccountDeviceCompromiseResponse,
  ) => void

  onReconcileSession: () => void
}

interface CircleSnapshot {
  view: AccountCircleView
  applications: PendingMembershipApplication[]
  approvals: PendingDeviceApproval[]
}

type PendingAction =
  | {
      kind: 'membership'
      record: PendingMembershipApplication
      decision: ApprovalDecision
    }
  | {
      kind: 'device'
      record: PendingDeviceApproval
      decision: ApprovalDecision
    }
  | {
      kind: 'compromise'
      record: AccountCircleDevice
    }

function formatStatus(value: string): string {
  return value
    .toLowerCase()
    .split('_')
    .map(word =>
      word.charAt(0).toUpperCase() +
      word.slice(1),
    )
    .join(' ')
}

function formatDate(
  value: string | null,
): string {
  if (!value) {
    return 'Not recorded'
  }

  return new Date(value).toLocaleString()
}

function AccountStatus({
  value,
}: {
  value: string
}) {
  const tone =
    value === 'ACTIVE' ||
    value === 'TRUSTED'
      ? 'positive'
      : value === 'COMPROMISED' ||
          value === 'REVOKED' ||
          value === 'REMOVED' ||
          value === 'REJECTED'
        ? 'negative'
        : value === 'PENDING_APPROVAL' ||
            value === 'SUSPENDED'
          ? 'warning'
          : 'neutral'

  return (
    <span
      className={
        `account-circle-status account-circle-status--${tone}`
      }
    >
      {formatStatus(value)}
    </span>
  )
}

function operationError(
  failure: unknown,
): string {
  if (failure instanceof ApiError) {
    if (failure.info.status === 401) {
      return 'Your session is no longer available. Please check your session.'
    }

    if (failure.info.status === 403) {
      return 'You do not currently have permission to perform this action.'
    }

    if (failure.info.status === 409) {
      return 'The record has changed. Refresh the circle before making another decision.'
    }
  }

  return 'The operation could not be confirmed. Refresh authoritative circle information before trying again.'
}

function canReport(
  device: AccountCircleDevice,
  identity: AccountFoundationIdentity,
): boolean {
  return (
    device.userId === identity.userId &&
    device.isOwnDevice &&
    device.canReportCompromised &&
    device.deviceStatus !== 'COMPROMISED' &&
    device.deviceStatus !== 'REVOKED'
  )
}

function AccountCircleContent({
  identity,
  sessionSignal,
  foundationService,
  deviceService,
  tab,
  onTabChange,
  onInvite,
  onVerificationRules,
  onSessionInvalidated,
  onReconcileSession,
}: AccountCircleManagementProps) {
  const [snapshot, setSnapshot] =
    useState<CircleSnapshot | null>(null)

  const [revision, setRevision] =
    useState(0)

  const [loading, setLoading] =
    useState(true)

  const [error, setError] =
    useState('')

  const [notice, setNotice] =
    useState('')

  const [selection, setSelection] =
    useState<PendingAction | null>(null)

  const [mutating, setMutating] =
    useState(false)

  const [uncertain, setUncertain] =
    useState(false)

  const [sessionUncertain, setSessionUncertain] =
    useState(false)

  const [sessionEnded, setSessionEnded] =
    useState(sessionSignal.aborted)

  const [reported, setReported] =
    useState<AccountDeviceCompromiseResponse | null>(
      null,
    )

  const mutation =
    useRef<AbortController | null>(null)

  const circleId = identity.circleId

  useEffect(() => {
    const endSession = () => {
      mutation.current?.abort()
      setSnapshot(null)
      setSelection(null)
      setReported(null)
      setSessionEnded(true)
    }

    sessionSignal.addEventListener(
      'abort',
      endSession,
    )

    return () => {
      sessionSignal.removeEventListener(
        'abort',
        endSession,
      )

      mutation.current?.abort()
    }
  }, [sessionSignal])

  useEffect(() => {
    if (!circleId || sessionSignal.aborted) {
      return
    }

    const controller = new AbortController()

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    async function load() {
      try {
        const view =
          await foundationService.getCircle(
            circleId as string,
            signal,
          )

        if (
          view.currentMembership.userId !==
            identity.userId ||
          view.currentMembership.memberId !==
            identity.memberId
        ) {
          throw new Error(
            'Circle membership identity mismatch.',
          )
        }

        const [applications, approvals] =
          await Promise.all([
            view.permissions.canApproveMembership
              ? foundationService
                  .getMembershipApplications(
                    circleId as string,
                    signal,
                  )
                  .then(
                    result =>
                      result.pendingApplications,
                  )
              : Promise.resolve([]),

            view.permissions.canApproveDevices
              ? deviceService
                  .getPendingApprovals(
                    circleId as string,
                    signal,
                  )
                  .then(
                    result =>
                      result.pendingApprovals,
                  )
              : Promise.resolve([]),
          ])

        if (!signal.aborted) {
          setSnapshot({
            view,
            applications,
            approvals,
          })

          setError('')
          setUncertain(false)
        }
      } catch (failure) {
        if (!signal.aborted) {
          setSnapshot(null)
          setError(operationError(failure))
        }
      } finally {
        if (!signal.aborted) {
          setLoading(false)
        }
      }
    }

    void load()

    return () => controller.abort()
  }, [
    circleId,
    identity.userId,
    identity.memberId,
    foundationService,
    deviceService,
    sessionSignal,
    revision,
  ])

  const locked =
    loading ||
    mutating ||
    uncertain ||
    sessionUncertain ||
    sessionEnded ||
    sessionSignal.aborted

  function refresh() {
    if (
      mutation.current ||
      sessionUncertain ||
      sessionEnded ||
      sessionSignal.aborted
    ) {
      return
    }

    setSelection(null)
    setError('')
    setLoading(true)
    setSnapshot(null)

    setRevision(previous => previous + 1)
  }

  async function confirmAction() {
    if (
      !selection ||
      !snapshot ||
      !circleId ||
      locked ||
      mutation.current
    ) {
      return
    }

    const action = selection

    const controller = new AbortController()

    const signal = AbortSignal.any([
      controller.signal,
      sessionSignal,
    ])

    mutation.current = controller

    setMutating(true)
    setError('')
    setNotice('')

    try {
      if (action.kind === 'membership') {
        if (
          !snapshot.view.permissions
            .canApproveMembership ||
          (
            action.decision === 'APPROVE'
              ? !action.record.canApprove
              : !action.record.canReject
          )
        ) {
          throw new Error(
            'Membership decision not permitted.',
          )
        }

        await foundationService
          .decideMembershipApplication(
            circleId,
            action.record.applicationId,
            {
              decision: action.decision,
              expectedUpdatedAt:
                action.record.updatedAt,
            },
            signal,
          )

        if (!signal.aborted) {
          setNotice(
            'Membership decision recorded. Device trust is evaluated separately.',
          )
        }
      } else if (action.kind === 'device') {
        if (
          !snapshot.view.permissions
            .canApproveDevices ||
          !action.record.canDecide
        ) {
          throw new Error(
            'Device decision not permitted.',
          )
        }

        await deviceService
          .decideDeviceApproval(
            circleId,
            action.record.deviceId,
            {
              decision: action.decision,
              expectedUpdatedAt:
                action.record.updatedAt,
            },
            signal,
          )

        if (!signal.aborted) {
          setNotice(
            'Device approval decision recorded.',
          )
        }
      } else {
        if (!canReport(action.record, identity)) {
          throw new Error(
            'Device compromise report not permitted.',
          )
        }

        const result =
          await deviceService.reportCompromised(
            action.record.deviceId,
            identity.userId,
            identity.deviceId,
            signal,
          )

        if (signal.aborted) {
          return
        }

        if (result.sessionInvalidated) {
          setSnapshot(null)
          setSelection(null)
          setSessionEnded(true)

          onSessionInvalidated(result)

          return
        }

        setReported(result)
      }

      if (!signal.aborted) {
        setSelection(null)
        setSnapshot(null)
        setLoading(true)
        setRevision(previous => previous + 1)
      }
    } catch (failure) {
      if (!signal.aborted) {
        setSelection(null)
        setSnapshot(null)
        setError(operationError(failure))
        setUncertain(true)

        if (
          action.kind === 'compromise' &&
          action.record.deviceId ===
            identity.deviceId
        ) {
          setSessionUncertain(true)
        }
      }
    } finally {
      if (mutation.current === controller) {
        mutation.current = null
      }

      if (!signal.aborted) {
        setMutating(false)
      }
    }
  }

  if (
    sessionEnded ||
    sessionSignal.aborted
  ) {
    return (
      <Card>
        <h2>Session ended</h2>

        <p role="status">
          This account session is no longer
          available. Sign in again to continue.
        </p>
      </Card>
    )
  }

  if (!circleId) {
    return (
      <Card>
        <h2>No trusted circle</h2>

        <p>
          Complete circle onboarding
          before opening Circle Management.
        </p>
      </Card>
    )
  }

  const confirmationTitle =
    selection?.kind === 'compromise'
      ? 'Report Compromised Device'
      : selection?.decision === 'APPROVE'
        ? 'Confirm Approval'
        : 'Confirm Rejection'

  const confirmationDescription =
    selection?.kind === 'compromise'
      ? selection.record.deviceId ===
          identity.deviceId
        ? `Report ${selection.record.deviceName} as compromised? This will invalidate your current session.`
        : `Report ${selection.record.deviceName} as compromised? The device will lose verification access and affected sessions will be revoked.`
      : selection?.kind === 'membership'
        ? `${formatStatus(selection.decision)} the membership application from ${selection.record.fullName}?`
        : selection?.kind === 'device'
          ? `${formatStatus(selection.decision)} ${selection.record.deviceName} for this circle?`
          : ''

  return (
    <section
      className="account-circle-management"
      aria-labelledby="account-circle-heading"
    >
      <header className="account-circle-header">
        <div>
          <span className="account-circle-eyebrow">
            TRUSTED CIRCLE
          </span>

          <h1 id="account-circle-heading">
            Circle Management
          </h1>

          <p>
            Manage your circle members and
            registered devices.
          </p>
        </div>

        <Button
          variant="secondary"
          leadingIcon={<RefreshCw size={18} />}
          disabled={
            mutating ||
            loading ||
            sessionUncertain
          }
          onClick={refresh}
        >
          Refresh
        </Button>
      </header>

      {notice && (
        <div
          className="account-circle-notice"
          role="status"
        >
          {notice}
        </div>
      )}

      {error && (
        <div
          className="account-circle-error"
          role="alert"
        >
          <p>{error}</p>

          <Button
            variant="secondary"
            onClick={onReconcileSession}
          >
            Check session and onboarding status
          </Button>
        </div>
      )}

      {loading && (
        <Card>
          <p role="status">
            Loading circle information...
          </p>
        </Card>
      )}

      {!loading && snapshot && (
        <Card
          className="account-circle-main"
          padding="lg"
        >
          <div className="account-circle-header">
            <div>
              <span className="account-circle-eyebrow">
                TRUSTED CIRCLE
              </span>

              <h2>
                {snapshot.view.circle.circleName}
              </h2>

              <p>
                {snapshot.view.circle.description ||
                  'Your trusted circle members and devices.'}
              </p>
            </div>

            <div className="account-circle-stats">
              <div>
                <strong>
                  {
                    snapshot.view.members.filter(
                      item => item.status === 'ACTIVE',
                    ).length
                  }
                </strong>
                <small>Active members</small>
              </div>

              <div>
                <strong>
                  {
                    snapshot.view.devices.filter(
                      item =>
                        item.circleTrustStatus ===
                          'TRUSTED' &&
                        item.deviceStatus ===
                          'ACTIVE' &&
                        item.membershipStatus ===
                          'ACTIVE',
                    ).length
                  }
                </strong>
                <small>Trusted devices</small>
              </div>
            </div>
          </div>

          <nav
            className="account-circle-tabs"
            aria-label="Circle Management sections"
          >
            <Button
              variant={
                tab === 'members'
                  ? 'secondary'
                  : 'ghost'
              }
              aria-pressed={tab === 'members'}
              leadingIcon={<Users size={18} />}
              disabled={locked}
              onClick={() =>
                onTabChange('members')
              }
            >
              Members
            </Button>

            <Button
              variant={
                tab === 'devices'
                  ? 'secondary'
                  : 'ghost'
              }
              aria-pressed={tab === 'devices'}
              leadingIcon={
                <Smartphone size={18} />
              }
              disabled={locked}
              onClick={() =>
                onTabChange('devices')
              }
            >
              Devices
            </Button>

            <Button
              variant="ghost"
              leadingIcon={
                <ShieldCheck size={18} />
              }
              disabled={locked}
              onClick={onVerificationRules}
            >
              Verification Rules
            </Button>
          </nav>

          {tab === 'members' && (
            <section className="account-circle-section">
              <div className="account-circle-header">
                <div>
                  <h3>Circle members</h3>

                  <p>
                    Registered circle members
                    and their current roles.
                  </p>
                </div>

                {snapshot.view.permissions
                  .canInviteMembers && (
                  <Button
                    leadingIcon={
                      <UserPlus size={18} />
                    }
                    disabled={locked}
                    onClick={onInvite}
                  >
                    Invite Members
                  </Button>
                )}
              </div>

              {snapshot.view.members.length === 0 && (
                <p>No circle members available.</p>
              )}

              <div className="account-member-list">
                {snapshot.view.members.map(member => (
                  <Card
                    key={member.memberId}
                    className="account-member-row"
                    variant="subtle"
                  >
                    <span
                      className="account-member-avatar"
                      aria-hidden="true"
                    >
                      {
                        member.fullName
                          .charAt(0)
                          .toUpperCase()
                      }
                    </span>

                    <div className="account-member-details">
                      <strong>
                        {member.fullName}

                        {member.isCurrentUser && (
                          <span className="account-current-label">
                            You
                          </span>
                        )}
                      </strong>

                      <p>
                        {
                          member.roles
                            .map(formatStatus)
                            .join(', ') ||
                          'No assigned role'
                        }
                      </p>

                      <small>
                        Joined: {
                          formatDate(member.joinedAt)
                        }
                      </small>
                    </div>

                    <AccountStatus
                      value={member.status}
                    />
                  </Card>
                ))}
              </div>

              {snapshot.view.permissions
                .canApproveMembership && (
                <section className="account-circle-section">
                  <h3>Membership applications</h3>

                  {snapshot.applications.length === 0 && (
                    <p>
                      No pending membership
                      applications.
                    </p>
                  )}

                  {snapshot.applications.map(item => (
                    <Card
                      key={item.applicationId}
                      variant="subtle"
                      className="account-approval-card"
                    >
                      <div className="account-circle-header">
                        <strong>{item.fullName}</strong>

                        <AccountStatus
                          value={item.status}
                        />
                      </div>

                      <p>
                        Requested from {
                          item.deviceName
                        }
                      </p>

                      <small>
                        Device status: {
                          formatStatus(item.deviceStatus)
                        }
                      </small>

                      <small>
                        Submitted: {
                          formatDate(item.submittedAt)
                        }
                      </small>

                      <div className="account-circle-actions">
                        <Button
                          disabled={
                            locked ||
                            !item.canApprove
                          }
                          onClick={() =>
                            setSelection({
                              kind: 'membership',
                              record: item,
                              decision: 'APPROVE',
                            })
                          }
                        >
                          Approve
                        </Button>

                        <Button
                          variant="danger"
                          disabled={
                            locked ||
                            !item.canReject
                          }
                          onClick={() =>
                            setSelection({
                              kind: 'membership',
                              record: item,
                              decision: 'REJECT',
                            })
                          }
                        >
                          Reject
                        </Button>
                      </div>
                    </Card>
                  ))}
                </section>
              )}
            </section>
          )}

          {tab === 'devices' && (
            <section className="account-circle-section">
              <h3>Registered devices</h3>

              <p>
                Device registration and circle
                trust are separate security checks.
              </p>

              {snapshot.view.devices.length === 0 && (
                <p>No registered devices available.</p>
              )}

              <div className="account-device-grid">
                {snapshot.view.devices.map(device => (
                  <Card
                    key={device.deviceId}
                    variant="subtle"
                    className="account-device-card"
                  >
                    <div className="account-circle-header">
                      <div className="account-device-heading">
                        <span
                          className="account-member-avatar"
                          aria-hidden="true"
                        >
                          <Smartphone size={24} />
                        </span>

                        <div>
                          <strong>
                            {device.deviceName}
                          </strong>

                          <p>{device.fullName}</p>
                        </div>
                      </div>

                      <AccountStatus
                        value={device.circleTrustStatus}
                      />
                    </div>

                    {device.isCurrentDevice && (
                      <small>
                        Current device
                      </small>
                    )}

                    <dl className="account-device-facts">
                      <dt>Device type</dt>
                      <dd>
                        {
                          formatStatus(
                            device.deviceType,
                          )
                        }
                      </dd>

                      <dt>Device status</dt>
                      <dd>
                        <AccountStatus
                          value={device.deviceStatus}
                        />
                      </dd>

                      <dt>Membership</dt>
                      <dd>
                        <AccountStatus
                          value={device.membershipStatus}
                        />
                      </dd>

                      <dt>Registered</dt>
                      <dd>
                        {formatDate(device.createdAt)}
                      </dd>

                      <dt>Last seen</dt>
                      <dd>
                        {formatDate(device.lastUsed)}
                      </dd>

                      {device.compromisedAt && (
                        <>
                          <dt>Compromised</dt>
                          <dd>
                            {
                              formatDate(
                                device.compromisedAt,
                              )
                            }
                          </dd>
                        </>
                      )}
                    </dl>

                    {canReport(device, identity) && (
                      <Button
                        variant="danger"
                        fullWidth
                        leadingIcon={
                          <ShieldAlert size={18} />
                        }
                        disabled={locked}
                        onClick={() =>
                          setSelection({
                            kind: 'compromise',
                            record: device,
                          })
                        }
                      >
                        Report Compromised
                      </Button>
                    )}
                  </Card>
                ))}
              </div>

              {snapshot.view.permissions
                .canApproveDevices && (
                <section className="account-circle-section">
                  <h3>Pending device approvals</h3>

                  {snapshot.approvals.length === 0 && (
                    <p>
                      No pending device approvals.
                    </p>
                  )}

                  {snapshot.approvals.map(item => (
                    <Card
                      key={item.deviceId}
                      variant="subtle"
                      className="account-approval-card"
                    >
                      <div className="account-circle-header">
                        <strong>{item.deviceName}</strong>

                        <AccountStatus
                          value={item.status}
                        />
                      </div>

                      <p>Owner: {item.fullName}</p>

                      <small>
                        Device status: {
                          formatStatus(item.deviceStatus)
                        }
                      </small>

                      <small>
                        Requested: {
                          formatDate(item.requestedAt)
                        }
                      </small>

                      <div className="account-circle-actions">
                        <Button
                          disabled={
                            locked ||
                            !item.canDecide
                          }
                          onClick={() =>
                            setSelection({
                              kind: 'device',
                              record: item,
                              decision: 'APPROVE',
                            })
                          }
                        >
                          Approve Device
                        </Button>

                        <Button
                          variant="danger"
                          disabled={
                            locked ||
                            !item.canDecide
                          }
                          onClick={() =>
                            setSelection({
                              kind: 'device',
                              record: item,
                              decision: 'REJECT',
                            })
                          }
                        >
                          Reject
                        </Button>
                      </div>
                    </Card>
                  ))}
                </section>
              )}
            </section>
          )}
        </Card>
      )}

      <ConfirmationDialog
        open={selection !== null}
        title={confirmationTitle}
        description={confirmationDescription}
        confirmLabel={
          selection?.kind === 'compromise'
            ? 'Report Compromised'
            : 'Confirm Decision'
        }
        variant={
          selection?.kind === 'compromise' ||
          selection?.decision === 'REJECT'
            ? 'danger'
            : 'primary'
        }
        loading={mutating}
        onConfirm={() => {
          void confirmAction()
        }}
        onCancel={() => {
          if (!mutation.current) {
            setSelection(null)
          }
        }}
      />

      <Dialog
        open={reported !== null}
        title="Device Reported"
        description={
          reported
            ? `${reported.device.deviceName} is recorded as compromised.`
            : ''
        }
        onClose={() => setReported(null)}
        actions={
          <Button
            onClick={() => setReported(null)}
          >
            Done
          </Button>
        }
      >
        {reported && (
          <div className="account-report-result">
            <CheckCircle
              size={44}
              aria-hidden="true"
            />

            <p role="status">
              Device compromise recorded.
            </p>

            <p>
              Affected sessions revoked: {
                reported.revokedSessions
              }
            </p>

            <p>
              Previously accepted evidence
              remains subject to historical
              verification.
            </p>
          </div>
        )}
      </Dialog>
    </section>
  )
}

export function AccountCircleManagement(
  props: AccountCircleManagementProps,
) {
  const { identity } = props

  return (
    <AccountCircleContent
      key={[
        identity.userId,
        identity.deviceId,
        identity.circleId,
        identity.memberId,
      ].join(':')}
      {...props}
    />
  )
}
