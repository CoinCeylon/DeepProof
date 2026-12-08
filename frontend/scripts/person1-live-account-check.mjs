import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { createServer } from 'vite'

const server = await createServer({
  configFile: false,
  server: {
    middlewareMode: true,
    hmr: false,
  },
  appType: 'custom',
})

const base = 'http://127.0.0.1:8011'

let completed = 0
let currentStep = 'Initialization'

async function check(name, operation) {
  currentStep = name

  const result = await operation()

  completed += 1

  console.log(`PASS ${completed}: ${name}`)

  return result
}

try {
  const { createApiClient } =
    await server.ssrLoadModule(
      '/src/services/apiClient.ts',
    )

  const { createAccountRegistrationService } =
    await server.ssrLoadModule(
      '/src/services/accountRegistrationApi.ts',
    )

  const { createAccountLifecycleService } =
    await server.ssrLoadModule(
      '/src/services/accountLifecycleApi.ts',
    )

  const { createAccountFoundationService } =
    await server.ssrLoadModule(
      '/src/services/accountFoundationApi.ts',
    )

  const { createAccountDeviceService } =
    await server.ssrLoadModule(
      '/src/services/accountDeviceApi.ts',
    )

  function createSession() {
    let token = null

    const client = createApiClient(
      () => token,
      (path, init) =>
        fetch(new URL(path, base), init),
    )

    return {
      registration:
        createAccountRegistrationService(client),

      lifecycle:
        createAccountLifecycleService(client),

      foundation:
        createAccountFoundationService(client),

      devices:
        createAccountDeviceService(client),

      setToken(value) {
        token = value
      },
    }
  }

  const admin = createSession()
  const member = createSession()

  const runId = randomUUID()

  const password = 'Integration-' + randomUUID()

  const adminEmail =
    `admin-${runId}@example.com`

  const memberEmail =
    `member-${runId}@example.com`

  const adminAccount = await check(
    'Register administrator account',
    () => admin.registration.register({
      fullName: 'Integration Administrator',
      email: adminEmail,
      password,
      confirmPassword: password,
    }),
  )

  await check(
    'Authenticate administrator',
    async () => {
      const result = await admin.lifecycle.login({
        email: adminEmail,
        password,
      })

      assert.equal(
        result.userId,
        adminAccount.userId,
      )

      admin.setToken(result.accessToken)
    },
  )

  await check(
    'Retrieve administrator account session',
    async () => {
      const result =
        await admin.lifecycle.getSession(
          adminAccount.userId,
        )

      assert.equal(result.deviceId, null)
      assert.equal(
        result.verificationAccessGranted,
        false,
      )
    },
  )

  await check(
    'Verify initial onboarding status',
    async () => {
      const result =
        await admin.foundation.getOnboardingStatus()

      assert.equal(
        result.state,
        'DEVICE_REGISTRATION_REQUIRED',
      )
    },
  )

  const adminDevice = await check(
    'Register administrator device',
    async () => {
      const result =
        await admin.lifecycle.registerDevice(
          adminAccount.userId,
          {
            deviceName: 'Integration admin laptop',
            deviceType: 'laptop',
          },
        )

      admin.setToken(result.accessToken)

      assert.equal(
        result.verificationAccessGranted,
        false,
      )

      return result
    },
  )

  await check(
    'Retrieve registered administrator devices',
    async () => {
      const result =
        await admin.devices.getRegisteredDevices(
          adminAccount.userId,
        )

      assert.ok(
        result.devices.some(
          device =>
            device.deviceId === adminDevice.deviceId,
        ),
      )
    },
  )

  await check(
    'Verify circle creation eligibility',
    async () => {
      const result =
        await admin.foundation.getOnboardingStatus()

      assert.equal(result.state, 'CIRCLE_REQUIRED')
      assert.equal(result.canCreateCircle, true)
    },
  )

  const created = await check(
    'Create persistent trusted circle',
    () => admin.foundation.createCircle({
      circleName: 'Integration Family',
      description: 'Isolated frontend API test',
    }),
  )

  const circleId = created.circle.circleId

  await check(
    'Retrieve created circle',
    async () => {
      const result =
        await admin.foundation.getCircle(circleId)

      assert.equal(
        result.circle.circleId,
        circleId,
      )

      assert.equal(
        result.currentMembership.userId,
        adminAccount.userId,
      )
    },
  )

  await check(
    'Verify creator onboarding readiness',
    async () => {
      const result =
        await admin.foundation.getOnboardingStatus()

      assert.equal(
        result.state,
        'VERIFICATION_READY',
      )

      assert.equal(
        result.verificationAccessGranted,
        true,
      )
    },
  )

  const invitation = await check(
    'Generate circle invitation',
    () => admin.foundation.createInvitation(
      circleId,
    ),
  )

  await check(
    'Retrieve non-secret invitation history',
    async () => {
      const result =
        await admin.foundation.getInvitations(
          circleId,
        )

      assert.ok(
        result.invitations.some(
          item =>
            item.invitationId ===
            invitation.invitationId,
        ),
      )

      assert.ok(
        result.invitations.every(
          item => !('invitationCode' in item),
        ),
      )
    },
  )

  const memberAccount = await check(
    'Register second account',
    () => member.registration.register({
      fullName: 'Integration Member',
      email: memberEmail,
      password,
      confirmPassword: password,
    }),
  )

  await check(
    'Authenticate second account',
    async () => {
      const result = await member.lifecycle.login({
        email: memberEmail,
        password,
      })

      member.setToken(result.accessToken)

      assert.equal(
        result.userId,
        memberAccount.userId,
      )
    },
  )

  const memberDevice = await check(
    'Register second account device',
    async () => {
      const result =
        await member.lifecycle.registerDevice(
          memberAccount.userId,
          {
            deviceName: 'Integration member phone',
            deviceType: 'mobile',
          },
        )

      member.setToken(result.accessToken)

      return result
    },
  )

  await check(
    'Submit membership application',
    async () => {
      const result =
        await member.foundation.acceptInvitation(
          invitation.invitationCode,
        )

      assert.equal(
        result.application.status,
        'PENDING_APPROVAL',
      )

      assert.equal(
        result.verificationAccessGranted,
        false,
      )
    },
  )

  await check(
    'Verify pending membership restrictions',
    async () => {
      const result =
        await member.foundation.getOnboardingStatus()

      assert.equal(
        result.state,
        'MEMBERSHIP_PENDING',
      )

      assert.equal(
        result.verificationAccessGranted,
        false,
      )
    },
  )

  const application = await check(
    'Retrieve administrator membership queue',
    async () => {
      const result =
        await admin.foundation.getMembershipApplications(
          circleId,
        )

      const item =
        result.pendingApplications.find(
          candidate =>
            candidate.userId === memberAccount.userId,
        )

      assert.ok(item)

      return item
    },
  )

  await check(
    'Approve membership using authoritative timestamp',
    async () => {
      const result =
        await admin.foundation.decideMembershipApplication(
          circleId,
          application.applicationId,
          {
            decision: 'APPROVE',
            expectedUpdatedAt:
              application.updatedAt,
          },
        )

      assert.equal(
        result.application.status,
        'APPROVED',
      )

      assert.equal(
        result.verificationAccessGranted,
        false,
      )
    },
  )

  await check(
    'Verify membership alone does not grant device access',
    async () => {
      const result =
        await member.foundation.getOnboardingStatus()

      assert.equal(
        result.verificationAccessGranted,
        false,
      )
    },
  )

  await check(
    'Request device approval',
    () => member.devices.requestDeviceApproval(
      circleId,
      memberDevice.deviceId,
    ),
  )

  const approval = await check(
    'Retrieve pending device approval',
    async () => {
      const result =
        await admin.devices.getPendingApprovals(
          circleId,
        )

      const item = result.pendingApprovals.find(
        candidate =>
          candidate.deviceId === memberDevice.deviceId,
      )

      assert.ok(item)

      return item
    },
  )

  await check(
    'Approve device using authoritative timestamp',
    async () => {
      const result =
        await admin.devices.decideDeviceApproval(
          circleId,
          memberDevice.deviceId,
          {
            decision: 'APPROVE',
            expectedUpdatedAt:
              approval.updatedAt,
          },
        )

      assert.equal(result.status, 'TRUSTED')
    },
  )

  await check(
    'Verify approved member is verification ready',
    async () => {
      const result =
        await member.foundation.getOnboardingStatus()

      assert.equal(
        result.state,
        'VERIFICATION_READY',
      )

      assert.equal(
        result.verificationAccessGranted,
        true,
      )
    },
  )

  await check(
    'Reject unauthorized membership queue access',
    async () => {
      await assert.rejects(
        member.foundation.getMembershipApplications(
          circleId,
        ),
        error => error.info?.status === 403,
      )
    },
  )

  await check(
    'Log out member account',
    async () => {
      const result = await member.lifecycle.logout()

      assert.equal(result.signedOut, true)

      member.setToken(null)
    },
  )

  await check(
    'Log in returning member',
    async () => {
      const result = await member.lifecycle.login({
        email: memberEmail,
        password,
      })

      member.setToken(result.accessToken)
    },
  )

  await check(
    'Bind returning device',
    async () => {
      const result =
        await member.lifecycle.bindDevice(
          memberAccount.userId,
          memberDevice.deviceId,
          memberDevice.deviceRecognitionCredential,
        )

      member.setToken(result.accessToken)

      assert.equal(
        result.device.deviceId,
        memberDevice.deviceId,
      )
    },
  )

  await check(
    'Restore authoritative returning-device access',
    async () => {
      const result =
        await member.devices.getIdentity()

      assert.equal(
        result.userId,
        memberAccount.userId,
      )

      assert.equal(
        result.deviceId,
        memberDevice.deviceId,
      )

      assert.equal(
        result.verificationAccessGranted,
        true,
      )
    },
  )

  await check(
    'Report current device as compromised',
    async () => {
      const result =
        await member.devices.reportCompromised(
          memberDevice.deviceId,
          memberAccount.userId,
          memberDevice.deviceId,
        )

      assert.equal(
        result.device.status,
        'COMPROMISED',
      )

      assert.equal(
        result.sessionInvalidated,
        true,
      )
    },
  )

  await check(
    'Reject invalidated member session',
    async () => {
      await assert.rejects(
        member.devices.getIdentity(),
        error => error.info?.status === 401,
      )
    },
  )

  await check(
    'Preserve unaffected administrator session',
    async () => {
      const result =
        await admin.devices.getIdentity()

      assert.equal(
        result.userId,
        adminAccount.userId,
      )

      assert.equal(
        result.verificationAccessGranted,
        true,
      )
    },
  )

  console.log('\n========== LIVE ACCOUNT CHECK ==========')
  console.log(`Successful checks: ${completed}`)
  console.log('LIVE ACCOUNT API WORKFLOW PASSED')

} catch (error) {
  console.error('\nFAILED STEP:', currentStep)
  console.error('Completed checks:', completed)
  console.error('Error:', error.message)

  if (error.info) {
    console.error('HTTP status:', error.info.status)
    console.error('Error code:', error.info.code)
  }

  process.exitCode = 1

} finally {
  await server.close()
}
