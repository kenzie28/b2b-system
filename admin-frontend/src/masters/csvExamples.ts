import type { CsvExample } from '../components/ExampleSheet.tsx'
import type { Column } from './types.ts'

/** Sample ids per master path, so the example looks like real rows. */
const IDS: Record<string, [string, string]> = {
  suppliers: ['SUP1', 'SUP2'],
  customers: ['CUST01', 'CUST02'],
  barang: ['0001001', '0001002'],
  'lokasi-stock': ['RAK01', 'RAK02'],
  'konsinyasi-lokasi': ['KNS01', 'KNS02'],
  'online-stores': ['01', '02'],
  'customer-lokasi': ['CUST11', 'CUST12'],
}

/** Per-path samples that win over SAMPLES (a kemasan tier is never the base unit PCS). */
const PATH_SAMPLES: Record<string, Record<string, [string, string]>> = {
  'barang-kemasan': { satuan: ['BOX', 'KARTON'], isi: ['12', '120'] },
  'customer-lokasi': { nama: ['Toko Maju Blok A', 'Toko Maju Blok B'] },
}

/** Two sample values per column name; anything not listed falls back on its kind. */
const SAMPLES: Record<string, [string, string]> = {
  nama: ['Contoh Satu', 'Contoh Dua'],
  name: ['Toko Online Satu', 'Toko Online Dua'],
  npwp: ['012345678901000', ''],
  alamat: ['Jl. Contoh No. 1', ''],
  kota: ['Jakarta', 'Bandung'],
  no_telp: ['0215551234', ''],
  email: ['info@contoh.co.id', ''],
  keterangan: ['', ''],
  termin_hari: ['30', ''],
  limit_kredit: ['5000000', ''],
  barcode: ['8991234567890', ''],
  satuan: ['PCS', 'BOX'],
  supplier_default: ['SUP1', 'SUP1'],
  customer_lokasi: ['CUST11', 'CUST12'],
  blokir: ['0', '2'],
  alamat_toko: ['Jl. Toko No. 1', 'Jl. Toko No. 2'],
  alamat_kirim: ['Jl. Gudang No. 1', 'Jl. Toko No. 2'],
  nama_pic: ['Ani', 'Rudi'],
  jabatan_pic: ['Kepala Toko', ''],
  jabatan: ['Sales', ''],
  no_hp: ['081234567890', ''],
  pic_nama: ['Budi', 'Sari'],
  pic_jabatan: ['Sales', ''],
  pic_no_hp: ['081234567890', '081298765432'],
  pic_email: ['budi@contoh.co.id', ''],
}

function sample(column: Column, row: 0 | 1, path: string): string {
  if (column.name === 'id' && IDS[path]) {
    return IDS[path][row]
  }
  const forPath = PATH_SAMPLES[path]?.[column.name]
  if (forPath) {
    return forPath[row]
  }
  if (SAMPLES[column.name]) {
    return SAMPLES[column.name][row]
  }
  switch (column.kind) {
    case 'boolean':
      return column.default ?? '1'
    case 'date':
      return row === 0 ? '2026-12-13' : ''
    case 'money':
      return row === 0 ? '12500.00' : ''
    case 'choice':
      return column.choices[row % column.choices.length] ?? ''
    default:
      return ''
  }
}

const list = (names: string[]) => names.join(', ')

/** The example sheet and rules for one master (or a child, scoped to one parent) CSV. */
export function masterCsvExample(columns: Column[], path: string, scopedTo?: string): CsvExample {
  const notes: string[] = []
  const required = columns.filter((column) => column.required).map((column) => column.name)
  if (required.length) {
    notes.push(`Required: ${list(required)}. Other columns may be left out, but keep this order.`)
  }
  if (scopedTo) {
    notes.push(`Every row is added to ${scopedTo}; the file has no column for it.`)
  }
  const defaults = columns
    .filter((column) => column.default != null && column.default !== '')
    .map((column) => `${column.name} ${column.default === 'TODAY' ? 'today' : column.default}`)
  if (defaults.length) {
    notes.push(`Blank uses the default: ${list(defaults)}.`)
  }
  const flags = columns.filter((column) => column.kind === 'boolean').map((column) => column.name)
  if (flags.length) {
    notes.push(`${list(flags)}: 1 (yes) or 0 (no).`)
  }
  const dates = columns.filter((column) => column.kind === 'date').map((column) => column.name)
  if (dates.length) {
    notes.push(`${list(dates)}: YYYY-MM-DD.`)
  }
  for (const column of columns.filter((item) => item.kind === 'choice')) {
    notes.push(`${column.name}: ${column.choices.join(' or ')}.`)
  }
  if (columns.some((column) => column.kind === 'isi')) {
    notes.push(
      "isi: how many of the barang's own satuan are in one of this satuan (a box of 12 PCS is 12; a carton of 10 such boxes is 120). Each isi must be a multiple of the next smaller one.",
    )
  }
  if (columns.some((column) => column.name.startsWith('pic_'))) {
    notes.push(
      'The pic_ columns are the PIC of each row (at least one PIC is required); it becomes the default PIC. Add more PICs later on the PIC tab.',
    )
  }
  notes.push('Every row is checked first; if any row has an error nothing is saved.')
  return {
    columns: columns.map((column) => column.name),
    rows: [0, 1].map((row) => columns.map((column) => sample(column, row as 0 | 1, path))),
    notes,
  }
}
