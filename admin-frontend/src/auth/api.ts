export interface B2bUser {
  karyawan_id: string
  nama: string
  level: number | null
  must_change_password: boolean
  is_system_admin?: boolean
  /** On the System Controls dismiss list for Saran Purchase Order (or the system admin). */
  can_dismiss_saran?: boolean
}

export type ErrorField = 'karyawan_id' | 'password' | 'new_password'

export class ApiError extends Error {
  status: number
  field?: ErrorField
  code?: string

  constructor(status: number, message: string, field?: ErrorField, code?: string) {
    super(message)
    this.status = status
    this.field = field
    this.code = code
  }
}

function readCookie(name: string): string {
  const prefix = `${name}=`
  const parts = document.cookie.split(';')
  for (const part of parts) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length))
    }
  }
  return ''
}

function fieldFrom(body: { field?: string; code?: string }): ErrorField | undefined {
  if (body.code === 'invalid_username' || body.code === 'missing_username') {
    return 'karyawan_id'
  }
  if (body.code === 'invalid_password' || body.code === 'missing_password') {
    return 'password'
  }
  if (body.field === 'karyawan_id' || body.field === 'password' || body.field === 'new_password') {
    return body.field
  }
  return undefined
}

async function errorFrom(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as { detail?: string; field?: string; code?: string }
    if (body.detail) {
      return new ApiError(response.status, body.detail, fieldFrom(body), body.code)
    }
  } catch {
    // The body was not JSON.
  }
  return new ApiError(response.status, `Request failed (HTTP ${response.status}).`)
}

async function csrfToken(): Promise<string> {
  const existing = readCookie('csrftoken')
  if (existing) {
    return existing
  }
  const response = await fetch('/api/auth/csrf/', { credentials: 'same-origin' })
  if (!response.ok) {
    throw await errorFrom(response)
  }
  const token = readCookie('csrftoken')
  if (!token) {
    throw new ApiError(response.status, 'CSRF cookie was not set.')
  }
  return token
}

export async function fetchCurrentUser(): Promise<B2bUser | null> {
  const response = await fetch('/api/auth/me/', { credentials: 'same-origin' })
  if (response.status === 401 || response.status === 403) {
    return null
  }
  if (!response.ok) {
    throw await errorFrom(response)
  }
  return (await response.json()) as B2bUser
}

export async function loginRequest(karyawanId: string, password: string): Promise<B2bUser> {
  const response = await fetch('/api/auth/login/', {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': await csrfToken(),
    },
    body: JSON.stringify({ karyawan_id: karyawanId, password }),
  })
  if (!response.ok) {
    throw await errorFrom(response)
  }
  return (await response.json()) as B2bUser
}

export async function changePasswordRequest(newPassword: string): Promise<B2bUser> {
  const response = await fetch('/api/auth/change-password/', {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': await csrfToken(),
    },
    body: JSON.stringify({ new_password: newPassword }),
  })
  if (!response.ok) {
    throw await errorFrom(response)
  }
  return (await response.json()) as B2bUser
}

export async function logoutRequest(): Promise<void> {
  const response = await fetch('/api/auth/logout/', {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'X-CSRFToken': await csrfToken(),
    },
  })
  if (response.status === 401 || response.status === 403) {
    return
  }
  if (!response.ok) {
    throw await errorFrom(response)
  }
}
