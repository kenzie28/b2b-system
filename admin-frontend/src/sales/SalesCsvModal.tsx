import { useEffect, useState } from 'react'
import { Alert, Button, Card, Form, Modal, Radio, Select, Space, Table, Tag, Typography, Upload } from 'antd'
import ExampleSheet from '../components/ExampleSheet.tsx'
import { request } from '../masters/api.ts'
import type { Preview, RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import { ALASAN_COLORS, ALASAN_LABELS, JENIS_ALAMAT, downloadCsv, errorsOf, listOrderLokasi } from './api.ts'
import type { AllocationPreview, OrderLokasi, OrderType } from './api.ts'
import type { CsvExample } from './csvExamples.ts'

/** Upload, preview, and confirm a stored CSV. `base` is e.g. /api/sales/orders and `query` e.g. ?type=SO. */
export default function SalesCsvModal({
  open,
  title,
  base,
  query = '',
  templateName,
  example,
  pickLokasi,
  onClose,
  onDone,
}: {
  open: boolean
  title: string
  base: string
  query?: string
  templateName: string
  example?: CsvExample
  /** SO, KO, TO: the customer lokasi and jenis alamat are picked here for every order of the file,
   *  not given in it (owner, 2026-12-13). */
  pickLokasi?: OrderType
  onClose: () => void
  onDone: (created: string[]) => void
}) {
  const [preview, setPreview] = useState<
    (Preview & { orders?: number; documents?: number; allocation?: AllocationPreview[]; allocation_note?: string }) | null
  >(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)
  const [fileName, setFileName] = useState<string | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [lokasiRows, setLokasiRows] = useState<OrderLokasi[]>([])
  const [lokasi, setLokasi] = useState<number | null>(null)
  const [jenis, setJenis] = useState<string | null>(null)
  const picked = !pickLokasi || (lokasi != null && jenis != null)
  const fullQuery = pickLokasi && picked ? `${query}&customer_lokasi=${lokasi}&jenis_alamat=${jenis}` : query
  const chosen = lokasiRows.find((row) => row.id === lokasi)

  useEffect(() => {
    if (!pickLokasi) {
      return
    }
    listOrderLokasi(pickLokasi)
      .then((data) => setLokasiRows(data.results))
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [pickLokasi])

  // A new pick checks the file again against it.
  useEffect(() => {
    if (file && picked) {
      void onFile(file)
    }
    // onFile reads the current pick through fullQuery.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lokasi, jenis])

  const reset = () => {
    setPreview(null)
    setErrors([])
    setFileName(null)
    setFile(null)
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
    setFile(file)
    try {
      const body = new FormData()
      body.append('file', file)
      const response = await request(`${base}/import/${fullQuery}`, { method: 'POST', body })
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
      const response = await request(`${base}/import/confirm/${fullQuery}`, { method: 'POST', body: '{}' })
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
      {pickLokasi && (
        <Card size="small" title="Kirim Ke (for every order in the file)" style={{ marginBottom: 16 }}>
          <Form layout="vertical" requiredMark>
            <Form.Item label="Customer Lokasi" required style={{ marginBottom: 12 }}>
              <Select
                showSearch
                optionFilterProp="label"
                placeholder={pickLokasi === 'KO' ? 'Lokasi customer with a konsinyasi lokasi' : 'Choose a lokasi customer'}
                value={lokasi ?? undefined}
                onChange={(value: number) => setLokasi(value)}
                options={lokasiRows.map((row) => ({
                  value: row.id,
                  label:
                    `${row.id} · ${row.customer} ${row.customer_nama} · PIC ${row.nama_pic}` +
                    (row.konsinyasi_lokasi ? ` · ${row.konsinyasi_lokasi}` : ''),
                }))}
                notFoundContent={pickLokasi === 'KO' ? 'No lokasi customer has a konsinyasi lokasi.' : 'No lokasi customer.'}
              />
            </Form.Item>
            <Form.Item label="Jenis Alamat" required style={{ marginBottom: 0 }}>
              <Radio.Group value={jenis ?? undefined} onChange={(event) => setJenis(String(event.target.value))}>
                <Space direction="vertical">
                  {JENIS_ALAMAT.map((option) => (
                    <Radio key={option.value} value={option.value}>
                      <strong>{option.label}</strong>{' '}
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        ({option.source})
                      </Typography.Text>
                      <div style={{ whiteSpace: 'pre-wrap' }}>
                        {chosen ? chosen.alamat[option.value] || <Typography.Text type="danger">Kosong</Typography.Text> : '—'}
                      </div>
                    </Radio>
                  ))}
                </Space>
              </Radio.Group>
            </Form.Item>
          </Form>
        </Card>
      )}
      {example && <ExampleSheet example={example} />}
      <Upload.Dragger
        accept=".csv,text/csv"
        multiple={false}
        showUploadList={false}
        disabled={busy || !picked}
        beforeUpload={(file) => {
          void onFile(file)
          return false
        }}
      >
        <p style={{ fontSize: 28, margin: '4px 0', color: '#1677ff' }} aria-hidden="true">
          ⇪
        </p>
        <p className="ant-upload-text">
          {!picked ? 'Choose the customer lokasi and jenis alamat first' : fileName ? fileName : 'Click or drag a CSV file here'}
        </p>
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
                Hasil Alokasi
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
                  { title: 'Group', dataIndex: 'grup', render: (value: string, row: { first: boolean }) => (row.first ? value : '') },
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
