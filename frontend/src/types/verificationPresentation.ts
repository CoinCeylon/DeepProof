export interface VerificationEvidence {
  simulated?: boolean
  receiptId?: string
  transactionHash?: string
  directResponse: string
  requestIntegrity: string
  digitalSignature: string
  deviceTrustAtSigning: string
  deviceTrustAtAcceptance: string
  currentDeviceTrust: string
  midnightDirect: string
  midnightCorroboration: string
  proofMode: string
  receiptAvailability: string
  cardanoRegistration: string
  network: string
  cancellationDetails?: string
}
