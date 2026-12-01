import {
  Smartphone,
  Tablet,
  ShieldCheck,
  ShieldAlert,
  Users,
  Shield,
  TriangleAlert,
} from 'lucide-react';



import type {
  CircleDevice,
  CircleMember,
  CircleView,
} from '../../types/foundation';

export type CircleTab = 'members' | 'devices' | 'rules';

interface CircleManagementProps {
  tab: CircleTab;
  onTabChange: (tab: CircleTab) => void;
  view: CircleView;
  locked: boolean;
  onReportDevice: (device: CircleDevice) => void;
  onOpenRules?: () => void;
}

function formatDate(value: string | null) {
  if (!value) {
    return 'Not recorded';
  }

  return value
    .replace('T', ' ')
    .replace('Z', ' UTC');
}

function formatLabel(value: string) {
  return value
    .replaceAll('_', ' ')
    .toLowerCase()
    .replace(/\b\w/g, character =>
      character.toUpperCase()
    );
}

function memberInitials(name: string) {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map(part => part.charAt(0).toUpperCase())
    .join('');
}

function memberRole(member: CircleMember) {
  if (member.roles.includes('CIRCLE_ADMIN')) {
    return 'Circle Administrator';
  }

  if (member.roles.includes('CORROBORATOR')) {
    return 'Corroborator';
  }

  return member.roles.length
    ? member.roles.map(formatLabel).join(', ')
    : 'No assigned role';
}

function MemberCard({
  member,
  currentUserId,
}: {
  member: CircleMember;
  currentUserId: string;
}) {
  const isCurrentUser =
    member.userId === currentUserId;

  return (
    <article className="dp-member-card">

      <div
        className="dp-avatar"
        aria-hidden="true"
      >
        {memberInitials(member.fullName)}
      </div>

      <div className="dp-member-info">

        <div className="dp-member-name">
          <h3>{member.fullName}</h3>

          {isCurrentUser && (
            <span className="dp-you">
              You
            </span>
          )}
        </div>

        <p className="dp-member-role">
          {memberRole(member)}
        </p>

        <p className="dp-member-detail">
          Joined: {formatDate(member.joinedAt)}
        </p>

      </div>

      <span
        className={
          member.status === 'ACTIVE'
            ? 'dp-tag dp-good'
            : 'dp-tag'
        }
      >
        {formatLabel(member.status)}
      </span>

    </article>
  );
}

function DeviceIcon({
  deviceType,
}: {
  deviceType: string;
}) {
  const Icon = deviceType
    .toLowerCase()
    .includes('tablet')
    ? Tablet
    : Smartphone;

  return (
    <Icon
      size={26}
      strokeWidth={1.7}
      aria-hidden="true"
    />
  );
}

function DeviceCard({
  device,
  view,
  locked,
  onReportDevice,
}: {
  device: CircleDevice;
  view: CircleView;
  locked: boolean;
  onReportDevice: (device: CircleDevice) => void;
}) {
  const isOwner =
    device.ownerId === view.currentUserId;

  const isCurrentDevice =
    device.deviceId === view.currentDeviceId;

  const canReport =
    isOwner &&
    ['ACTIVE', 'SUSPENDED'].includes(device.status);

  const trustLabel = device.trustedNow
    ? 'Trusted'
    : device.status === 'ACTIVE'
      ? 'Not currently trusted'
      : formatLabel(device.status);

  return (
    <article className="dp-device-card">

      <div className="dp-device-header">

        <div className="dp-device-icon">
          <DeviceIcon
            deviceType={device.deviceType}
          />
        </div>

        <div className="dp-device-info">

          <h3>{device.deviceName}</h3>

          <p>{device.ownerName}</p>

          {isCurrentDevice && (
            <span className="dp-current-device">
              Current device
            </span>
          )}

        </div>

        <span
          className={`dp-tag ${
            device.trustedNow
              ? 'dp-good'
              : 'dp-bad'
          }`}
        >
          {device.trustedNow
            ? <ShieldCheck className="dp-inline-icon" aria-hidden="true" />
            : <ShieldAlert className="dp-inline-icon" aria-hidden="true" />}
          {trustLabel}
        </span>

      </div>

      <dl className="dp-device-details">

        <dt>Device type</dt>
        <dd>{formatLabel(device.deviceType)}</dd>

        <dt>Registered</dt>
        <dd>{formatDate(device.registeredAt)}</dd>

        <dt>Last seen</dt>
        <dd>{formatDate(device.lastUsed)}</dd>

        {device.compromisedAt && (
          <>
            <dt>Reported at</dt>
            <dd>
              {formatDate(device.compromisedAt)}
            </dd>
          </>
        )}

      </dl>

      {canReport && (
        <button
          type="button"
          className="dp-report-button"
          disabled={locked}
          onClick={() => onReportDevice(device)}
        >
          <ShieldAlert className="dp-inline-icon" aria-hidden="true" />
          Report compromised
        </button>
      )}

      {device.status === 'COMPROMISED' && (
        <div className="dp-compromised-notice">
          <TriangleAlert className="dp-inline-icon" aria-hidden="true" />
          This device is no longer eligible
          for future trusted signing.
          Previously recorded evidence remains
          subject to historical verification.
        </div>
      )}

    </article>
  );
}

