import { json, searchOf, send } from '../api/client.ts'
import type { RowError } from '../api/errors.ts'


export type OrderType = 'SO' | 'KO' | 'TO' | 'OO'

export const ORDER_TYPES: { code: OrderType; label: string }[] = [
  { code: 'SO', label: 'Sales Order' },
  { code: 'KO', label: 'Konsinyasi Order' },
  { code: 'TO', label: 'Transfer Order' },
  { code: 'OO', label: 'Online Order' },
]

export const STATE_LABELS: Record<string, string> = {
  PENDING: 'Pending',
  PROSES_GUDANG: 'Proses Gudang',
  PROSES_CHECKER: 'Proses Checker',
  READY: 'Ready To Send',
  IN_DELIVERY: 'In Delivery',
  CLOSED: 'Closed',
  BATAL: 'Batal',
}

export const STATE_COLORS: Record<string, string> = {
  PENDING: 'gold',
  PROSES_GUDANG: 'blue',
  PROSES_CHECKER: 'geekblue',
  READY: 'cyan',
  IN_DELIVERY: 'purple',
  CLOSED: 'green',
  BATAL: 'default',
}

export const ALASAN_LABELS: Record<string, string> = {
  STOCK_KOSONG: 'Stock Kosong',
  DI_BAWAH_MIN_QTY: 'Di Bawah Min Qty',
  STOCK_KURANG: 'Stock Kurang',
}

export const ALASAN_COLORS: Record<string, string> = {
  STOCK_KOSONG: 'red',
  DI_BAWAH_MIN_QTY: 'volcano',
  STOCK_KURANG: 'orange',
}

export interface OrderLine {
  barang: string
  nama: string
  satuan: string
  qty_diminta: number
  min_qty_diminta?: number
  /** Snapshot at allocation; null while PENDING. */
  qty_komputer: number | null
  qty_alokasi: number | null
  msrp?: string
  diskon?: string
  hrg_jual?: string
  diskon_nominal?: string
  /** Live computer stock, only on a PENDING order. */
  computer_stock?: number
  /** Stock this PENDING order holds (Reserve stock). It has no work order until it is allocated. */
  qty_reserved?: number
  /** Once allocated: the work order line, always equal to qty_alokasi. */
  qty_order?: number
  qty_ketemu?: number
}

export interface Order {
  id: string
  type: OrderType
  tanggal: string
  user: string
  dibuat: string
  update_terakhir: string
  no_sumber: string | null
  status_sumber: string
  customer_lokasi?: string
  customer_lokasi_nama?: string
  customer?: string
  customer_nama?: string
  customer_aktif?: boolean
  jenis_alamat?: string
  min_qty_ditunggu?: boolean
  batal?: boolean
  nama_pic?: string
  no_hp?: string
  online_store?: string
  online_store_name?: string
  platform?: string
  alamat: string
  state: string
  work_order: string | null
  order_ditolak: string | null
  can_cancel: boolean
  can_reserve: boolean
  qty_reserved: number
  can_delivery_edit?: boolean
  /** Order page only: its Sales / Online Retur, and whether a new one can be entered (SO, OO). */
  retur?: { id: string; state: string }[]
  can_retur?: boolean
  lines: OrderLine[]
}

export interface ReserveLine {
  barang: string
  nama: string
  qty_diminta: number
  qty_reserved: number
  computer_stock: number
  reserve: number
}

export interface ReservePreview {
  orders: { order: string; type: OrderType; tanggal: string; lines: ReserveLine[] }[]
  can_post: boolean
}

interface AllocationLine {
  barang: string
  nama: string
  qty_diminta: number
  min_qty_diminta: number | null
  qty_komputer: number
  qty_alokasi: number | null
  qty_ditolak: number | null
  alasan: string | null
}

/** The CSV preview's read-only run of the allocation rule, per order in file order. */
export interface AllocationPreview {
  grup: string
  result: 'PENDING' | 'ALLOCATE'
  lines: AllocationLine[]
}

interface OrderDitolakLine {
  barang: string
  nama: string
  satuan: string
  qty_diminta: number
  min_qty_diminta: number | null
  qty_komputer: number
  qty_alokasi: number
  qty_ditolak: number
  alasan: string
}

