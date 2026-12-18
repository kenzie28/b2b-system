import { RequestError, json, request, searchOf, send } from '../api/client.ts'
import type { ListResponse, MasterRecord, Preview, Schema } from './types.ts'

const enc = encodeURIComponent

export const fetchSchema = () => json<Schema>('/api/masters/schema/')

export function listMasters(
  path: string,
  params: { page?: number; q?: string; aktif?: string; tipe?: string; pageSize?: number },
): Promise<ListResponse> {
  const search = searchOf({ page: params.page, q: params.q, aktif: params.aktif, tipe: params.tipe, page_size: params.pageSize })
  return json<ListResponse>(`/api/masters/${path}/?${search}`)
}

export const getMaster = (path: string, id: string) => json<MasterRecord>(`/api/masters/${path}/${enc(id)}/`)

export const createMaster = (path: string, payload: unknown) => send<MasterRecord>(`/api/masters/${path}/`, 'POST', payload)

export const updateMaster = (path: string, id: string, payload: unknown) =>
  send<MasterRecord>(`/api/masters/${path}/${enc(id)}/`, 'PATCH', payload)

export async function deleteMaster(path: string, id: string): Promise<void> {
  await request(`/api/masters/${path}/${enc(id)}/`, { method: 'DELETE' })
}

export const addChildren = (parentPath: string, parentId: string, formKey: string, rows: unknown[]) =>
  send<{ created: number }>(`/api/masters/${parentPath}/${enc(parentId)}/${formKey}/`, 'POST', { rows })

export function uploadCsv(path: string, file: File): Promise<Preview> {
  const body = new FormData()
  body.append('file', file)
  return json<Preview>(`/api/masters/${path}/import/`, { method: 'POST', body })
}

export const confirmCsv = (path: string) => send<{ created: number }>(`/api/masters/${path}/import/confirm/`, 'POST', {})

export async function cancelCsv(path: string): Promise<void> {
  try {
    await request(`/api/masters/${path}/import/`, { method: 'DELETE' })
  } catch (error: unknown) {
    if (error instanceof RequestError && error.status === 404) {
      return
    }
    throw error
  }
}