export function CircleManagement({
  tab,
  onTabChange,
  view,
  locked,
  onReportDevice,
  onOpenRules,
}: CircleManagementProps) {



  const trustedDevices =
    view.devices.filter(
      device => device.trustedNow
    ).length;

  return (
    <section
      className="dp-card dp-circle"
      aria-label="Circle Management"
    >

      <header className="dp-circle-summary">

        <div>

          <p className="dp-eyebrow">
            TRUSTED CIRCLE
          </p>

          <h2>{view.circleName}</h2>

          <p>
            Manage your circle members,
            devices and verification rules.
          </p>

        </div>

        <div className="dp-circle-counts">

          <div>
            <strong>
              {view.members.length}
            </strong>
            <span>Members</span>
          </div>

          <div>
            <strong>
              {trustedDevices}
            </strong>
            <span>Trusted devices</span>
          </div>

        </div>

      </header>

      <nav
        className="dp-circle-tabs"
        aria-label="Circle sections"
      >

        <button
          type="button"
          aria-pressed={tab === 'members'}
          disabled={locked}
          onClick={() => onTabChange('members')}
        >
          <Users className="dp-inline-icon" aria-hidden="true" />
          Members
        </button>

        <button
          type="button"
          aria-pressed={tab === 'devices'}
          disabled={locked}
          onClick={() => onTabChange('devices')}
        >
          <Smartphone className="dp-inline-icon" aria-hidden="true" />
          Devices
        </button>

        <button
          type="button"
          aria-pressed={tab === 'rules'}
          disabled={locked}
          onClick={() => onTabChange('rules')}
        >
          <Shield className="dp-inline-icon" aria-hidden="true" />
          Verification Rules
        </button>

      </nav>

      {tab === 'members' && (

        <section className="dp-circle-content">

          <h3>Circle members</h3>

          <p className="dp-muted">
            View registered circle members
            and their current roles.
          </p>

          <div className="dp-member-list">

            {view.members.map(member => (
              <MemberCard
                key={member.memberId}
                member={member}
                currentUserId={view.currentUserId}
              />
            ))}

            {view.members.length === 0 && (
              <p>No membership records found.</p>
            )}

          </div>

        </section>

      )}

      {tab === 'devices' && (

        <section className="dp-circle-content">

          <h3>Registered devices</h3>

          <p className="dp-muted">
            Only the owner of a device
            can report it as compromised.
          </p>

          <div className="dp-device-grid">

            {view.devices.map(device => (
              <DeviceCard
                key={device.deviceId}
                device={device}
                view={view}
                locked={locked}
                onReportDevice={onReportDevice}
              />
            ))}

            {view.devices.length === 0 && (
              <p>No registered devices.</p>
            )}

          </div>

        </section>

      )}

      {tab === 'rules' && (

        <section className="dp-circle-content">

          <h3>Verification Rules</h3>

          <div className="dp-policy-unavailable">

            <h3>
              <TriangleAlert className="dp-inline-icon" aria-hidden="true" />
              Policy configuration unavailable
            </h3>

            <p>
              The authoritative verification policy
              is not connected to this frontend yet.
            </p>

            <p>
              Verification rules will be displayed
              once the policy service is integrated.
            </p>

            {onOpenRules && (
              <button
                type="button"
                className="dp-secondary"
                disabled={locked}
                onClick={onOpenRules}
              >
                Open verification policy
              </button>
            )}

          </div>

        </section>

      )}

    </section>
  );
}
