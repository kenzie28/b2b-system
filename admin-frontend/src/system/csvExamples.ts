import type { CsvExample } from '../components/ExampleSheet.tsx'

export const AKSES_GUDANG_EXAMPLE: CsvExample = {
  columns: ['id_karyawan', 'picker', 'checker', 'retur'],
  rows: [
    ['0000011', 'TRUE', 'FALSE', 'FALSE'],
    ['0000012', 'TRUE', 'TRUE', 'FALSE'],
    ['0000014', 'FALSE', 'FALSE', 'TRUE'],
  ],
  notes: [
    'id_karyawan: 7 digits. Keep the leading zeros: in a spreadsheet, set the column to Text.',
    'picker, checker and retur: TRUE or FALSE. retur may be left out (FALSE).',
    'Each person in the file is added to the list, or gets these ticks if already on it. Nobody is taken off the list.',
    'Any mistake refuses the whole file. Nothing is saved until you press Save List.',
  ],
}
