// Money math in integer cents, so suggestions match the server's half-up rounding.

const MONEY = /^\d{1,13}(\.\d{1,2})?$/

function toCents(value: string): bigint | null {
  const text = value.trim()
  if (!MONEY.test(text)) {
    return null
  }
  const [whole, fraction = ''] = text.split('.')
  return BigInt(whole) * 100n + BigInt((fraction + '00').slice(0, 2))
}

function fromCents(cents: bigint): string {
  const negative = cents < 0n
  const abs = negative ? -cents : cents
  const whole = abs / 100n
  const fraction = (abs % 100n).toString().padStart(2, '0')
  return `${negative ? '-' : ''}${whole}.${fraction}`
}

/** amount * qty / base, half up to 2 decimals. Equal qty returns the amount unchanged. */
export function scaleMoney(amount: string, qty: number, base: number): string {
  if (qty === base) {
    return amount
  }
  const cents = toCents(amount)
  if (cents === null || base <= 0 || qty <= 0) {
    return '0.00'
  }
  const numerator = cents * BigInt(qty) * 2n
  const denominator = BigInt(base)
  return fromCents((numerator / denominator + 1n) / 2n)
}

export function times(price: string, qty: number): string {
  const cents = toCents(price)
  return cents === null || qty <= 0 ? '0.00' : fromCents(cents * BigInt(qty))
}

export function sumMoney(values: string[]): string {
  return fromCents(values.reduce((total, value) => total + (toCents(value) ?? 0n), 0n))
}

export function formatMoney(value: string | null | undefined): string {
  if (value == null || value === '') {
    return ''
  }
  const negative = value.startsWith('-')
  const [whole, fraction = '00'] = value.replace('-', '').split('.')
  return `${negative ? '-' : ''}${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${fraction.padEnd(2, '0')}`
}
