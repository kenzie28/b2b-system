import { useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Descriptions, Form, Input, Pagination, Select, Space, Table, Typography } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { listMasters } from '../masters/api.ts'
import type { MasterRecord, RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import LineGrid, { emptyRows } from './LineGrid.tsx'
import type { GridRow } from './LineGrid.tsx'
import SalesCsvModal from './SalesCsvModal.tsx'
import { downloadCsv, errorsOf, salesJson, salesPost } from './api.ts'
import { KONSINYASI_EXAMPLE } from './csvExamples.ts'
import { titleCase } from '../titleCase.ts'
import { rowLink } from '../components/rowLink.ts'

const BASE = '/api/sales/konsinyasi-penjualan'
const FIELDS = ['barang', 'qty', 'hrg_jual', 'diskon_persentase']

interface KpLine {
  barang: string
  nama: string
  qty: number
  hrg_jual: string
  diskon_persentase: string
  nilai: string
}

interface Kp {
  id: string
  periode: string
  lokasi: string
  lokasi_nama: string
  customer: string | null
  user: string
  dibuat: string
  lines?: KpLine[]
}

function ErrorList({ errors }: { errors: RowError[] }) {
  const shown = errors.filter((error) => error.index == null)
  if (!shown.length) {
    return null
  }
  return (
    <Alert
      type="error"
      showIcon
      style={{ margin: '12px 0' }}
      title={
        <ul className="error-list">
          {shown.map((error, index) => (
            <li key={index}>{formatError(error)}</li>
          ))}
        </ul>
      }
    />
  )
}

export function KonsinyasiListPage() {
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [page, setPage] = useState(1)
  const [rows, setRows] = useState<Kp[]>([])
  const [total, setTotal] = useState(0)
  const [csvOpen, setCsvOpen] = useState(false)
  const [tick, setTick] = useState(0)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    salesJson<{ count: number; results: Kp[] }>(`${BASE}/?page=${page}`)
      .then((data) => {
        setRows(data.results)
        setTotal(data.count)
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [page, tick])

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Konsinyasi Penjualan</Typography.Title>
        <div className="toolbar">
          <Button type="primary" onClick={() => navigate('/konsinyasi-penjualan/new')}>
            New
          </Button>
          <Button onClick={() => setCsvOpen(true)}>Import CSV</Button>
        </div>
      </div>
      <ErrorList errors={errors} />
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={rows}
        onRow={rowLink<Kp>(navigate, (row) => `/konsinyasi-penjualan/${row.id}`)}
        columns={[
          { title: 'Id', dataIndex: 'id' },
          { title: 'Periode', dataIndex: 'periode', render: (value: string) => value.slice(0, 7) },
          { title: 'Lokasi', render: (_: unknown, row: Kp) => `${row.lokasi} · ${row.lokasi_nama}` },
          { title: 'Customer', dataIndex: 'customer' },
          { title: 'User', dataIndex: 'user' },
        ]}
      />
      <Pagination style={{ marginTop: 12 }} current={page} total={total} pageSize={20} showSizeChanger={false} onChange={setPage} />
      <SalesCsvModal
        open={csvOpen}
        title="Konsinyasi Penjualan"
        base={BASE}
        templateName="konsinyasi-penjualan.csv"
        example={KONSINYASI_EXAMPLE}
        onClose={() => setCsvOpen(false)}
        onDone={(created) => {
          message.success(`${created.length} document${created.length === 1 ? '' : 's'} posted.`)
          setCsvOpen(false)
          setTick((value) => value + 1)
        }}
      />
    </div>
  )
}

export function KonsinyasiFormPage() {
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [periode, setPeriode] = useState('')
  const [lokasi, setLokasi] = useState<string | undefined>()
  const [lokasiOptions, setLokasiOptions] = useState<MasterRecord[]>([])
  const [rows, setRows] = useState<GridRow[]>(emptyRows(FIELDS))
  const [errors, setErrors] = useState<RowError[]>([])
  const [preview, setPreview] = useState<{ lines: Record<string, unknown>[]; can_post: boolean } | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    listMasters('lokasi-stock', { tipe: 'KONSINYASI', aktif: '1', pageSize: 100 })
      .then((data) => setLokasiOptions(data.results))
      .catch(() => undefined)
  }, [])

  const body = () => ({ header: { periode, lokasi: lokasi ?? '' }, lines: rows })

  const review = async () => {
    try {
      const result = await salesPost<{ lines: Record<string, unknown>[]; errors: RowError[]; can_post: boolean }>(`${BASE}/preview/`, body())
      setPreview(result)
      setErrors(result.errors)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const post = async () => {
    setBusy(true)
    try {
      const created = await salesPost<Kp>(`${BASE}/`, body())
      message.success(`${created.id} posted.`)
      await downloadCsv(`${BASE}/${created.id}/download/`, `penjualan-${created.id}.csv`)
      navigate(`/konsinyasi-penjualan/${created.id}`)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page-card">
      <Typography.Title level={3}>New Konsinyasi Penjualan</Typography.Title>
      <ErrorList errors={errors} />
      <Form layout="vertical" style={{ maxWidth: 480 }}>
        <Form.Item label="Bulan">
          <Input type="month" value={periode} onChange={(event) => { setPeriode(event.target.value); setPreview(null) }} />
        </Form.Item>
        <Form.Item label="Lokasi Konsinyasi">
          <Select
            value={lokasi}
            onChange={(value) => { setLokasi(value); setPreview(null) }}
            options={lokasiOptions.map((row) => ({ value: String(row.id), label: `${row.id} · ${row.nama}` }))}
          />
        </Form.Item>
      </Form>
      <LineGrid
        fields={FIELDS}
        rows={rows}
        onChange={(next) => { setRows(next); setPreview(null) }}
        grid="konsinyasi-lines"
        errors={errors}
        onCsvErrors={setErrors}
      />
      {preview && (
        <Table
          style={{ marginTop: 12 }}
          size="small"
          rowKey="__key"
          pagination={false}
          dataSource={preview.lines.map((row, index) => ({ ...row, __key: String(index) }))}
          columns={[
            { title: 'Barang', dataIndex: 'barang' },
            { title: 'Nama', dataIndex: 'nama' },
            { title: 'Qty', dataIndex: 'qty' },
            { title: 'Hrg Jual', dataIndex: 'hrg_jual' },
            { title: 'Diskon %', dataIndex: 'diskon_persentase' },
            { title: 'Nilai', dataIndex: 'nilai' },
            {
              title: 'Log',
              render: (_: unknown, row: Record<string, unknown>) => {
                const log = row.log as Record<string, unknown>
                return `${String(log.dari)} → ${String(log.ke)} ${String(log.qty ?? '')}`
              },
            },
          ]}
        />
      )}
      <Space style={{ marginTop: 16 }}>
        <Button onClick={() => void review()}>Review</Button>
        <Button type="primary" loading={busy} disabled={!preview?.can_post} onClick={() => void post()}>
          Post
        </Button>
      </Space>
    </div>
  )
}

export function KonsinyasiDetailPage() {
  const { id = '' } = useParams()
  const [kp, setKp] = useState<Kp | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    salesJson<Kp>(`${BASE}/${encodeURIComponent(id)}/`)
      .then(setKp)
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  if (!kp) {
    return <div className="page-card"><ErrorList errors={errors} /></div>
  }
  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>{kp.id}</Typography.Title>
        <Button onClick={() => void downloadCsv(`${BASE}/${kp.id}/download/`, `penjualan-${kp.id}.csv`)}>Download</Button>
      </div>
      <Descriptions size="small" bordered column={2}>
        <Descriptions.Item label="Periode">{kp.periode.slice(0, 7)}</Descriptions.Item>
        <Descriptions.Item label="Lokasi">{kp.lokasi} · {kp.lokasi_nama}</Descriptions.Item>
        <Descriptions.Item label="Customer">{kp.customer ?? '—'}</Descriptions.Item>
        <Descriptions.Item label="User">{kp.user}</Descriptions.Item>
      </Descriptions>
      <Table
        style={{ marginTop: 16 }}
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={kp.lines}
        columns={['barang', 'nama', 'qty', 'hrg_jual', 'diskon_persentase', 'nilai'].map((name) => ({ title: titleCase(name), dataIndex: name }))}
      />
    </div>
  )
}
