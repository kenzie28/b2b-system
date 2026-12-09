import dayjs from 'dayjs'
import type { ChildSpec, Column, RowError } from './types.ts'

export function formatError(error: RowError): string {
  const parts: string[] = []
  if (error.row != null) {
    parts.push(`row ${error.row}`)
  }
  if (error.child) {
    parts.push(error.child)
  }
  if (error.index != null) {
    parts.push(String(error.index + 1))
  }
  if (error.field) {
    parts.push(error.field)
  }
  const where = parts.join(' ')
  return where ? `${where}: ${error.message}` : error.message
}

export function isBlankValue(column: Column, value: unknown): boolean {
  if (value == null || value === '') {
    return true
  }
  if (column.kind === 'boolean') {
    const token = value === true || value === '1' ? '1' : '0'
    return column.default != null && token === column.default
  }
  return column.default != null && String(value) === column.default
}

export function isEmptyChild(child: ChildSpec, block: Record<string, unknown> | undefined): boolean {
  if (!block) {
    return true
  }
  return child.columns.every((column) => {
    if (column.name === child.parent_field) {
      return true
    }
    return isBlankValue(column, block[column.name])
  })
}

export function defaultValues(columns: Column[], today: string): Record<string, unknown> {
  const values: Record<string, unknown> = {}
  for (const column of columns) {
    if (column.kind === 'boolean') {
      values[column.name] = column.default !== '0'
    } else if (column.kind === 'date' && column.default === 'TODAY') {
      values[column.name] = dayjs(today)
    } else if (column.default != null && column.kind !== 'date') {
      values[column.name] = column.default
    }
  }
  return values
}

export function recordToForm(columns: Column[], record: Record<string, unknown>): Record<string, unknown> {
  const values: Record<string, unknown> = {}
  for (const column of columns) {
    const raw = record[column.name]
    if (column.kind === 'date') {
      values[column.name] = raw ? dayjs(String(raw)) : null
    } else if (column.kind === 'boolean') {
      values[column.name] = Boolean(raw)
    } else if (raw == null) {
      values[column.name] = undefined
    } else {
      values[column.name] = raw
    }
  }
  return values
}

export function toPayload(column: Column, value: unknown): unknown {
  if (value == null || value === '') {
    return ''
  }
  if (column.kind === 'date') {
    if (dayjs.isDayjs(value)) {
      return value.format('YYYY-MM-DD')
    }
    return String(value)
  }
  if (column.kind === 'boolean') {
    return Boolean(value)
  }
  if (column.kind === 'money' || column.kind === 'termin' || column.kind === 'lokasi_customer') {
    return String(value)
  }
  return value
}

export function payloadFrom(
  columns: Column[],
  values: Record<string, unknown>,
  skip: string[] = [],
): Record<string, unknown> {
  const skipped = new Set(skip)
  const payload: Record<string, unknown> = {}
  for (const column of columns) {
    if (skipped.has(column.name)) {
      continue
    }
    payload[column.name] = toPayload(column, values[column.name])
  }
  if ('tipe' in payload && payload.tipe !== 'RAK') {
    payload.gudang = ''
  }
  return payload
}
