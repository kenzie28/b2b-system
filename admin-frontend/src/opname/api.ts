import { json, send } from '../api/client.ts'


const BASE = '/api/opname'

export interface TugasRow {
  lokasi: string
  lokasi_nama: string
  tipe: string
  aktif: boolean
  karyawan_id: string
  karyawan_nama: string
  diubah_oleh: string
  diubah: string | null
}

export interface TugasMonth {
  periode: string
  editable: boolean
  rows: TugasRow[]
  disalin?: number
}

export const akses = () => json<{ unlocked: boolean; password_set: boolean }>(`${BASE}/akses/`)
export const unlock = (password: string) => send<{ unlocked: boolean }>(`${BASE}/unlock/`, 'POST', { password })
export const lock = () => send<{ unlocked: boolean }>(`${BASE}/lock/`, 'POST')
export const getTugas = (periode: string) => json<TugasMonth>(`${BASE}/tugas/?periode=${periode}`)
export const saveTugas = (periode: string, rows: { lokasi: string; karyawan_id: string }[]) =>
  send<TugasMonth>(`${BASE}/tugas/?periode=${periode}`, 'PUT', { rows })
export const salinTugas = (periode: string) => send<TugasMonth>(`${BASE}/tugas/salin/?periode=${periode}`, 'POST')
export const listKaryawan = () => json<{ karyawan_id: string; nama: string }[]>(`${BASE}/karyawan/`)
