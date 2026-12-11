import { request } from '../masters/api.ts'
import type { RowError } from '../masters/types.ts'

export { downloadCsv, errorsOf } from '../masters/api.ts'

export type OrderType = 'SO' | 'KO' | 'TO' | 'OO'

export const ORDER_TYPES: { code: OrderType; label: string }[] = [
  { code: 'SO', label: 'Sales Order' },
  { code: 'KO', label: 'Konsinyasi Order' },
  { code: 'TO', label: 'Transfer Order' },
  { code: 'OO', label: 'Online Order' },
]

export const STATE_LABELS: Record<string, string> = {
  ENTERED: 'Entered',
  WAITING: 'Waiting',
  BLOCKED: 'Blocked',
  PICKING: 'Picking',
  READY: 'Ready To Send',
  IN_DELIVERY: 'In Delivery',
  CLOSED: 'Closed',
}

export const STATE_COLORS: Record<string, string> = {
  ENTERED: 'default',
  WAITING: 'gold',
  BLOCKED: 'red',
  PICKING: 'blue',
  READY: 'cyan',
  IN_DELIVERY: 'purple',
  CLOSED: 'green',
}

export const LINE_FIELDS: Record<OrderType, string[]> = {
  SO: ['barang', 'qty', 'min_qty', 'msrp', 'diskon'],
  KO: ['barang', 'qty', 'min_qty'],
  TO: ['barang', 'qty', 'min_qty'],
  OO: ['barang', 'qty', 'hrg_jual', 'diskon_nominal'],
}

export interface OrderLine {
  barang: string
  nama: string
  satuan: string
  qty: number
  min_qty?: number
  msrp?: string
  diskon?: string
  hrg_jual?: string
  diskon_nominal?: string
  computer_stock: number
  qty_work_order?: number
  qty_ketemu?: number
  selisih?: number
}

export interface Order {
  id: string
  type: OrderType
  tanggal: string
  user: string
  dibuat: string
  update_terakhir: string
  customer_lokasi?: number
  customer?: string
  customer_nama?: string
  customer_aktif?: boolean
  jenis_alamat?: string
  min_qty_ditunggu?: boolean
  nama_pic?: string
  no_hp?: string
  online_store?: string
  online_store_name?: string
  platform?: string
  alamat: string
  state: string
  work_order: string | null
  can_delivery_edit?: boolean
  lines: OrderLine[]
}

export interface PlanRow {
  barang: string
  nama: string
  barang_aktif: boolean
  qty: number
  min_qty: number | null
  computer_stock: number
  result: 'SHIP' | 'WAIT' | 'REMOVE'
  promised: number | null
  promised_default: number | null
  need: number
  purchase: { kind: string; qty?: number; supplier?: string; purchase_orders?: string[] } | null
  slices: { lokasi: string; qty: number }[]
}

export interface Plan {
  order: string
  type: OrderType
  outcome: 'HOLD' | 'RESERVE' | null
  rows: PlanRow[]
  purchase_orders: { supplier: string; dpp: string; lines: { barang: string; qty: number; dpp: string }[] }[]
  errors: RowError[]
  can_post: boolean
  blocked_reason: string | null
}

export interface Claim {
  id: string
  barang: string
  nama: string
  lokasi: string
  gudang: string | null
  qty: number
  qty_sisa: number
}

export interface WorkOrder {
  id: string
  order: string
  type: OrderType
  tanggal: string
  user: string
  state: string
  checked_out: boolean
  loaded: boolean
  handed_off: boolean
  delivery_edit: string | null
  delivery_edits: { id: string; tanggal: string; alasan: string; user: string }[]
  lines: {
    id: number
    barang: string
    nama: string
    satuan: string
    qty_diminta: number
    qty_ketemu: number
    qty_hilang: number
    qty_terkirim: number | null
  }[]
  claims: Claim[]
  can_cancel: boolean
  can_checkout: boolean
  can_print: boolean
  can_load: boolean
  can_agree: boolean
  can_delivery_edit: boolean
  has_faktur: boolean
}

async function json<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init)
  return (await response.json()) as T
}

function post<T>(path: string, body: unknown = {}): Promise<T> {
  return json<T>(path, { method: 'POST', body: JSON.stringify(body) })
}

const enc = encodeURIComponent

export function listOrders(params: { page?: number; type?: string; state?: string; q?: string }) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value) {
      search.set(key, String(value))
    }
  }
  return json<{ count: number; results: Order[] }>(`/api/sales/orders/?${search}`)
}

export const getOrder = (id: string) => json<Order>(`/api/sales/orders/${enc(id)}/`)

export const updateOrder = (id: string, header: unknown, lines: unknown[]) =>
  json<Order>(`/api/sales/orders/${enc(id)}/`, { method: 'PUT', body: JSON.stringify({ header, lines }) })

export const deleteOrder = (id: string) => json<unknown>(`/api/sales/orders/${enc(id)}/`, { method: 'DELETE' })

export const updateAlamat = (id: string, jenis_alamat: string) =>
  json<Order>(`/api/sales/orders/${enc(id)}/alamat/`, { method: 'PATCH', body: JSON.stringify({ jenis_alamat }) })

export const previewStockCheck = (id: string, promised: Record<string, number>) =>
  post<Plan>(`/api/sales/orders/${enc(id)}/stock-check/preview/`, { promised })

export const postStockCheck = (id: string, promised: Record<string, number>, expected_stock: Record<string, number>) =>
  post<{ plan: Plan; work_order: string | null; purchase_orders: string[] }>(
    `/api/sales/orders/${enc(id)}/stock-check/`,
    { promised, expected_stock },
  )

export async function gridCsv(grid: string, file: File) {
  const body = new FormData()
  body.append('file', file)
  return json<{ rows: Record<string, string>[]; errors: RowError[] }>(`/api/sales/grid-csv/?grid=${enc(grid)}`, {
    method: 'POST',
    body,
  })
}

export const getWorkOrder = (id: string) => json<WorkOrder>(`/api/sales/work-orders/${enc(id)}/`)

export const woPost = <T = Record<string, unknown>>(id: string, action: string, body: unknown = {}) =>
  post<T>(`/api/sales/work-orders/${enc(id)}/${action}/`, body)

export const woGet = <T = Record<string, unknown>>(id: string, action: string) =>
  json<T>(`/api/sales/work-orders/${enc(id)}/${action}/`)

export const salesJson = json
export const salesPost = post
