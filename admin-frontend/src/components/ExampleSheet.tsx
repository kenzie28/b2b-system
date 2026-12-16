import type { CSSProperties } from 'react'
import { Typography } from 'antd'

/** A sample file shown above an upload box: header row, then data rows. */
export type CsvExample = {
  columns: string[]
  rows: string[][]
  notes?: string[]
}

const sheetCell: CSSProperties = {
  border: '1px solid #d0d7de',
  padding: '4px 10px',
  fontSize: 12,
  textAlign: 'left',
  whiteSpace: 'nowrap',
}

const sheetIndex: CSSProperties = {
  ...sheetCell,
  background: '#e8eaed',
  color: '#5f6368',
  textAlign: 'center',
  fontSize: 11,
  fontWeight: 500,
  minWidth: 32,
  userSelect: 'none',
}

const columnLetter = (index: number) => String.fromCharCode(65 + index)

/** Spreadsheet-style sample of the expected file. */
export default function ExampleSheet({ example }: { example: CsvExample }) {
  const lines = [example.columns, ...example.rows]
  return (
    <div style={{ marginBottom: 16 }}>
      <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 6 }}>
        Example file (UTF-8, comma-separated, header row in this order)
      </Typography.Text>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ borderCollapse: 'collapse', background: '#fff', boxShadow: '0 1px 2px rgba(0,0,0,0.06)' }}>
          <thead>
            <tr>
              <th style={sheetIndex} />
              {example.columns.map((_, index) => (
                <th key={index} style={sheetIndex}>
                  {columnLetter(index)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lines.map((cells, row) => (
              <tr key={row}>
                <th style={sheetIndex}>{row + 1}</th>
                {cells.map((cell, index) => (
                  <td
                    key={index}
                    style={{
                      ...sheetCell,
                      fontWeight: row === 0 ? 600 : 400,
                      background: row === 0 ? '#f8f9fa' : '#fff',
                      fontFamily: row === 0 ? undefined : 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
                    }}
                  >
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {example.notes && example.notes.length > 0 && (
        <ul style={{ margin: '8px 0 0', paddingLeft: 18, fontSize: 12, color: 'rgba(0,0,0,0.55)' }}>
          {example.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
    </div>
  )
}
