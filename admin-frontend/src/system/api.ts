import { json, send } from '../api/client.ts'

const BASE = '/api/system'

export interface Person {
  karyawan_id: string
  nama: string
  /** From HRD; null when HRD could not be asked. */
  aktif?: boolean | null
  di_hrd?: boolean | null
}

export interface AksesRow extends Person {
  keterangan: string
  /** Warehouse app list only: may use Picker / Checker. */
  picker?: boolean
  checker?: boolean
  retur?: boolean
  ditambah?: string
  ditambah_oleh?: string
}

/** One row as saved; picker, checker and retur only on the warehouse app list. */
export type AksesRowInput = { karyawan_id: string; keterangan: string; picker?: boolean; checker?: boolean; retur?: boolean }

export interface Akses {
  system_admin: Person
  env: Person[]
  rows: AksesRow[]
}

export const getAkses = () => json<Akses>(`${BASE}/akses/`)
export const saveAkses = (rows: { karyawan_id: string; keterangan: string }[]) =>
  send<Akses>(`${BASE}/akses/`, 'PUT', { rows })

/** Who may dismiss a Saran Purchase Order; the system admin always may. */
export interface SaranDismiss {
  system_admin: Person
  rows: AksesRow[]
}

export const getSaranDismiss = () => json<SaranDismiss>(`${BASE}/saran-dismiss/`)
export const saveSaranDismiss = (rows: { karyawan_id: string; keterangan: string }[]) =>
  send<SaranDismiss>(`${BASE}/saran-dismiss/`, 'PUT', { rows })

/** Who may sign in to the warehouse app, and use Picker / Checker; the system admin always may
 * (every module) and is the only editor. */
export interface AksesGudang {
  system_admin: Person
  rows: AksesRow[]
}

export const getAksesGudang = () => json<AksesGudang>(`${BASE}/akses-gudang/`)
export const saveAksesGudang = (rows: AksesRowInput[]) =>
  send<AksesGudang>(`${BASE}/akses-gudang/`, 'PUT', { rows })

/** One person read from an uploaded list CSV; the ticks are the list's flags. */
export type CsvPerson = { karyawan_id: string; picker?: boolean; checker?: boolean; retur?: boolean }

/** Read a warehouse app list CSV (id_karyawan, picker, checker, retur). Saves nothing. */
export function readAksesGudangCsv(file: File) {
  const body = new FormData()
  body.append('file', file)
  return json<{ rows: CsvPerson[] }>(`${BASE}/akses-gudang/csv/`, { method: 'POST', body })
}
export const AKSES_GUDANG_TEMPLATE = `${BASE}/akses-gudang/template/`

export const lookupKaryawan = (ids: string[]) =>
  json<{ karyawan: Person[] }>(`${BASE}/karyawan/?ids=${encodeURIComponent(ids.join(','))}`)

export const getOpnamePassword = () => json<{ password_set: boolean; diubah: string | null }>(`${BASE}/opname-password/`)
export const setOpnamePassword = (password: string, ulangi: string) =>
  send<{ password_set: boolean; diubah: string | null }>(`${BASE}/opname-password/`, 'POST', { password, ulangi })