export interface OrderDitolak {
  id: string
  order: string
  type: OrderType
  tanggal: string
  user: string
  dibuat: string
  lines_count: number
  qty_ditolak: number
  customer?: string
  customer_nama?: string
  online_store?: string
  online_store_name?: string
  lines?: OrderDitolakLine[]
}

export interface Claim {
  id: number
  barang: string
  nama: string
  lokasi: string
  qty_reservasi: number
  qty_dipakai: number
  qty_dibatal: number
  qty_sisa: number
}

export interface WorkOrder {
  id: string
  order: string
  type: OrderType
  tanggal: string
  user: string
  state: string
  /** Picking on the warehouse app: who took it, when, when it was finished, and its packing area. */
  picker: string | null
  picker_nama: string | null
  diterima: string | null
  selesai: string | null
  packing: string | null
  /** The blind count on the warehouse app: who checked it and when; its Surat Jalan. */
  checker: string | null
  checker_nama: string | null
  checker_diterima: string | null
  checker_selesai: string | null
  surat_jalan: string | null
  loaded: boolean
  handed_off: boolean
  delivery_edit: string | null
  delivery_edits: { id: string; tanggal: string; alasan: string; user: string }[]
  lines: {
    id: number
    barang: string
    nama: string
    satuan: string
    qty_order: number
    qty_dipick: number
    qty_ketemu: number
    qty_hilang: number
    qty_terkirim: number | null
  }[]
  claims: Claim[]
  can_print: boolean
  can_load: boolean
  can_agree: boolean
  can_delivery_edit: boolean
  has_faktur: boolean
}

const post = <T>(path: string, body: unknown = {}) => send<T>(path, 'POST', body)

const enc = encodeURIComponent

export function listOrders(params: { page?: number; type?: string; state?: string; q?: string }) {
  const search = searchOf(params)
  return json<{ count: number; results: Order[] }>(`/api/sales/orders/?${search}`)
}

/** Jenis alamat, and what each one means for a lokasi customer. */
export const JENIS_ALAMAT: { value: string; label: string; source: string }[] = [
  { value: 'ALAMAT_KIRIM', label: 'Alamat Kirim', source: 'alamat_kirim of the lokasi customer' },
  { value: 'ALAMAT_TOKO', label: 'Alamat Toko', source: 'alamat_toko of the lokasi customer' },
  { value: 'ALAMAT_PT', label: 'Alamat PT', source: 'alamat of the customer' },
]

/** A lokasi customer to pick in the order upload window, with the address of each jenis alamat. */
export interface OrderLokasi {
  id: number
  customer: string
  customer_nama: string
  nama_pic: string
  no_hp: string
  konsinyasi_lokasi: string | null
  alamat: Record<string, string>
}

export const listOrderLokasi = (type: OrderType) =>
  json<{ results: OrderLokasi[] }>(`/api/sales/orders/lokasi/?type=${type}`)

export const getOrder = (id: string) => json<Order>(`/api/sales/orders/${enc(id)}/`)

export const updateAlamat = (id: string, jenis_alamat: string) =>
  send<Order>(`/api/sales/orders/${enc(id)}/alamat/`, 'PATCH', { jenis_alamat })

export const cancelOrder = (id: string) => post<Order>(`/api/sales/orders/${enc(id)}/cancel/`)

export const previewReserve = (orders: string[]) => post<ReservePreview>('/api/sales/orders/reserve/preview/', { orders })

export const postReserve = (orders: string[]) =>
  post<{ orders: { order: string; reserved: number }[] }>('/api/sales/orders/reserve/', { orders })

export function listOrderDitolak(params: {
  page?: number
  type?: string
  customer?: string
  online_store?: string
  order?: string
  tanggal_dari?: string
  tanggal_sampai?: string
}) {
  const search = searchOf(params)
  return json<{ count: number; results: OrderDitolak[] }>(`/api/sales/order-ditolak/?${search}`)
}

export const getOrderDitolak = (id: string) => json<OrderDitolak>(`/api/sales/order-ditolak/${enc(id)}/`)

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

