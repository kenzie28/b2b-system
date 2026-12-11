import { request } from '../masters/api.ts'

export { downloadCsv, errorsOf } from '../masters/api.ts'

const BASE = '/api/gudang'
const enc = encodeURIComponent

async function json<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init)
  return (await response.json()) as T
}

const send = <T>(path: string, method: string, body: unknown = {}) =>
  json<T>(path, { method, body: JSON.stringify(body) })

function query(params: Record<string, string | number | undefined>) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') {
      search.set(key, String(value))
    }
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export type Peran = 'LANTAI' | 'RAK' | 'RAK_NONAKTIF' | 'PACKING'

/** dari role -> ke roles allowed (mirrors core/gudang/service.py ALLOWED). Rusak and lost are not lokasi. */
export const ALLOWED: Record<Peran, Peran[]> = {
  LANTAI: ['RAK'],
  RAK: ['RAK', 'LANTAI'],
  RAK_NONAKTIF: ['RAK', 'LANTAI'],
  PACKING: ['RAK', 'LANTAI'],
}

/** Rusak (BR) or lost (BL): stock that left every lokasi. See core/gudang/writeoff.py. */
export type Jenis = 'rusak' | 'lost'

export interface WriteOff {
  id: string
  tanggal: string
  user: string
  barang: string
  nama: string
  lokasi: string
  /** > 0 taken off the lokasi, < 0 put back on it (kembali). */
  qty: number
  sumber: string | null
  keterangan: string
}

export interface WriteOffLine {
  barang: string
  lokasi: string
  qty: string
  keterangan: string
}

export interface Lokasi {
  id: string
  nama: string
  peran: Peran
  peran_label: string
  aktif: boolean
}

export interface StockRow {
  barang: string
  nama: string
  barcode: string
  lokasi: string
  lokasi_nama: string
  peran: Peran
  peran_label: string
  qty: number
  diklaim: number
  tersedia: number
  masuk_sejak: string | null
  sisa_packing: number | null
}

export interface BelumDiRakRow {
  barang: string
  nama: string
  barcode: string
  lokasi: string
  qty: number
  diklaim: number
  tersedia: number
  masuk_sejak: string | null
  umur_jam: number | null
  merah: boolean
  saran_rak: string | null
}

export interface Move {
  id: string
  tanggal: string
  user: string
  barang: string
  nama: string
  dari: string
  ke: string
  qty: number
}

export interface MoveLine {
  barang: string
  dari: string
  ke: string
  qty: string
}

export interface BarcodeDetail {
  id: string
  nama: string
  barcode: string
  aktif: boolean
  stock: { lokasi: string; qty: number }[]
  qty_gudang: number
  ganda: { id: string; nama: string; aktif: boolean }[]
  histori: { barcode_lama: string; barcode_baru: string; sumber: string; user: string; waktu: string }[]
}

export interface GandaGroup {
  barcode: string
  barang: { id: string; nama: string; aktif: boolean; stock: number; tanggal_terakhir_datang: string | null }[]
}

export const ringkasan = () => json<{ belum_di_rak_merah: number; barcode_ganda: number }>(`${BASE}/ringkasan/`)
export const listLokasi = () => json<Lokasi[]>(`${BASE}/lokasi/`)
export const listMoves = (params: { page?: number; barang?: string; lokasi?: string; user?: string; dari_tanggal?: string; sampai_tanggal?: string }) =>
  json<{ count: number; results: Move[] }>(`${BASE}/pindah/${query(params)}`)
export const postMoves = (lines: MoveLine[]) =>
  send<{ moves: Move[]; work_orders: string[] }>(`${BASE}/pindah/`, 'POST', { lines })
export const availableFor = (barang: string) =>
  json<{ rows: StockRow[]; saran_rak: string | null }>(`${BASE}/available/${query({ barang })}`)
export const belumDiRak = () => json<BelumDiRakRow[]>(`${BASE}/belum-di-rak/`)
export const stockPerLokasi = (params: { barang?: string; lokasi?: string }) =>
  json<StockRow[]>(`${BASE}/stock/${query(params)}`)
export const barcodeDetail = (id: string) => json<BarcodeDetail>(`${BASE}/barcode/${enc(id)}/`)
export const barcodeCheck = (barcode: string, barang: string) =>
  json<{ barcode: string; masalah: string | null; dipakai: { id: string; nama: string; aktif: boolean }[] }>(
    `${BASE}/barcode/cek/${query({ barcode, barang })}`,
  )
export const barcodeSuggest = (id: string) => json<{ barcode: string }>(`${BASE}/barcode/${enc(id)}/saran/`)
export const cetakBarcode = (id: string, body: { barcode?: string; otomatis?: boolean }) =>
  send<BarcodeDetail>(`${BASE}/barcode/${enc(id)}/cetak/`, 'POST', body)
export const listWriteOffs = (jenis: Jenis, params: { page?: number; barang?: string }) =>
  json<{ count: number; results: WriteOff[]; saldo: { barang: string; nama: string; qty: number }[] }>(
    `${BASE}/${jenis}/${query(params)}`,
  )
export const postWriteOffs = (jenis: Jenis, lines: WriteOffLine[]) =>
  send<{ rows: WriteOff[] }>(`${BASE}/${jenis}/`, 'POST', { lines })
export const postKembali = (jenis: Jenis, lines: WriteOffLine[]) =>
  send<{ rows: WriteOff[]; work_orders: string[] }>(`${BASE}/${jenis}/kembali/`, 'POST', { lines })
export const barcodeGanda = () => json<GandaGroup[]>(`${BASE}/barcode/ganda/`)

export function formatUmur(hours: number | null) {
  if (hours === null) {
    return '-'
  }
  const days = Math.floor(hours / 24)
  return days ? `${days} d ${hours % 24} h` : `${hours} h`
}

export function formatWhen(value: string | null) {
  if (!value) {
    return '-'
  }
  return new Date(value).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' })
}
