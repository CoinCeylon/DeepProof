# DeepProof - Final Integration Status

## 1. Release scope

The integrated prototype uses actual accounts, authoritative backend state, genuine Midnight corroboration proofs and Cardano preproduction receipt commitments.

## 2. Account and circle management

- Account registration, authentication and logout.
- Profile editing and authenticated password changes.
- Session invalidation following password changes.
- Circle creation and invitation-based onboarding.
- Membership approval and rejection.
- Separate device approval.
- Additional-device registration.
- Device compromise reporting.
- Authoritative circle policy retrieval.
- Credential readiness verification.

## 3. Request verification

- Request creation and eligible-sender retrieval.
- Direct sender confirmation and rejection.
- Early corroboration.
- Genuine Midnight proof submission.
- Policy-controlled timing and expiry.
- Threshold-based corroboration.
- Concern-blocking policy enforcement.
- Authoritative request cancellation.
- Durable finalisation and receipt recovery.

## 4. Verification outcomes

| Backend outcome | Display label |
| --- | --- |
| DIRECTLY_AUTHORISED | Directly Authorised |
| REJECTED | Rejected |
| CORROBORATED_NOT_AUTHORISED | Not Directly Authorised |
| UNVERIFIED | Unverified |

Corroboration does not constitute direct sender authorisation.

Cancellation is a separate lifecycle state and does not generate a final verification receipt.

## 5. Midnight integration

Genuine Midnight proof generation and verification were exercised through the actual-account corroboration workflow.

Historical proof verification uses persisted accepted evidence and authoritative verification records.

Runtime artifacts and private witness material require separate secure provisioning.

Midnight mainnet deployment is not claimed.

## 6. Cardano integration

Receipt commitments were registered and independently verified on the Cardano preproduction network.

The live integration audit recorded:

- 10 confirmed receipts.
- 10 unique transaction hashes.
- 10 completed receipt recovery records.
- Zero unresolved submission intents.
- Zero unresolved wallet operation ownership.
- Successful database integrity checks.

Durable submission controls protect against duplicate registration.

Interrupted in-progress operations may require authorised operator reconciliation.

## 7. Independent receipt verification

The seven independent verification checks are:

1. signatureValid
2. requestBindingValid
3. validWhenSigned
4. trustedNow
5. cardanoCommitmentValid
6. historicalAcceptanceValid
7. outcomeConsistencyValid

Additional results include:

- midnightHistoricalProofValid
- overallReceiptValid

Historical trust and current device trust remain distinct.

A later device compromise does not automatically invalidate previously accepted historical evidence.

## 8. Regression validation

| Validation | Recorded result |
| --- | --- |
| Backend regression | 8,881 passed |
| React regression | 2,755 passed |
| Cardano unit tests | 26 passed |
| Frontend strict TypeScript | Passed |
| Frontend test TypeScript | Passed |
| Frontend production build | Passed |
| Cardano TypeScript | Passed |
| Cardano build | Passed |
| Midnight runtime integrity | Passed |

The backend total combines 8,877 passing tests from the full distribution regression and four passing security tests rerun with corrected native pytest temporary-directory configuration.

No application security assertions were removed or weakened.

## 9. Live integration validation

Actual-account testing exercised:

- Direct confirmation.
- Direct rejection.
- Expiry without accepted corroboration.
- Insufficient corroboration.
- Successful threshold-based corroboration.
- Concern-blocking behaviour.
- Request cancellation.
- Automatic receipt registration recovery.
- Receipt download and independent verification.
- Additional-device registration.
- Device compromise and session invalidation.
- Historical receipt verification after device compromise.

These results describe the tested local integration environment.

## 10. Security and dependency status

The agreed dependency versions and package lockfiles remain unchanged.

Recorded npm audit findings:

| Component | Findings |
| --- | --- |
| Frontend development dependencies | 1 low |
| Frontend production dependencies | 0 |
| Cardano dependencies | 8 moderate, 3 high |

Python dependency compatibility passed pip check.

The installed Python environment was audited through OSV on 11 December 2026. All 30 installed packages were queried and no known vulnerability findings were returned. This is not a comprehensive security certification.

Credential-context review covered 44 credential-like test locations. Local comparison against known private Cardano configuration values found no matches in those locations or the 886 text files examined. Personal password non-reuse was not independently verified. Final publication integrity verification remains a release gate.

See [Final Security Audit](FINAL_SECURITY_AUDIT.md) for the detailed findings and limitations.

Private wallet credentials, witness keys, service tokens, private runtime artifacts and live databases are excluded from the distribution.

## 11. Known limitations

- Cardano uses preproduction rather than mainnet.
- Genuine Midnight runtime provisioning is external.
- Additional integrated demo controls are outside the final demonstration scope.
- Invitation history and expanded membership administration are not claimed as completed release features.
- Password recovery is not claimed as a completed release workflow.
- Not every possible live network-interruption scenario has been reproduced.
- Independent clean-machine deployment has not been certified.
- Independent production security certification is not claimed.

DeepProof is an integrated hackathon prototype.

## 12. Distribution integrity

The final distribution is maintained separately from the original working integration environment.

Professional repository naming changes passed frontend and Cardano compatibility validation.

No dependency upgrades or downgrades were applied.
