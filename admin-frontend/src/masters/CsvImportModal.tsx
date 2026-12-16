import { useMemo, useState } from 'react'
import { Alert, Button, Modal, Table, Upload } from 'antd'
import ExampleSheet from '../components/ExampleSheet.tsx'
import type { CsvExample } from '../components/ExampleSheet.tsx'
import type { Column } from './types.ts'
import { formatError } from './values.ts'
import { cancelCsv, confirmCsv, downloadCsv, errorsOf, uploadCsv } from './api.ts'
import type { Preview, RowError } from './types.ts'

/** Master CSV upload, laid out like the order uploads (SalesCsvModal): an example sheet with the rules, a drop
 *  box, Download Template, then errors and the preview. `path` is under /api/masters/, e.g. suppliers or
 *  customers/CUST01/lokasi. Nothing is saved until Confirm, and only when every row is valid. */
export default function CsvImportModal({
  open,
  title,
  path,
  columns,
  example,
  templateName,
  onClose,
  onDone,
}: {
  open: boolean
  title: string
  path: string
  columns: Column[]
  example: CsvExample
  templateName: string
  onClose: () => void
  onDone: () => void
}) {
  const [preview, setPreview] = useState<Preview | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)
  const [fileName, setFileName] = useState<string | null>(null)

  const reset = () => {
    setPreview(null)
    setErrors([])
    setBusy(false)
    setFileName(null)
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
    setFileName(file.name)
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
      setPreview((current) => (current ? { ...current, errors: next, can_confirm: false } : current))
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
      onCancel={() => void close()}
      width={1000}
      footer={[
        <Button key="cancel" onClick={() => void close()} disabled={busy}>
          Cancel
        </Button>,
        <Button
          key="errors"
          disabled={!preview || preview.data_rows < 1 || shownErrors.length === 0}
          onClick={() => void downloadCsv(`/api/masters/${path}/import/errors/`, `${templateName.replace(/\.csv$/, '')}-kesalahan.csv`)}
        >
          Download Errors
        </Button>,
        <Button key="confirm" type="primary" loading={busy} disabled={!preview?.can_confirm} onClick={() => void confirm()}>
          Confirm
        </Button>,
      ]}
    >
      <ExampleSheet example={example} />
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
        <Button onClick={() => void downloadCsv(`/api/masters/${path}/template/`, templateName)}>Download Template</Button>
      </div>
      {shownErrors.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ margin: '12px 0' }}
          title={preview?.detail || 'Fix The File Before Confirm'}
          description={
            <ul className="error-list">
              {shownErrors.slice(0, 50).map((error, index) => (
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
            {preview.preview_rows.length < preview.data_rows ? `. Showing the first ${preview.preview_rows.length}.` : '.'}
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
