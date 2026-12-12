const PREFIX = 'deepproof:request-creation:v1:'

function key(userId: string, circleId: string): string {
  return PREFIX + JSON.stringify([userId, circleId])
}

export function hasPendingCreation(
  userId: string,
  circleId: string,
): boolean {
  try {
    return window.localStorage.getItem(
      key(userId, circleId),
    ) !== null
  } catch {
    return true
  }
}

export function acquireCreationGuard(
  userId: string,
  circleId: string,
): boolean {
  try {
    const storageKey = key(userId, circleId)

    if (window.localStorage.getItem(storageKey) !== null) {
      return false
    }

    window.localStorage.setItem(storageKey, '1')

    return window.localStorage.getItem(storageKey) === '1'
  } catch {
    return false
  }
}

export function clearCreationGuard(
  userId: string,
  circleId: string,
): boolean {
  try {
    const storageKey = key(userId, circleId)

    window.localStorage.removeItem(storageKey)

    return window.localStorage.getItem(storageKey) === null
  } catch {
    return false
  }
}
