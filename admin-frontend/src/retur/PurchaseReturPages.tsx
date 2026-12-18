// Pembelian → Retur Pembelian (PR): goods sent back to a supplier, posted directly by the admin
// with no picking for now (owner, 2026-12-18). Map: map/processes/retur-pembelian.md.
import { useEffect, useState } from 'react'
import { App as AntApp, Button, Descriptions, Form, Input, Pagination, Popconfirm, Select, Space, Table, Typography } from 'antd'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { downloadCsv } from '../api/client.ts'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { ErrorAlert, Errors } from '../components/Errors.tsx'
import { rowLink } from '../components/rowLink.ts'
import { formatMoney } from '../purchasing/money.ts'
import { SupplierSelect } from '../purchasing/pickers.tsx'
import LineGrid, { emptyRows } from '../sales/LineGrid.tsx'
import type { GridRow } from '../sales/LineGrid.tsx'
import {
  ALASAN_RETUR,
  alasanLabel,
  createPurchaseRetur,
  getPurchaseRetur,
  listPurchaseRetur,
  notaPurchaseReturPath,
  previewPurchaseRetur,
} from './api.ts'
import type { PurchaseRetur, PurchaseReturPreview } from './api.ts'

const FIELDS = ['barang', 'qty', 'dpp', 'ppn']

function today() {
  const now = new Date()
  const offset = now.getTimezoneOffset() * 60000
  return new Date(now.getTime() - offset).toISOString().slice(0, 10)
}

export function PurchaseReturListPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const page = Number(params.get('page') ?? '1')
  const [rows, setRows] = useState<PurchaseRetur[]>([])
  const [total, setTotal] = useState(0)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    listPurchaseRetur({ page, q })
      .then((data) => {
        setRows(data.results)
        setTotal(data.count)
        setErrors([])
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [page, q])

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) {
        next.set(key, value)
      } else {
        next.delete(key)
      }
    }
    setParams(next)
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Retur Pembelian</Typography.Title>
        <div className="toolbar">
          <Button type="primary" onClick={() => navigate('/retur-pembelian/new')}>
            New Retur Pembelian
          </Button>
        </div>
      </div>
      <div className="toolbar" style={{ marginBottom: 12 }}>
        <Input.Search
          allowClear
          defaultValue={q}
          placeholder="Id or supplier"
          style={{ maxWidth: 320 }}
          onSearch={(value) => update({ q: value.trim(), page: '' })}
        />
      </div>
      <ErrorAlert errors={errors} style={{ marginBottom: 12 }} />
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        onRow={rowLink<PurchaseRetur>(navigate, (row) => `/retur-pembelian/${row.id}`)}
        columns={[
          { title: 'Id', dataIndex: 'id' },
          { title: 'Supplier', render: (_: unknown, row: PurchaseRetur) => `${row.supplier} · ${row.supplier_nama}` },
          { title: 'Tanggal', dataIndex: 'tanggal' },
          { title: 'Alasan', dataIndex: 'alasan', render: alasanLabel },
          { title: 'Qty', dataIndex: 'qty', align: 'right' as const },
          { title: 'DPP', dataIndex: 'dpp', align: 'right' as const, render: formatMoney },
          { title: 'PPN', dataIndex: 'ppn', align: 'right' as const, render: formatMoney },
          { title: 'User', dataIndex: 'user' },
        ]}
      />
      <Pagination
        style={{ marginTop: 12 }}
        current={page}
        total={total}
        pageSize={20}
        showSizeChanger={false}
        onChange={(value) => update({ page: String(value) })}
      />
    </div>
  )
}

