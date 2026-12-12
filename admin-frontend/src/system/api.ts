import { request } from '../masters/api.ts'

export { errorsOf } from '../masters/api.ts'

const BASE = '/api/system'

async function json<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init)
  return (await response.json()) as T
}

export interface Person {
  karyawan_id: string
  nama: string
  /** From HRD; null when HRD could not be asked. */
  aktif?: boolean | null
  di_hrd?: boolean | null
}

export interface AksesRow extends Person {
  keterangan: string
  ditambah?: string
  ditambah_oleh?: string
}

export interface Akses {
  system_admin: Person
  env: Person[]
  rows: AksesRow[]
}

export const getAkses = () => json<Akses>(`${BASE}/akses/`)
export const saveAkses = (rows: { karyawan_id: string; keterangan: string }[]) =>
  json<Akses>(`${BASE}/akses/`, { method: 'PUT', body: JSON.stringify({ rows }) })

/** Who may dismiss a Saran Purchase Order; the system admin always may. */
export interface SaranDismiss {
  system_admin: Person
  rows: AksesRow[]
}

export const getSaranDismiss = () => json<SaranDismiss>(`${BASE}/saran-dismiss/`)
export const saveSaranDismiss = (rows: { karyawan_id: string; keterangan: string }[]) =>
  json<SaranDismiss>(`${BASE}/saran-dismiss/`, { method: 'PUT', body: JSON.stringify({ rows }) })

export const lookupKaryawan = (ids: string[]) =>
  json<{ karyawan: Person[] }>(`${BASE}/karyawan/?ids=${encodeURIComponent(ids.join(','))}`)

export const getOpnamePassword = () => json<{ password_set: boolean; diubah: string | null }>(`${BASE}/opname-password/`)
export const setOpnamePassword = (password: string, ulangi: string) =>
  json<{ password_set: boolean; diubah: string | null }>(`${BASE}/opname-password/`, {
    method: 'POST',
    body: JSON.stringify({ password, ulangi }),
  })
