import type { VerificationEvidence } from '../types/verificationPresentation'

import type { PreviewScenario } from './requestDetailsMockData'

const acceptedEvidence: VerificationEvidence = {
  directResponse: 'No direct response accepted',
  requestIntegrity: 'Passed',
  digitalSignature: 'Valid',
  deviceTrustAtSigning: 'Trusted',
  deviceTrustAtAcceptance: 'Trusted',
  currentDeviceTrust: 'Trusted',
  midnightDirect: 'Not required',
  midnightCorroboration: 'Verified',
  proofMode: 'Simulated - genuine verification pending integration',
  receiptAvailability: 'Available',
  cardanoRegistration: 'Pending',
  network: 'Preprod testnet',
}

export const previewEvidence: Record<
  Exclude<PreviewScenario, 'waiting'>,
  VerificationEvidence
> = {
  authorised: {
    ...acceptedEvidence,
    directResponse: 'Authorised by Alex (Demo) at 10:07',
    cardanoRegistration: 'Confirmed',
  },

  rejected: {
    ...acceptedEvidence,
    directResponse: 'Rejected by Alex (Demo) at 10:04',
    midnightCorroboration: 'No corroboration received',
    proofMode: 'Not applicable',
  },

  corroborated: {
    ...acceptedEvidence,
    cardanoRegistration: 'Confirmed',
    directResponse: 'No direct response accepted before expiry',
    digitalSignature: 'Corroboration signatures valid',
  },

  unverified: {
    ...acceptedEvidence,
    receiptAvailability: 'Unavailable in this demo',
    cardanoRegistration: 'Not applicable',
    network: 'Not applicable',
    directResponse: 'No direct response accepted before expiry',
    digitalSignature: 'Corroboration signatures valid',
    midnightCorroboration: 'Accepted proofs retained',
  },

  insufficient: {
    ...acceptedEvidence,
    receiptAvailability: 'Unavailable in this demo',
    cardanoRegistration: 'Not applicable',
    network: 'Not applicable',
    directResponse: 'No direct response accepted before expiry',
    digitalSignature: 'Accepted corroboration signature valid',
    midnightCorroboration: 'Accepted proof retained',
  },

  cancelled: {
    ...acceptedEvidence,
    directResponse: 'No direct response accepted',
    requestIntegrity: 'Locked request retained',
    digitalSignature: 'Accepted evidence retained',
    deviceTrustAtSigning: 'Historical evidence retained',
    deviceTrustAtAcceptance: 'Historical evidence retained',
    currentDeviceTrust: 'Not evaluated',
    midnightCorroboration: 'Existing proof retained',
    receiptAvailability: 'No verification receipt issued',
    cardanoRegistration: 'Not applicable',
    network: 'Not applicable',
    cancellationDetails: 'Cancelled by the requester at 10:08',
  },
}
