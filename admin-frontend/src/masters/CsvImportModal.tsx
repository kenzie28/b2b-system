import { useMemo, useState } from 'react'
import { Alert, Button, Modal, Table } from 'antd'
import type { Column } from './types.ts'
import { formatError } from './values.ts'
import { cancelCsv, confirmCsv, downloadCsv, errorsOf, uploadCsv } from './api.ts'
import type { Preview, RowError } from './types.ts'

export default function CsvImportModal({
  open,
  title,
  path,
  columns,
  onClose,
  onDone,
}: {
  open: boolean
  title: string
  path: string
  columns: Column[]
  onClose: () => void
  onDone: () => void
}) {
  const [preview, setPreview] = useState<Preview | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  const reset = () => {
    setPreview(null)
    setErrors([])
    setBusy(false)
  }

  const close = async () => {
    setBusy(true)
    try {
      await cancelCsv(path)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
      setBusy(false)
      return
    }
    reset()
    onClose()
  }

  const onFile = async (file: File) => {
    setBusy(true)
    setErrors([])
    try {
      setPreview(await uploadCsv(path, file))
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
      await confirmCsv(path)
      reset()
      onDone()
    } catch (error: unknown) {
      const next = errorsOf(error)
      setErrors(next)
      setPreview((current) =>
        current ? { ...current, errors: next, can_confirm: false } : current,
      )
    } finally {
      setBusy(false)
    }
  }

  const shownErrors = preview?.errors?.length ? preview.errors : errors
  const previewColumns = useMemo(
    () => columns.map((column) => ({ title: column.name, dataIndex: column.name, ellipsis: true })),
    [columns],
  )

  return (
    <Modal
      open={open}
      title={`${title} CSV`}
      onCancel={() => {
        void close()
      }}
      width={960}
      footer={[
        <Button key="cancel" onClick={() => void close()} disabled={busy}>
          Cancel
        </Button>,
        <Button
          key="errors"
          disabled={!preview || preview.data_rows < 1 || shownErrors.length === 0}
          onClick={() => void downloadCsv(`/api/masters/${path}/import/errors/`, `${path}-kesalahan.csv`)}
        >
          Download Errors
        </Button>,
        <Button
          key="confirm"
          type="primary"
          loading={busy}
          disabled={!preview?.can_confirm}
          onClick={() => void confirm()}
        >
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
        <Button onClick={() => void downloadCsv(`/api/masters/${path}/template/`, `${path}.csv`)}>
          Download Template
        </Button>
      </div>
      {shownErrors.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ margin: '12px 0' }}
          title={preview?.detail || 'Fix The File Before Confirm'}
          description={
            <ul className="error-list">
              {shownErrors.slice(0, 30).map((error, index) => (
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
            {preview.preview_rows.length < preview.data_rows
              ? `. Showing the first ${preview.preview_rows.length}.`
              : '.'}
          </p>
          <Table
            size="small"
            rowKey="key"
            columns={previewColumns}
            dataSource={preview.preview_rows.map((row, index) => ({ ...row, key: String(index) }))}
            pagination={{ pageSize: 10, showSizeChanger: false }}
            scroll={{ x: 'max-content' }}
          />
        </>
      )}
    </Modal>
  )
}
