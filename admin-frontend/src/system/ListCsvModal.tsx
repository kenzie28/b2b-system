import { useState } from 'react'
import { Alert, Button, Modal, Upload } from 'antd'
import { downloadCsv } from '../api/client.ts'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { ErrorItems } from '../components/Errors.tsx'
import ExampleSheet from '../components/ExampleSheet.tsx'
import type { CsvExample } from '../components/ExampleSheet.tsx'
import type { CsvPerson } from './api.ts'

/** How a karyawan list reads a CSV upload into its rows. */
export type ListCsv = {
  title: string
  read: (file: File) => Promise<{ rows: CsvPerson[] }>
  template: string
  templateName: string
  example: CsvExample
}

/** Read a CSV into a karyawan list on System Controls. It saves nothing: the list's Save List does. */
export default function ListCsvModal({
  csv,
  open,
  onClose,
  onRows,
}: {
  csv: ListCsv
  open: boolean
  onClose: () => void
  onRows: (rows: CsvPerson[]) => void
}) {
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)
  const [fileName, setFileName] = useState<string | null>(null)

  const close = () => {
    setErrors([])
    setFileName(null)
    onClose()
  }

  const read = async (file: File) => {
    setBusy(true)
    setErrors([])
    setFileName(file.name)
    try {
      const { rows } = await csv.read(file)
      setFileName(null)
      onRows(rows)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open={open} title={csv.title} onCancel={close} width={760} footer={<Button onClick={close}>Close</Button>}>
      <ExampleSheet example={csv.example} />
      <Upload.Dragger
        accept=".csv,text/csv"
        multiple={false}
        showUploadList={false}
        disabled={busy}
        beforeUpload={(file) => {
          void read(file)
          return false
        }}
      >
        <p style={{ fontSize: 28, margin: '4px 0', color: '#1677ff' }} aria-hidden="true">
          ⇪
        </p>
        <p className="ant-upload-text">{fileName ?? 'Click or drag a CSV file here'}</p>
        <p className="ant-upload-hint">One file. Its people go into the list below; nothing is saved until Save List.</p>
      </Upload.Dragger>
      <div style={{ marginTop: 12 }}>
        <Button onClick={() => void downloadCsv(csv.template, csv.templateName)}>Download Template</Button>
      </div>
      {errors.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ margin: '12px 0' }}
          title="Fix The File And Upload It Again"
          description={<ErrorItems errors={errors.slice(0, 50)} />}
        />
      )}
    </Modal>
  )
}
