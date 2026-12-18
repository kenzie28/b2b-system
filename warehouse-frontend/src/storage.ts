// Work in progress kept on the phone, so a reload, a crash or a dead battery does not lose a
// half-done pick or count. Private browsing may refuse storage; then it is simply not kept.

const PREFIX = 'gudang:'

export function load<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(PREFIX + key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}

export function save(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(PREFIX + key, JSON.stringify(value))
  } catch {
    // Storage full or refused: the work stays in memory only.
  }
}

export function forget(key: string): void {
  try {
    window.localStorage.removeItem(PREFIX + key)
  } catch {
    // Nothing to do.
  }
}
