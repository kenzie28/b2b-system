import type { RowError } from '../api/errors.ts'

export interface Column {
  name: string
  kind: string
  required: boolean
  max_length: number | null
  length: number | null
  default: string | null
  choices: string[]
  long_text: boolean
  nullable: boolean
  immutable: boolean
  locked_after_create: boolean
}

export interface ChildSpec {
  key: string
  label: string
  path: string
  parent_field: string
  form_key: string
  columns: Column[]
  /** Its tab on the parent's detail page: PIC, Lokasi, Kemasan. */
  tab_label: string
  /** Shown in the tab's table, never edited (Kemasan: rincian). */
  read_only: string[]
  /** A row can be deleted from its edit window (Kemasan only). */
  deletable: boolean
}

export interface MasterSpec {
  key: string
  label: string
  path: string
  business_id: boolean
  columns: Column[]
  /** The CSV file's columns: the master's own plus pic_<name> (one PIC per row) for Supplier and Customer. */
  csv_columns: Column[]
  list_columns: string[]
  filters: string[]
  read_only: string[]
  children: ChildSpec[]
}

export interface Schema {
  today: string
  masters: MasterSpec[]
}

export interface MasterRecord {
  id: string | number
  [key: string]: unknown
}

export interface ListResponse {
  count: number
  results: MasterRecord[]
}

export interface Preview {
  data_rows: number
  preview_rows: Array<Record<string, string>>
  errors: RowError[]
  can_confirm: boolean
  detail?: string
}