export function PurchaseReturFormPage() {
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [supplier, setSupplier] = useState('')
  const [tanggal, setTanggal] = useState(today())
  const [alasan, setAlasan] = useState<string | undefined>()
  const [keterangan, setKeterangan] = useState('')
  const [rows, setRows] = useState<GridRow[]>(emptyRows(FIELDS))
  const [errors, setErrors] = useState<RowError[]>([])
  const [preview, setPreview] = useState<PurchaseReturPreview | null>(null)
  const [busy, setBusy] = useState(false)

  const header = () => ({ supplier, tanggal, alasan: alasan ?? '', keterangan })

  const review = async () => {
    try {
      const result = await previewPurchaseRetur(header(), rows)
      setPreview(result)
      setErrors(result.errors)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const post = async () => {
    setBusy(true)
    try {
      const created = await createPurchaseRetur(header(), rows)
      message.success(`${created.id} posted. The stock has left the gudang.`)
      navigate(`/retur-pembelian/${created.id}`)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  const changed = <T,>(set: (value: T) => void) => (value: T) => {
    set(value)
    setPreview(null)
  }

  return (
    <div className="page-card">
      <Typography.Title level={3}>New Retur Pembelian</Typography.Title>
      <Typography.Paragraph type="secondary">
        Undamaged goods sent back to the supplier. Posting takes the qty off the gudang at once: the lantai first, then rak
        stock that no order has reserved. Blank DPP is the last buy price × qty; blank PPN is 0.
      </Typography.Paragraph>
      <Errors errors={errors.filter((error) => error.index == null)} />
      <Form layout="vertical" style={{ maxWidth: 640 }}>
        <Form.Item label="Supplier">
          <SupplierSelect value={supplier} onChange={changed(setSupplier)} />
        </Form.Item>
        <Space wrap>
          <Form.Item label="Tanggal">
            <Input type="date" value={tanggal} onChange={(event) => changed(setTanggal)(event.target.value)} />
          </Form.Item>
          <Form.Item label="Alasan">
            <Select style={{ minWidth: 180 }} value={alasan} onChange={changed(setAlasan)} options={ALASAN_RETUR} />
          </Form.Item>
        </Space>
        <Form.Item label="Keterangan">
          <Input maxLength={200} value={keterangan} onChange={(event) => changed(setKeterangan)(event.target.value)} />
        </Form.Item>
      </Form>
      <LineGrid
        fields={FIELDS}
        rows={rows}
        onChange={changed(setRows)}
        grid="purchase-retur-lines"
        errors={errors}
        onCsvErrors={setErrors}
      />
      {preview && (
        <Table
          style={{ marginTop: 12 }}
          size="small"
          rowKey="barang"
          pagination={false}
          dataSource={preview.lines}
          columns={[
            { title: 'Barang', dataIndex: 'barang' },
            { title: 'Nama', dataIndex: 'nama' },
            { title: 'Qty', dataIndex: 'qty', align: 'right' as const },
            { title: 'Tersedia', dataIndex: 'tersedia', align: 'right' as const },
            { title: 'DPP', dataIndex: 'dpp', align: 'right' as const, render: formatMoney },
            { title: 'PPN', dataIndex: 'ppn', align: 'right' as const, render: formatMoney },
          ]}
        />
      )}
      <Space style={{ marginTop: 16 }}>
        <Button onClick={() => void review()}>Review</Button>
        <Popconfirm
          title="Post this retur pembelian?"
          description="The stock leaves the gudang now. A posted retur cannot be edited or cancelled."
          disabled={!preview?.can_post}
          onConfirm={() => void post()}
        >
          <Button type="primary" loading={busy} disabled={!preview?.can_post}>
            Post
          </Button>
        </Popconfirm>
      </Space>
    </div>
  )
}

export function PurchaseReturDetailPage() {
  const { id = '' } = useParams()
  const [retur, setRetur] = useState<PurchaseRetur | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    getPurchaseRetur(id)
      .then(setRetur)
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  if (!retur) {
    return (
      <div className="page-card">
        <ErrorAlert errors={errors} />
      </div>
    )
  }
  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>{retur.id}</Typography.Title>
        <Button onClick={() => void downloadCsv(notaPurchaseReturPath(retur.id), `nota-retur-pembelian-${retur.id}.csv`)}>
          Nota Retur Pembelian
        </Button>
      </div>
      <Descriptions size="small" bordered column={2}>
        <Descriptions.Item label="Supplier">
          {retur.supplier} · {retur.supplier_nama}
        </Descriptions.Item>
        <Descriptions.Item label="Tanggal">{retur.tanggal}</Descriptions.Item>
        <Descriptions.Item label="Alasan">{alasanLabel(retur.alasan)}</Descriptions.Item>
        <Descriptions.Item label="Keterangan">{retur.keterangan || '—'}</Descriptions.Item>
        <Descriptions.Item label="Dibuat">
          {retur.user} · {retur.dibuat.slice(0, 16).replace('T', ' ')}
        </Descriptions.Item>
        <Descriptions.Item label="Total">
          DPP {formatMoney(retur.dpp)} · PPN {formatMoney(retur.ppn)}
        </Descriptions.Item>
      </Descriptions>
      <Table
        style={{ marginTop: 16 }}
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={retur.lines}
        columns={[
          { title: 'Barang', dataIndex: 'barang' },
          { title: 'Nama', dataIndex: 'nama' },
          { title: 'Qty', dataIndex: 'qty', align: 'right' as const },
          { title: 'Satuan', dataIndex: 'satuan' },
          { title: 'DPP', dataIndex: 'dpp', align: 'right' as const, render: formatMoney },
          { title: 'PPN', dataIndex: 'ppn', align: 'right' as const, render: formatMoney },
        ]}
      />
    </div>
  )
}
