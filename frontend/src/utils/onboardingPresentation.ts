import type { CredentialStatus } from '../services/credentialStatusApi'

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

type OnboardingCredentialStatus =
  | CredentialStatus
  | 'LOADING'
  | 'UNAVAILABLE'

function credentialPresentation(
  data: AccountOnboardingStatus,
  credentialStatus?: OnboardingCredentialStatus,
): StatusInformation {
  if (
    data.membership?.status === 'SUSPENDED' ||
    data.membership?.status === 'REMOVED' ||
    data.state === 'MEMBERSHIP_REJECTED'
  ) {
    return {
      label: 'Credential access restricted',
      description:
        'An active trusted circle membership is required to check credential readiness.',
      tone: 'restricted',
    }
  }

  if (
    data.state === 'MEMBERSHIP_PENDING' ||
    data.membershipApplication?.status === 'PENDING_APPROVAL'
  ) {
    return {
      label: 'Membership approval required',
      description:
        'Credential readiness cannot be checked until your membership is approved.',
      tone: 'pending',
    }
  }

  if (
    data.state === 'DEVICE_APPROVAL_REJECTED' ||
    data.state === 'DEVICE_UNAVAILABLE'
  ) {
    return {
      label: 'Credential access restricted',
      description:
        'An eligible trusted device is required to check credential readiness.',
      tone: 'restricted',
    }
  }

  if (
    data.state === 'DEVICE_APPROVAL_REQUIRED' ||
    data.state === 'DEVICE_APPROVAL_PENDING'
  ) {
    return {
      label: 'Device approval required',
      description:
        'Credential readiness cannot be checked until your device is trusted.',
      tone: 'pending',
    }
  }

  if (isVerificationReady(data)) {
    switch (credentialStatus) {
      case 'READY':
        return {
          label: 'Ready',
          description:
            'Your credential is ready for eligible corroboration requests.',
          tone: 'positive',
        }

      case 'NOT_PROVISIONED':
        return {
          label: 'Not provisioned',
          description:
            'Your verification credential has not yet been provisioned.',
          tone: 'pending',
        }

      case 'INELIGIBLE':
        return {
          label: 'Ineligible',
          description:
            'Your account is currently ineligible for a verification credential.',
          tone: 'restricted',
        }

      case 'EXPIRED':
        return {
          label: 'Expired',
          description:
            'Your credential has expired. Corroboration is unavailable.',
          tone: 'restricted',
        }

      case 'REVOKED':
        return {
          label: 'Revoked',
          description:
            'Your credential has been revoked. Corroboration is unavailable.',
          tone: 'restricted',
        }

      case 'FAILED':
        return {
          label: 'Failed',
          description:
            'Credential provisioning failed. Corroboration is unavailable.',
          tone: 'restricted',
        }

      case 'LOADING':
        return {
          label: 'Checking credential status',
          description:
            'Retrieving your current verification credential status.',
          tone: 'neutral',
        }

      default:
        return {
          label: 'Unavailable',
          description:
            'Credential status is temporarily unavailable. Refresh Status to check again.',
          tone: 'neutral',
        }
    }
  }

  return {
    label: 'Credential status not confirmed',
    description:
      'Corroboration credential readiness must be verified separately.',
    tone: 'neutral',
  }
}

export function buildOnboardingPresentation(
  data: AccountOnboardingStatus,
  credentialStatus?: OnboardingCredentialStatus,
): OnboardingPresentation {
  return {
    circleName:
      data.circle?.circleName ??
      data.applicationCircle?.circleName ??
      null,

    membership: membershipPresentation(data),

    device: devicePresentation(data),

    credential: credentialPresentation(data, credentialStatus),

    access:
      isVerificationReady(data) &&
      credentialStatus !== undefined &&
      credentialStatus !== 'READY'
        ? {
            label: 'Verification access granted',
            description:
              'Request and direct response functionality is available. Corroboration requires a confirmed ready credential.',
            tone: 'positive',
          }
        : accessPresentation(data),

    canContinue: isVerificationReady(data),

    canRetryProvisioning: false,
  }
}
