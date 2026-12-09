import { useState } from 'react'
import { Alert, Button, Modal, Table } from 'antd'
import { request } from '../masters/api.ts'
import type { Preview, RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import { downloadCsv, errorsOf } from './api.ts'

/** Upload, preview, and confirm a stored CSV. `base` is e.g. /api/sales/orders and `query` e.g. ?type=SO. */
export default function SalesCsvModal({
  open,
  title,
  base,
  query = '',
  templateName,
  onClose,
  onDone,
}: {
  open: boolean
  title: string
  base: string
  query?: string
  templateName: string
  onClose: () => void
  onDone: (created: string[]) => void
}) {
  const [preview, setPreview] = useState<(Preview & { orders?: number; documents?: number }) | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  const reset = () => {
    setPreview(null)
    setErrors([])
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
      <div className="toolbar">
        <input
          type="file"
          accept=".csv,text/csv"
          onChange={(event) => {
            const file = event.target.files?.[0]
            event.target.value = ''
            if (file) {
              void onFile(file)
            }
          }}
        />
        <Button onClick={() => void downloadCsv(`${base}/template/${query}`, templateName)}>Template</Button>
      </div>
      {shown.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ margin: '12px 0' }}
          title={preview?.detail || 'Fix the file before confirm'}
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
        </>
      )}
    </Modal>
  )
}
