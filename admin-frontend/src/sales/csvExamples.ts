import type { CsvExample } from '../components/ExampleSheet.tsx'
import type { OrderType } from './api.ts'

export type { CsvExample }

const CUSTOMER_NOTES = [
  'Pick the customer lokasi and jenis alamat above: they apply to every order of the file, so they are not columns.',
  'Rows with the same grup become one order; tanggal and min_qty_ditunggu must match inside a grup.',
  'Required: grup, tanggal (YYYY-MM-DD), barang, qty_diminta.',
  'min_qty_ditunggu is 1 or 0 (blank = 0). min_qty_diminta is blank or 0 to qty_diminta.',
  'Each order is allocated at confirm, in file order: a line with no stock, or stock below min_qty_diminta, is rejected; a short line gets what is in stock. Rejected qty goes to Order Ditolak.',
  'With min_qty_ditunggu = 1, an order with any line below its min_qty_diminta is Pending instead, and is allocated automatically when stock goes up.',
]

export const ORDER_EXAMPLES: Record<OrderType, CsvExample> = {
  SO: {
    columns: ['grup', 'tanggal', 'min_qty_ditunggu', 'barang', 'qty_diminta', 'min_qty_diminta', 'msrp', 'diskon'],
    rows: [
      ['A', '2026-12-11', '0', '0001001', '10', '5', '125000', '10'],
      ['A', '2026-12-11', '0', '0001002', '4', '', '', ''],
      ['B', '2026-12-11', '1', '0001003', '6', '6', '98000', '0'],
    ],
    notes: [...CUSTOMER_NOTES, 'msrp blank = barang retail price. diskon is a percent (blank = 0).'],
  },
  KO: {
    columns: ['grup', 'tanggal', 'min_qty_ditunggu', 'barang', 'qty_diminta', 'min_qty_diminta'],
    rows: [
      ['A', '2026-12-11', '0', '0001001', '12', ''],
      ['A', '2026-12-11', '0', '0001002', '8', '4'],
    ],
    notes: [...CUSTOMER_NOTES, 'Only a lokasi customer with exactly one active konsinyasi lokasi can be picked.'],
  },
  TO: {
    columns: ['grup', 'tanggal', 'min_qty_ditunggu', 'barang', 'qty_diminta', 'min_qty_diminta'],
    rows: [
      ['A', '2026-12-11', '0', '0001001', '20', ''],
      ['B', '2026-12-12', '1', '0001003', '3', '3'],
    ],
    notes: CUSTOMER_NOTES,
  },
  OO: {
    columns: ['grup', 'tanggal', 'online_store', 'barang', 'qty_diminta', 'hrg_jual', 'diskon_nominal'],
    rows: [
      ['INV-1001', '2026-12-11', '01', '0001001', '1', '125000', '5000'],
      ['INV-1001', '2026-12-11', '01', '0001002', '2', '', ''],
      ['INV-1002', '2026-12-11', '02', '0001003', '1', '98000', '0'],
    ],
    notes: [
      'Rows with the same grup become one order; tanggal and online_store must match inside a grup.',
      'Required: grup, tanggal (YYYY-MM-DD), online_store (store id), barang, qty_diminta.',
      'hrg_jual blank = barang retail price. diskon_nominal is an amount for the line (blank = 0), at most hrg_jual × qty_diminta.',
      'Each order is allocated at confirm, in file order: a line with no stock is rejected, a short line gets what is in stock. Rejected qty goes to Order Ditolak.',
    ],
  },
}

export const KONSINYASI_EXAMPLE: CsvExample = {
  columns: ['periode', 'lokasi', 'barang', 'qty', 'hrg_jual', 'diskon_persentase'],
  rows: [
    ['2026-11-01', 'KNS01', '0001001', '7', '125000', '0'],
    ['2026-11-01', 'KNS01', '0001002', '3', '', ''],
  ],
  notes: [
    'One document per periode + lokasi. periode is the 1st of the month (YYYY-MM-01).',
    'Required: periode, lokasi, barang, qty.',
  ],
}

export const TUGAS_OPNAME_EXAMPLE: CsvExample = {
  columns: ['lokasi', 'karyawan_id'],
  rows: [
    ['RAK01', '1023'],
    ['RAK02', '1047'],
  ],
}
