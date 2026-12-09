import type { ListResponse, MasterRecord, Preview, RowError, Schema } from './types.ts'

export class MasterApiError extends Error {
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
    throw new MasterApiError(response.status, 'CSRF cookie was not set.')
  }
  const token = readCookie('csrftoken')
  if (!token) {
    throw new MasterApiError(response.status, 'CSRF cookie was not set.')
  }
  return token
}

async function parseError(response: Response): Promise<MasterApiError> {
  try {
    const body = (await response.json()) as { detail?: string; errors?: RowError[] }
    return new MasterApiError(
      response.status,
      body.detail || `Request failed (HTTP ${response.status}).`,
      body.errors ?? [],
    )
  } catch {
    return new MasterApiError(response.status, `Request failed (HTTP ${response.status}).`)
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

export async function fetchSchema(): Promise<Schema> {
  const response = await request('/api/masters/schema/')
  return (await response.json()) as Schema
}

export async function listMasters(
  path: string,
  params: { page?: number; q?: string; aktif?: string; tipe?: string; pageSize?: number },
): Promise<ListResponse> {
  const search = new URLSearchParams()
  if (params.page) {
    search.set('page', String(params.page))
  }
  if (params.q) {
    search.set('q', params.q)
  }
  if (params.aktif) {
    search.set('aktif', params.aktif)
  }
  if (params.tipe) {
    search.set('tipe', params.tipe)
  }
  if (params.pageSize) {
    search.set('page_size', String(params.pageSize))
  }
  const response = await request(`/api/masters/${path}/?${search}`)
  return (await response.json()) as ListResponse
}

export async function getMaster(path: string, id: string): Promise<MasterRecord> {
  const response = await request(`/api/masters/${path}/${encodeURIComponent(id)}/`)
  return (await response.json()) as MasterRecord
}

export async function createMaster(path: string, payload: unknown): Promise<MasterRecord> {
  const response = await request(`/api/masters/${path}/`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return (await response.json()) as MasterRecord
}

export async function updateMaster(path: string, id: string, payload: unknown): Promise<MasterRecord> {
  const response = await request(`/api/masters/${path}/${encodeURIComponent(id)}/`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
  return (await response.json()) as MasterRecord
}

export async function addChildren(
  parentPath: string,
  parentId: string,
  formKey: string,
  rows: unknown[],
): Promise<{ created: number }> {
  const response = await request(
    `/api/masters/${parentPath}/${encodeURIComponent(parentId)}/${formKey}/`,
    { method: 'POST', body: JSON.stringify({ rows }) },
  )
  return (await response.json()) as { created: number }
}

export async function uploadCsv(path: string, file: File): Promise<Preview> {
  const body = new FormData()
  body.append('file', file)
  const response = await request(`/api/masters/${path}/import/`, { method: 'POST', body })
  return (await response.json()) as Preview
}

export async function confirmCsv(path: string): Promise<{ created: number }> {
  const response = await request(`/api/masters/${path}/import/confirm/`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
  return (await response.json()) as { created: number }
}

export async function cancelCsv(path: string): Promise<void> {
  try {
    await request(`/api/masters/${path}/import/`, { method: 'DELETE' })
  } catch (error: unknown) {
    if (error instanceof MasterApiError && error.status === 404) {
      return
    }
    throw error
  }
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

export function errorsOf(error: unknown): RowError[] {
  if (error instanceof MasterApiError) {
    if (error.errors.length) {
      return error.errors
    }
    return [{ row: null, field: null, message: error.message, child: null, index: null }]
  }
  const message = error instanceof Error ? error.message : 'Request failed.'
  return [{ row: null, field: null, message, child: null, index: null }]
}
