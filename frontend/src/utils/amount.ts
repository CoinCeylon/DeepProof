export function parseAmountMinor(input: string): number {
  const value = input.trim()

  if (!/^\d+(?:\.\d{1,2})?$/.test(value)) {
    throw new Error(
      'Enter a valid amount with up to two decimal places.',
    )
  }

  const [whole = '', fraction = ''] = value.split('.')

  const minor =
    BigInt(whole) * 100n +
    BigInt(fraction.padEnd(2, '0'))

  if (
    minor <= 0n ||
    minor > BigInt(Number.MAX_SAFE_INTEGER)
  ) {
    throw new Error('Amount is outside the supported range.')
  }

  return Number(minor)
}

export function formatAmountMinor(
  amountMinor: number,
  currency: string,
): string {
  if (
    !Number.isSafeInteger(amountMinor) ||
    amountMinor <= 0
  ) {
    throw new Error('Invalid monetary amount.')
  }

  const amount = BigInt(amountMinor)

  const whole = amount / 100n

  const fraction = (amount % 100n)
    .toString()
    .padStart(2, '0')

  return `${currency} ${whole.toLocaleString('en-US')}.${fraction}`
}

export function amountMinorToInput(
  amountMinor: number,
): string {
  if (
    !Number.isSafeInteger(amountMinor) ||
    amountMinor <= 0
  ) {
    throw new Error('Invalid monetary amount.')
  }

  const amount = BigInt(amountMinor)

  return `${amount / 100n}.${(amount % 100n)
    .toString()
    .padStart(2, '0')}`
}
