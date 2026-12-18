// The error rows every API answers with ({detail, errors: RowError[]}), and how screens show them.
import { RequestError } from './client.ts'

export interface RowError {
  row: number | null
  field: string | null
  message: string
  child: string | null
  index: number | null
}

/** The rows of a failed request; a request with none becomes one row with its message. */
export function errorsOf(error: unknown): RowError[] {
  if (error instanceof RequestError) {
    if (error.errors.length) {
      return error.errors
    }
    return [{ row: null, field: null, message: error.message, child: null, index: null }]
  }
  const message = error instanceof Error ? error.message : 'Request failed.'
  return [{ row: null, field: null, message, child: null, index: null }]
}

/** "row 3 pics 1 nama: message": where the error is, then what it is. */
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
