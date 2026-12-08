import type {
  AccountOnboardingStatus,
} from '../types/accountFoundation'

import type {
  OnboardingPresentation,
} from '../pages/OnboardingStatusPage'

import {
  isVerificationReady,
} from '../routes/onboardingRouting'

type StatusInformation =
  OnboardingPresentation['membership']

function membershipPresentation(
  data: AccountOnboardingStatus,
): StatusInformation {
  const membership = data.membership
  const application = data.membershipApplication

  if (membership?.status === 'SUSPENDED') {
    return {
      label: 'Membership suspended',
      description:
        'Your circle membership is currently suspended.',
      tone: 'restricted',
    }
  }

  if (membership?.status === 'REMOVED') {
    return {
      label: 'Membership removed',
      description:
        'Your membership is no longer active.',
      tone: 'restricted',
    }
  }

  if (membership?.status === 'ACTIVE') {
    return {
      label: 'Active membership',
      description:
        'Your trusted circle membership is active.',
      tone: 'positive',
    }
  }

  if (
    application?.status === 'REJECTED' ||
    data.state === 'MEMBERSHIP_REJECTED'
  ) {
    return {
      label: 'Membership rejected',
      description:
        'Your membership application was rejected.',
      tone: 'restricted',
    }
  }

  if (
    application?.status === 'PENDING_APPROVAL' ||
    data.state === 'MEMBERSHIP_PENDING'
  ) {
    return {
      label: 'Approval pending',
      description:
        'Your membership application is awaiting approval.',
      tone: 'pending',
    }
  }

  return {
    label: 'Membership not confirmed',
    description:
      'An active trusted circle membership has not been confirmed.',
    tone: 'neutral',
  }
}

function devicePresentation(
  data: AccountOnboardingStatus,
): StatusInformation {
  const identity = data.identity

  if (
    data.state === 'DEVICE_REGISTRATION_REQUIRED' ||
    identity.deviceId === null
  ) {
    return {
      label: 'Registration required',
      description:
        'Register a device before continuing.',
      tone: 'restricted',
    }
  }

  if (
    identity.deviceStatus === 'COMPROMISED' ||
    identity.deviceStatus === 'REVOKED'
  ) {
    return {
      label: 'Device unavailable',
      description:
        'This device cannot currently be used for verification.',
      tone: 'restricted',
    }
  }

  if (
    data.state === 'DEVICE_APPROVAL_REJECTED' ||
    identity.circleTrustStatus === 'REJECTED'
  ) {
    return {
      label: 'Device approval rejected',
      description:
        'Your device has not been approved by the trusted circle.',
      tone: 'restricted',
    }
  }

  if (identity.circleTrustStatus === 'REVOKED') {
    return {
      label: 'Device trust revoked',
      description:
        'This device is no longer trusted by the circle.',
      tone: 'restricted',
    }
  }

  if (
    data.state === 'DEVICE_APPROVAL_PENDING' ||
    identity.circleTrustStatus === 'PENDING_APPROVAL'
  ) {
    return {
      label: 'Approval pending',
      description:
        'Your device is awaiting trusted circle approval.',
      tone: 'pending',
    }
  }

  if (
    data.state === 'DEVICE_APPROVAL_REQUIRED' ||
    identity.circleTrustStatus === 'NOT_APPROVED'
  ) {
    return {
      label: 'Device approval required',
      description:
        'Your registered device requires trusted circle approval.',
      tone: 'pending',
    }
  }

  if (
    data.state === 'DEVICE_UNAVAILABLE' ||
    identity.deviceStatus === 'SUSPENDED'
  ) {
    return {
      label: 'Device unavailable',
      description:
        'Your device is not currently available for verification.',
      tone: 'restricted',
    }
  }

  if (
    identity.deviceStatus === 'ACTIVE' &&
    identity.circleTrustStatus === 'TRUSTED'
  ) {
    return {
      label: 'Trusted device',
      description:
        'Your registered device is active and trusted by the circle.',
      tone: 'positive',
    }
  }

  return {
    label: 'Device trust not confirmed',
    description:
      'The current device trust status has not been confirmed.',
    tone: 'neutral',
  }
}

function accessPresentation(
  data: AccountOnboardingStatus,
): StatusInformation {
  if (isVerificationReady(data)) {
    return {
      label: 'Verification access granted',
      description:
        'Account foundation requirements have been satisfied.',
      tone: 'positive',
    }
  }

  switch (data.state) {
    case 'DEVICE_REGISTRATION_REQUIRED':
      return {
        label: 'Access restricted',
        description:
          'Complete device registration before continuing.',
        tone: 'restricted',
      }

    case 'CIRCLE_REQUIRED':
      return {
        label: 'Trusted circle required',
        description:
          'Create or join a trusted circle before continuing.',
        tone: 'restricted',
      }

    case 'MEMBERSHIP_PENDING':
      return {
        label: 'Membership approval required',
        description:
          'Verification access remains restricted while membership approval is pending.',
        tone: 'pending',
      }

    case 'MEMBERSHIP_REJECTED':
      return {
        label: 'Membership not approved',
        description:
          'An active circle membership is required.',
        tone: 'restricted',
      }

    case 'DEVICE_APPROVAL_REQUIRED':
    case 'DEVICE_APPROVAL_PENDING':
      return {
        label: 'Device approval required',
        description:
          'Verification access requires a trusted device.',
        tone: 'pending',
      }

    case 'DEVICE_APPROVAL_REJECTED':
    case 'DEVICE_UNAVAILABLE':
      return {
        label: 'Device access restricted',
        description:
          'An eligible trusted device is required.',
        tone: 'restricted',
      }

    default:
      return {
        label: 'Access not confirmed',
        description:
          'Verification access has not been authoritatively confirmed.',
        tone: 'neutral',
      }
  }
}

export function buildOnboardingPresentation(
  data: AccountOnboardingStatus,
): OnboardingPresentation {
  return {
    circleName:
      data.circle?.circleName ??
      data.applicationCircle?.circleName ??
      null,

    membership: membershipPresentation(data),

    device: devicePresentation(data),

    credential: {
      label: 'Credential status not confirmed',
      description:
        'Corroboration credential readiness must be verified separately.',
      tone: 'neutral',
    },

    access: accessPresentation(data),

    canContinue: isVerificationReady(data),

    canRetryProvisioning: false,
  }
}
