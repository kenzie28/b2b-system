import { json, request, send } from '../api/client.ts'


const BASE = '/api/gudang'
const enc = encodeURIComponent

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

type Peran = 'LANTAI' | 'RAK' | 'RAK_NONAKTIF' | 'PACKING'

/** dari role -> ke roles allowed (mirrors core/gudang/service.py ALLOWED). Rusak and hilang are not lokasi. */
export const ALLOWED: Record<Peran, Peran[]> = {
  LANTAI: ['RAK'],
  RAK: ['RAK', 'LANTAI'],
  RAK_NONAKTIF: ['RAK', 'LANTAI'],
  PACKING: ['RAK', 'LANTAI'],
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

interface MoveLine {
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

/** One rak on the Denah Gudang. Lengths in cm; (x, y) is its centre; rotasi in degrees clockwise. */
export interface DenahRakRow {
  label: string
  x: number
  y: number
  panjang: number
  lebar: number
  rotasi: number
  lokasi: string | null
}

/** A LokasiStock of tipe RAK, with what sits on it now. */
export interface RakLokasi {
  id: string
  nama: string
  aktif: boolean
  qty: number
  barang: number
}

/** One blok of the Denah Gudang (a floor or a hall). Saved on its own, with its own versi. */
export interface DenahBlokData {
  id: number
  nama: string
  urutan: number
  versi: number
  diubah: string | null
  diubah_oleh: { id: string; nama: string } | null
  /** [[x, y], ...] in cm. Empty until the first save. */
  outline: [number, number][]
  rak: DenahRakRow[]
}

interface DenahData {
  blok: DenahBlokData[]
  lokasi: RakLokasi[]
}

interface DenahBlokResponse {
  blok: DenahBlokData
  lokasi: RakLokasi[]
}

export const getDenah = () => json<DenahData>(`${BASE}/denah/`)
export const getBlok = (id: number) => json<DenahBlokResponse>(`${BASE}/denah/${id}/`)
export const createBlok = (nama: string) => send<DenahBlokResponse>(`${BASE}/denah/`, 'POST', { nama })
export const saveBlok = (id: number, body: { versi: number; outline: [number, number][]; rak: DenahRakRow[] }) =>
  send<DenahBlokResponse>(`${BASE}/denah/${id}/`, 'PUT', body)
export const renameBlok = (id: number, nama: string) => send<DenahBlokResponse>(`${BASE}/denah/${id}/`, 'PATCH', { nama })
export const deleteBlok = async (id: number) => {
  await request(`${BASE}/denah/${id}/`, { method: 'DELETE' })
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
