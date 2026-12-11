import { useRef } from 'react'
import { Button, Input, Table } from 'antd'
import type { RowError } from '../masters/types.ts'
import { gridCsv } from './api.ts'
import { titleCase } from '../titleCase.ts'

export type GridRow = Record<string, string>

const MAX_ROWS = 100

export function emptyRows(fields: string[], count = 5): GridRow[] {
  return Array.from({ length: count }, () => Object.fromEntries(fields.map((name) => [name, ''])))
}

/** Editable line grid of up to 100 rows. A blank row is dropped by the server. */
export default function LineGrid({
  fields,
  rows,
  onChange,
  grid,
  errors = [],
  onCsvErrors,
  extra,
}: {
  fields: string[]
  rows: GridRow[]
  onChange: (rows: GridRow[]) => void
  grid?: string
  errors?: RowError[]
  onCsvErrors?: (errors: RowError[]) => void
  extra?: { title: string; render: (row: GridRow, index: number) => React.ReactNode }[]
}) {
  const setCell = (index: number, name: string, value: string) => {
    onChange(rows.map((row, i) => (i === index ? { ...row, [name]: value } : row)))
  }
  const errorAt = (index: number, name: string) =>
    errors.find((error) => error.index === index && error.field === name)?.message

  const loadCsv = async (file: File) => {
    try {
      const result = await gridCsv(grid as string, file)
      onCsvErrors?.(result.errors)
      if (!result.errors.length) {
        onChange(result.rows.slice(0, MAX_ROWS).map((row) => Object.fromEntries(fields.map((name) => [name, row[name] ?? '']))))
      }
    } catch (error: unknown) {
      onCsvErrors?.([{ row: null, field: null, child: null, index: null, message: error instanceof Error ? error.message : 'CSV gagal.' }])
    }
  }

  return (
    <div>
      <div className="toolbar" style={{ marginBottom: 8 }}>
        <Button disabled={rows.length >= MAX_ROWS} onClick={() => onChange([...rows, ...emptyRows(fields, 1)])}>
          Add Row
        </Button>
        {grid && <FileButton label="Fill From CSV" onFile={(file) => void loadCsv(file)} />}
      </div>
      <Table
        size="small"
        pagination={false}
        rowKey="__key"
        dataSource={rows.map((row, index) => ({ ...row, __key: String(index) }))}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: '#', width: 40, render: (_: unknown, __: GridRow, index: number) => index + 1 },
          ...fields.map((name) => ({
            title: titleCase(name),
            render: (_: unknown, row: GridRow, index: number) => {
              const message = errorAt(index, name)
              return (
                <div>
                  <Input
                    size="small"
                    value={row[name]}
                    status={message ? 'error' : undefined}
                    onChange={(event) => setCell(index, name, event.target.value)}
                    style={{ minWidth: name === 'barang' ? 110 : 80 }}
                  />
                  {message && <div className="field-error">{message}</div>}
                </div>
              )
            },
          })),
          ...(extra ?? []).map((column) => ({
            title: column.title,
            render: (_: unknown, row: GridRow, index: number) => column.render(row, index),
          })),
          {
            title: '',
            width: 40,
            render: (_: unknown, __: GridRow, index: number) => (
              <Button size="small" type="text" onClick={() => onChange(rows.filter((_, i) => i !== index))}>
                ✕
              </Button>
            ),
          },
        ]}
      />
    </div>
  )
}

export function FileButton({ label, onFile }: { label: string; onFile: (file: File) => void }) {
  const input = useRef<HTMLInputElement>(null)
  return (
    <>
      <Button onClick={() => input.current?.click()}>{label}</Button>
      <input
        ref={input}
        type="file"
        accept=".csv,text/csv"
        style={{ display: 'none' }}
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (file) {
            onFile(file)
          }
        }}
      />
    </>
  )
}
