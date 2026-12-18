// The HTTP client of every admin screen: same-origin JSON with the CSRF token, and errors as RequestError.
// Sign-in (auth/api.ts) has its own, because its errors name the field they belong to.
import type { RowError } from './errors.ts'

export class RequestError extends Error {
  status: number
  errors: RowError[]

  constructor(status: number, message: string, errors: RowError[] = []) {
    super(message)
    this.status = status
    this.errors = errors
  }
}

function readCookie(name: string): string {
  const prefix = `${name}=`
  for (const part of document.cookie.split(';')) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length))
    }
  }
  return ''
}

async function csrfToken(): Promise<string> {
  const existing = readCookie('csrftoken')
  if (existing) {
    return existing
  }
  const response = await fetch('/api/auth/csrf/', { credentials: 'same-origin' })
  if (!response.ok) {
    throw new RequestError(response.status, 'CSRF cookie was not set.')
  }
  const token = readCookie('csrftoken')
  if (!token) {
    throw new RequestError(response.status, 'CSRF cookie was not set.')
  }
  return token
}

async function parseError(response: Response): Promise<RequestError> {
  try {
    const body = (await response.json()) as { detail?: string; errors?: RowError[] }
    return new RequestError(
      response.status,
      body.detail || `Request failed (HTTP ${response.status}).`,
      body.errors ?? [],
    )
  } catch {
    return new RequestError(response.status, `Request failed (HTTP ${response.status}).`)
  }
}

export async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  const method = (init.method ?? 'GET').toUpperCase()
  if (method !== 'GET' && method !== 'HEAD') {
    headers.set('X-CSRFToken', await csrfToken())
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(path, { ...init, headers, credentials: 'same-origin' })
  if (!response.ok) {
    throw await parseError(response)
  }
  return response
}

/** The response body as JSON. */
export async function json<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init)
  return (await response.json()) as T
}

/** ``body`` as JSON with ``method`` (POST, PUT, PATCH), the response as JSON. */
export const send = <T>(path: string, method: string, body: unknown = {}) =>
  json<T>(path, { method, body: JSON.stringify(body) })

/** Query parameters with a value: empty strings, 0 and undefined are left out. */
export function searchOf(params: Record<string, string | number | undefined>): URLSearchParams {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value) {
      search.set(key, String(value))
    }
  }
  return search
}

export async function downloadCsv(path: string, filename: string): Promise<void> {
  const response = await request(path)
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}
