const PREFIX = 'deepproof:direct-submission:v1:'

function guardKey(userId: string, challengeId: string): string {
  return PREFIX + JSON.stringify([userId, challengeId])
}

export function hasSubmissionGuard(
  userId: string,
  challengeId: string,
): boolean {
  try {
    return window.localStorage.getItem(
      guardKey(userId, challengeId),
    ) !== null
  } catch {
    // Storage unavailable: fail closed.
    return true
  }
}

export function acquireSubmissionGuard(
  userId: string,
  challengeId: string,
): boolean {
  try {
    const key = guardKey(userId, challengeId)

    if (window.localStorage.getItem(key) !== null) {
      return false
    }

    window.localStorage.setItem(key, '1')

    return window.localStorage.getItem(key) === '1'
  } catch {
    return false
  }
}
