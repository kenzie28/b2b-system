import type { CSSProperties } from 'react'
import { Alert } from 'antd'
import { formatError } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'

/** Error rows as a list, each as "row 3 nama: message". */
export function ErrorItems({ errors }: { errors: RowError[] }) {
  return (
    <ul className="error-list">
      {errors.map((error, index) => (
        <li key={index}>{formatError(error)}</li>
      ))}
    </ul>
  )
}

/** An error Alert listing ``errors``, or nothing when there are none. */
export function ErrorAlert({ errors, style }: { errors: RowError[]; style?: CSSProperties }) {
  if (!errors.length) {
    return null
  }
  return <Alert type="error" showIcon style={style} title={<ErrorItems errors={errors} />} />
}

/** The error rows of a form with lines, each as "Line 2 · field: message". */
export function Errors({ errors, label = 'Line' }: { errors: RowError[]; label?: string }) {
  if (!errors.length) {
    return null
  }
  return (
    <Alert
      type="error"
      showIcon
      style={{ margin: '12px 0' }}
      title={
        <ul className="error-list">
          {errors.map((error, index) => (
            <li key={index}>
              {error.index != null ? `${label} ${error.index + 1}` : ''}
              {error.index != null && error.field ? ` · ${error.field}: ` : error.index != null ? ': ' : ''}
              {error.message}
            </li>
          ))}
        </ul>
      }
    />
  )
}

export function lineError(errors: RowError[], index: number, field: string) {
  return errors.find((error) => error.index === index && error.field === field)?.message
}
