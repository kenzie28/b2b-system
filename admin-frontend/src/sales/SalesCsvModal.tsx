import { useState } from 'react'
import type { CSSProperties } from 'react'
import { Alert, Button, Modal, Table, Tag, Typography, Upload } from 'antd'
import { request } from '../masters/api.ts'
import type { Preview, RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import { ALASAN_COLORS, ALASAN_LABELS, downloadCsv, errorsOf } from './api.ts'
import type { AllocationPreview } from './api.ts'
import type { CsvExample } from './csvExamples.ts'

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
function ExampleSheet({ example }: { example: CsvExample }) {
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

/** Upload, preview, and confirm a stored CSV. `base` is e.g. /api/sales/orders and `query` e.g. ?type=SO. */
export default function SalesCsvModal({
  open,
  title,
  base,
  query = '',
  templateName,
  example,
  onClose,
  onDone,
}: {
  open: boolean
  title: string
  base: string
  query?: string
  templateName: string
  example?: CsvExample
  onClose: () => void
  onDone: (created: string[]) => void
}) {
  const [preview, setPreview] = useState<
    (Preview & { orders?: number; documents?: number; allocation?: AllocationPreview[]; allocation_note?: string }) | null
  >(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)
  const [fileName, setFileName] = useState<string | null>(null)

  const reset = () => {
    setPreview(null)
    setErrors([])
    setFileName(null)
  }

  const close = async () => {
    try {
      await request(`${base}/import/${query}`, { method: 'DELETE' })
    } catch {
      // Nothing stored.
    }
    reset()
    onClose()
  }

  const onFile = async (file: File) => {
    setBusy(true)
    setErrors([])
    setFileName(file.name)
    try {
      const body = new FormData()
      body.append('file', file)
      const response = await request(`${base}/import/${query}`, { method: 'POST', body })
      setPreview((await response.json()) as Preview)
    } catch (error: unknown) {
      setPreview(null)
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  const confirm = async () => {
    setBusy(true)
    try {
      const response = await request(`${base}/import/confirm/${query}`, { method: 'POST', body: '{}' })
      const body = (await response.json()) as { created: string[] }
      reset()
      onDone(body.created)
    } catch (error: unknown) {
      const next = errorsOf(error)
      setErrors(next)
      setPreview((current) => (current ? { ...current, errors: next, can_confirm: false } : current))
    } finally {
      setBusy(false)
    }
  }

  const shown = preview?.errors?.length ? preview.errors : errors
  const columns = preview?.preview_rows[0]
    ? Object.keys(preview.preview_rows[0]).map((name) => ({ title: name, dataIndex: name }))
    : []
  const groups = preview?.orders ?? preview?.documents

  return (
    <Modal
      open={open}
      title={`${title} CSV`}
      onCancel={() => void close()}
      width={1000}
      footer={[
        <Button key="cancel" onClick={() => void close()} disabled={busy}>
          Cancel
        </Button>,
        <Button key="confirm" type="primary" loading={busy} disabled={!preview?.can_confirm} onClick={() => void confirm()}>
          Confirm
        </Button>,
      ]}
    >
      {example && <ExampleSheet example={example} />}
      <Upload.Dragger
        accept=".csv,text/csv"
        multiple={false}
        showUploadList={false}
        disabled={busy}
        beforeUpload={(file) => {
          void onFile(file)
          return false
        }}
      >
        <p style={{ fontSize: 28, margin: '4px 0', color: '#1677ff' }} aria-hidden="true">
          ⇪
        </p>
        <p className="ant-upload-text">{fileName ? fileName : 'Click or drag a CSV file here'}</p>
        <p className="ant-upload-hint">
          {fileName ? 'Click or drop another file to replace it.' : 'One file. It is checked and previewed before anything is saved.'}
        </p>
      </Upload.Dragger>
      <div style={{ marginTop: 12 }}>
        <Button onClick={() => void downloadCsv(`${base}/template/${query}`, templateName)}>Download Template</Button>
      </div>
      {shown.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ margin: '12px 0' }}
          title={preview?.detail || 'Fix The File Before Confirm'}
          description={
            <ul className="error-list">
              {shown.slice(0, 50).map((error, index) => (
                <li key={index}>{formatError(error)}</li>
              ))}
            </ul>
          }
        />
      )}
      {preview && (
        <>
          <p>
            {preview.data_rows} data row{preview.data_rows === 1 ? '' : 's'}
            {groups != null ? `, ${groups} document${groups === 1 ? '' : 's'}` : ''}
            {preview.preview_rows.length < preview.data_rows ? `. Showing the first ${preview.preview_rows.length}.` : '.'}
          </p>
          <Table
            size="small"
            rowKey="key"
            columns={columns}
            dataSource={preview.preview_rows.map((row, index) => ({ ...row, key: String(index) }))}
            pagination={{ pageSize: 10, showSizeChanger: false }}
            scroll={{ x: 'max-content' }}
          />
          {preview.allocation && (
            <>
              <Typography.Title level={5} style={{ marginTop: 16 }}>
                Allocation
              </Typography.Title>
              {preview.allocation_note && (
                <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 8, fontSize: 12 }}>
                  {preview.allocation_note}
                </Typography.Text>
              )}
              <Table
                size="small"
                rowKey="key"
                pagination={{ pageSize: 10, showSizeChanger: false }}
                scroll={{ x: 'max-content' }}
                dataSource={preview.allocation.flatMap((order) =>
                  order.lines.map((line, index) => ({ ...line, grup: order.grup, result: order.result, first: index === 0, key: `${order.grup}-${line.barang}` })),
                )}
                columns={[
                  { title: 'Grup', dataIndex: 'grup', render: (value: string, row: { first: boolean }) => (row.first ? value : '') },
                  {
                    title: 'Result',
                    dataIndex: 'result',
                    render: (value: string, row: { first: boolean }) =>
                      row.first ? <Tag color={value === 'PENDING' ? 'gold' : 'blue'}>{value === 'PENDING' ? 'Pending' : 'Allocate'}</Tag> : '',
                  },
                  { title: 'Barang', dataIndex: 'barang' },
                  { title: 'Diminta', dataIndex: 'qty_diminta' },
                  { title: 'Min', dataIndex: 'min_qty_diminta', render: (value: number | null) => value ?? '—' },
                  { title: 'Komputer', dataIndex: 'qty_komputer' },
                  { title: 'Alokasi', dataIndex: 'qty_alokasi', render: (value: number | null) => value ?? '—' },
                  { title: 'Ditolak', dataIndex: 'qty_ditolak', render: (value: number | null) => (value ? value : '—') },
                  {
                    title: 'Alasan',
                    dataIndex: 'alasan',
                    render: (value: string | null) => (value ? <Tag color={ALASAN_COLORS[value]}>{ALASAN_LABELS[value]}</Tag> : ''),
                  },
                ]}
              />
            </>
          )}
        </>
      )}
    </Modal>
  )
}
