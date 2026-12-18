import { json, searchOf, send } from '../api/client.ts'


export type PoStatus = 'OPEN' | 'RECEIVED' | 'CANCELLED'

export const STATUS_LABELS: Record<PoStatus, string> = {
  OPEN: 'Open',
  RECEIVED: 'Received',
  CANCELLED: 'Cancelled',
}

export const STATUS_COLORS: Record<PoStatus, string> = {
  OPEN: 'blue',
  RECEIVED: 'green',
  CANCELLED: 'default',
}

export const KETERANGAN: { value: string; label: string }[] = [
  { value: 'SALAH_KIRIM', label: 'Salah Kirim' },
  { value: 'BARANG_RUSAK', label: 'Barang Rusak' },
]

export interface PoLine {
  barang: string
  nama: string
  barcode: string
  satuan: string
  aktif: boolean
  qty: number
  dpp: string
  ppn: string
}

export interface ReceiptRow {
  barang: string
  nama: string
  po_qty: number
  pb_qty: number
  qty_now: number
  dpp_now: string
  ppn_now: string
}

export interface Edit {
  id: string
  tanggal_edit: string
  tanggal_dokumen: string
  keterangan: string
  user: string
  dpp_selisih: string
  ppn_selisih: string
  lines: { barang: string; qty_delta: number; dpp_terbaru: string; ppn_terbaru: string }[]
}

export interface PurchaseOrder {
  id: string
  supplier: string
  supplier_nama: string
  supplier_aktif: boolean
  termin_hari: number
  tanggal: string
  dpp: string
  ppn: string
  status: PoStatus
  user: string
  dibuat: string
  update_terakhir: string
  lines?: PoLine[]
  penerimaan?: {
    id: string
    tanggal: string
    user: string
    gudang: string
    dpp_final: string
    ppn_final: string
    dpp_now: string
    ppn_now: string
  } | null
  receipt?: ReceiptRow[]
  edits?: Edit[]
  released_work_orders?: string[]
  /** Saran Purchase Order ids this PO was made from. */
  saran?: number[]
}

/** A suggestion to buy what an Order Ditolak line did not get (core/purchasing/saran.py). */
export interface Saran {
  id: number
  barang: string
  nama: string
  satuan: string
  aktif: boolean
  supplier: string
  supplier_nama: string
  last_price: string
  qty: number
  alasan: string
  order_ditolak: string
  order: string
  dibuat: string
  status: SaranStatus
  purchase_order: string | null
  dismissed_by: string | null
  dismissed_at: string | null
  alasan_dismiss: string
  /** Set on a saran remade after a Penerimaan Barang Edit lowered a received qty. */
  asal: number | null
  penerimaan_barang_edit: string | null
}

/** Stored on the saran; it is never deleted. */
export type SaranStatus = 'PENDING' | 'DALAM_PROSES' | 'FULFILLED' | 'DISMISSED'

export const SARAN_STATUS_LABELS: Record<SaranStatus, string> = {
  PENDING: 'Pending',
  DALAM_PROSES: 'Dalam Proses',
  FULFILLED: 'Fulfilled',
  DISMISSED: 'Dismissed',
}

export const SARAN_STATUS_COLORS: Record<SaranStatus, string> = {
  PENDING: 'gold',
  DALAM_PROSES: 'blue',
  FULFILLED: 'green',
  DISMISSED: 'default',
}

export type SaranCounts = Record<SaranStatus, number>

export interface SaranSupplier {
  supplier: string
  nama: string
  aktif: boolean
  saran: number
  barang: number
  qty: number
}

/** What the Saran page hands the Purchase Order form (router state). */
export interface SaranPrefill {
  supplier: string
  saran: number[]
  lines: { barang: string; nama: string; satuan: string; aktif: boolean; price: string; qty: number }[]
}

export interface BarangOption {
  id: string
  nama: string
  barcode: string
  satuan: string
  aktif: boolean
  last_price: string
}

/** The one warehouse, and its rak. */
export interface Gudang {
  id: string
  nama: string
  ready: boolean
  rak: { id: string; nama: string }[]
}

const BASE = '/api/purchasing'
const enc = encodeURIComponent

export function listPurchaseOrders(params: { page?: number; status?: string; q?: string }) {
  const search = searchOf(params)
  return json<{ count: number; results: PurchaseOrder[] }>(`${BASE}/purchase-orders/?${search}`)
}

export const getPurchaseOrder = (id: string) => json<PurchaseOrder>(`${BASE}/purchase-orders/${enc(id)}/`)
export const createPurchaseOrder = (header: unknown, lines: unknown[]) =>
  send<PurchaseOrder>(`${BASE}/purchase-orders/`, 'POST', { header, lines })
export const updatePurchaseOrder = (id: string, header: unknown, lines: unknown[]) =>
  send<PurchaseOrder>(`${BASE}/purchase-orders/${enc(id)}/`, 'PUT', { header, lines })
export const cancelPurchaseOrder = (id: string) => send<PurchaseOrder>(`${BASE}/purchase-orders/${enc(id)}/cancel/`, 'POST')
export const receivePurchaseOrder = (id: string, body: unknown) =>
  send<PurchaseOrder>(`${BASE}/purchase-orders/${enc(id)}/receive/`, 'POST', body)
export const correctPurchaseOrder = (id: string, body: unknown) =>
  send<PurchaseOrder>(`${BASE}/purchase-orders/${enc(id)}/corrections/`, 'POST', body)

export const lookupSuppliers = (q: string) =>
  json<{ id: string; nama: string; termin_hari: number }[]>(`${BASE}/lookup/suppliers/?q=${enc(q)}`)
export const lookupBarang = (q: string, supplier: string) =>
  json<BarangOption[]>(`${BASE}/lookup/barang/?q=${enc(q)}&supplier=${enc(supplier)}`)
export const getGudang = () => json<Gudang>(`${BASE}/lookup/gudang/`)

export const listSaranSuppliers = () =>
  json<{ results: SaranSupplier[]; counts: SaranCounts; can_dismiss: boolean }>(`${BASE}/saran/suppliers/`)
export const listSaranForSupplier = (supplier: string) =>
  json<{ results: Saran[] }>(`${BASE}/saran/suppliers/${enc(supplier)}/`)
export function listSaran(params: { page?: number; status?: string; q?: string }) {
  const search = searchOf(params)
  return json<{ count: number; results: Saran[]; counts: SaranCounts; can_dismiss: boolean }>(`${BASE}/saran/?${search}`)
}

/** Only for people on the System Controls dismiss list (and the system admin). */
export const dismissSaran = (saran: number[], alasan: string) =>
  send<{ dismissed: number[]; counts: SaranCounts }>(`${BASE}/saran/dismiss/`, 'POST', { saran, alasan })
