// Retur (owner, 2026-12-18): customer returns SR / OR / KR / TR, counted on the warehouse app,
// and purchase returns PR, posted directly. Map: map/processes/retur-customer.md, retur-pembelian.md.
import { json, searchOf, send } from '../api/client.ts'
import type { RowError } from '../api/errors.ts'

const CUSTOMER = '/api/retur/customer'
const PEMBELIAN = '/api/retur/pembelian'
const enc = encodeURIComponent

export type ReturType = 'SR' | 'OR' | 'KR' | 'TR'

export const RETUR_TYPES: { code: ReturType; label: string; sumber: string }[] = [
  { code: 'SR', label: 'Sales Retur', sumber: 'Sales Order' },
  { code: 'OR', label: 'Online Retur', sumber: 'Online Order' },
  { code: 'KR', label: 'Konsinyasi Retur', sumber: 'Konsinyasi Lokasi' },
  { code: 'TR', label: 'Transfer Retur', sumber: 'Lokasi Customer' },
]

export const RETUR_STATE_LABELS: Record<string, string> = {
  DIAJUKAN: 'Diajukan',
  SEDANG_DIHITUNG: 'Sedang Dihitung',
  SELESAI: 'Selesai',
  BATAL: 'Batal',
}

export const RETUR_STATE_COLORS: Record<string, string> = {
  DIAJUKAN: 'gold',
  SEDANG_DIHITUNG: 'blue',
  SELESAI: 'green',
  BATAL: 'default',
}

export const ALASAN_RETUR: { value: string; label: string }[] = [
  { value: 'SALAH_KIRIM', label: 'Salah Kirim' },
  { value: 'TIDAK_LAKU', label: 'Tidak Laku' },
  { value: 'LAINNYA', label: 'Lainnya' },
]

export const alasanLabel = (value: string) => ALASAN_RETUR.find((row) => row.value === value)?.label ?? value

export interface ReturLine {
  barang: string
  nama: string
  satuan: string
  qty_diajukan: number
  qty_diterima: number | null
}

export interface Retur {
  id: string
  type: ReturType
  type_label: string
  tanggal: string
  alasan: string
  keterangan: string
  state: string
  sumber: string
  tujuan: string
  user: string
  dibuat: string
  penghitung: string | null
  penghitung_nama?: string | null
  diterima: string | null
  dihitung: string | null
  qty_diajukan: number
  qty_diterima: number | null
  can_cancel: boolean
  nota: boolean
  lines?: ReturLine[]
}

export interface SumberOption {
  id: string
  tujuan: string
  tanggal?: string
  customer?: string
}

export interface SumberLine {
  barang: string
  nama: string
  satuan: string
  bisa_diretur: number
  stock_out01: number
}

export interface SumberDetail {
  type: ReturType
  sumber: SumberOption
  lines: SumberLine[]
}

export interface ReturHeaderInput {
  sumber: string
  tanggal: string
  alasan: string
  keterangan: string
}

export interface ReturPreview {
  lines: { barang: string; nama: string; satuan: string; qty: number; bisa_diretur: number }[]
  errors: RowError[]
  can_post: boolean
}

export function listRetur(params: { page?: number; type?: string; state?: string; q?: string }) {
  return json<{ count: number; results: Retur[] }>(`${CUSTOMER}/?${searchOf(params)}`)
}

export const getRetur = (id: string) => json<Retur>(`${CUSTOMER}/${enc(id)}/`)
export const cancelRetur = (id: string) => send<Retur>(`${CUSTOMER}/${enc(id)}/cancel/`, 'POST')
export const notaReturPath = (id: string) => `${CUSTOMER}/${enc(id)}/nota/`

export const listSumber = (type: ReturType, q: string) =>
  json<{ results: SumberOption[] }>(`${CUSTOMER}/sumber/?${searchOf({ type, q })}`)
export const getSumber = (type: ReturType, id: string) => json<SumberDetail>(`${CUSTOMER}/sumber/${type}/${enc(id)}/`)

export const previewRetur = (type: ReturType, header: ReturHeaderInput, lines: { barang: string; qty: string }[]) =>
  send<ReturPreview>(`${CUSTOMER}/preview/`, 'POST', { type, header, lines })
export const createRetur = (type: ReturType, header: ReturHeaderInput, lines: { barang: string; qty: string }[]) =>
  send<Retur>(`${CUSTOMER}/`, 'POST', { type, header, lines })

// Purchase retur (PR) ----------------------------------------------------------------------

export interface PurchaseReturLine {
  barang: string
  nama: string
  satuan: string
  qty: number
  dpp: string
  ppn: string
}

export interface PurchaseRetur {
  id: string
  supplier: string
  supplier_nama: string
  tanggal: string
  alasan: string
  keterangan: string
  user: string
  dibuat: string
  qty: number
  dpp: string
  ppn: string
  lines?: PurchaseReturLine[]
}

export interface PurchaseReturHeaderInput {
  supplier: string
  tanggal: string
  alasan: string
  keterangan: string
}

export interface PurchaseReturPreview {
  supplier: string | null
  supplier_nama: string | null
  lines: (PurchaseReturLine & { tersedia: number })[]
  errors: RowError[]
  can_post: boolean
}

export function listPurchaseRetur(params: { page?: number; q?: string }) {
  return json<{ count: number; results: PurchaseRetur[] }>(`${PEMBELIAN}/?${searchOf(params)}`)
}

export const getPurchaseRetur = (id: string) => json<PurchaseRetur>(`${PEMBELIAN}/${enc(id)}/`)
export const notaPurchaseReturPath = (id: string) => `${PEMBELIAN}/${enc(id)}/nota/`

export const previewPurchaseRetur = (header: PurchaseReturHeaderInput, lines: Record<string, string>[]) =>
  send<PurchaseReturPreview>(`${PEMBELIAN}/preview/`, 'POST', { header, lines })
export const createPurchaseRetur = (header: PurchaseReturHeaderInput, lines: Record<string, string>[]) =>
  send<PurchaseRetur>(`${PEMBELIAN}/`, 'POST', { header, lines })
