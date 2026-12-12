import { useEffect, useState } from 'react'
import { Alert, Button, Descriptions, Input, Pagination, Select, Space, Table, Tag, Typography } from 'antd'
import { Link, useNavigate, useParams } from 'react-router-dom'
import type { RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import { rowLink } from '../components/rowLink.ts'
import { ALASAN_COLORS, ALASAN_LABELS, ORDER_TYPES, errorsOf, getOrderDitolak, listOrderDitolak } from './api.ts'
import type { OrderDitolak } from './api.ts'

/** Review-only: what an order asked for and did not get at its allocation. Map: order-ditolak. */

function ErrorList({ errors }: { errors: RowError[] }) {
  if (!errors.length) {
    return null
  }
  return <Alert type="error" showIcon style={{ margin: '12px 0' }} title={errors.map(formatError).join(' ')} />
}

const party = (row: OrderDitolak) =>
  row.type === 'OO' ? `${row.online_store} · ${row.online_store_name}` : `${row.customer} · ${row.customer_nama}`

const alasanTag = (value: string) => <Tag color={ALASAN_COLORS[value]}>{ALASAN_LABELS[value] ?? value}</Tag>

type Filters = { type?: string; customer?: string; online_store?: string; order?: string; tanggal_dari?: string; tanggal_sampai?: string }

export function OrderDitolakListPage() {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [draft, setDraft] = useState<Filters>({})
  const [filters, setFilters] = useState<Filters>({})
  const [rows, setRows] = useState<OrderDitolak[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    listOrderDitolak({ page, ...filters })
      .then((data) => {
        if (!cancelled) {
          setRows(data.results)
          setTotal(data.count)
          setErrors([])
        }
      })
      .catch((error: unknown) => !cancelled && setErrors(errorsOf(error)))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [page, filters])

  const set = (name: keyof Filters) => (event: { target: { value: string } }) =>
    setDraft((current) => ({ ...current, [name]: event.target.value.trim() || undefined }))

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Order Ditolak</Typography.Title>
      </div>
      <Space wrap style={{ marginBottom: 12 }}>
        <Select
          allowClear
          placeholder="Type"
          style={{ width: 180 }}
          value={draft.type}
          options={ORDER_TYPES.map((item) => ({ value: item.code, label: item.label }))}
          onChange={(value?: string) => setDraft((current) => ({ ...current, type: value }))}
        />
        <Input placeholder="Customer id" style={{ width: 140 }} value={draft.customer ?? ''} onChange={set('customer')} />
        <Input placeholder="Online store id" style={{ width: 140 }} value={draft.online_store ?? ''} onChange={set('online_store')} />
        <Input placeholder="Order id" style={{ width: 220 }} value={draft.order ?? ''} onChange={set('order')} />
        <Input type="date" style={{ width: 160 }} value={draft.tanggal_dari ?? ''} onChange={set('tanggal_dari')} />
        <span>to</span>
        <Input type="date" style={{ width: 160 }} value={draft.tanggal_sampai ?? ''} onChange={set('tanggal_sampai')} />
        <Button
          type="primary"
          onClick={() => {
            setFilters(draft)
            setPage(1)
          }}
        >
          Filter
        </Button>
      </Space>
      <ErrorList errors={errors} />
      <Table
        size="small"
        rowKey="id"
        loading={loading}
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        onRow={rowLink<OrderDitolak>(navigate, (row) => `/order-ditolak/${row.id}`)}
        columns={[
          { title: 'Id', dataIndex: 'id' },
          { title: 'Tanggal', dataIndex: 'tanggal' },
          { title: 'Type', dataIndex: 'type' },
          { title: 'Order', dataIndex: 'order', render: (id: string) => <Link to={`/orders/${id}`}>{id}</Link> },
          { title: 'Customer / Store', render: (_: unknown, row: OrderDitolak) => party(row) },
          { title: 'Lines', dataIndex: 'lines_count' },
          { title: 'Qty Ditolak', dataIndex: 'qty_ditolak' },
        ]}
      />
      <Pagination style={{ marginTop: 12 }} current={page} total={total} pageSize={20} showSizeChanger={false} onChange={setPage} />
    </div>
  )
}

export function OrderDitolakDetailPage() {
  const { id = '' } = useParams()
  const [od, setOd] = useState<OrderDitolak | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    getOrderDitolak(id)
      .then(setOd)
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  if (!od) {
    return <div className="page-card"><ErrorList errors={errors} /></div>
  }
  const customerKind = od.type !== 'OO'
  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>{od.id}</Typography.Title>
      </div>
      <Descriptions size="small" bordered column={2}>
        <Descriptions.Item label="Order">
          <Link to={`/orders/${od.order}`}>{od.order}</Link> ({od.type})
        </Descriptions.Item>
        <Descriptions.Item label="Tanggal">{od.tanggal}</Descriptions.Item>
        <Descriptions.Item label={customerKind ? 'Customer' : 'Online Store'}>{party(od)}</Descriptions.Item>
        <Descriptions.Item label="Dibuat">{od.user} · {od.dibuat.slice(0, 16).replace('T', ' ')}</Descriptions.Item>
      </Descriptions>
      <Table
        style={{ marginTop: 16 }}
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={od.lines}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: 'Barang', dataIndex: 'barang' },
          { title: 'Nama', dataIndex: 'nama' },
          { title: 'Qty Diminta', dataIndex: 'qty_diminta' },
          ...(customerKind ? [{ title: 'Min Qty Diminta', dataIndex: 'min_qty_diminta' }] : []),
          { title: 'Qty Komputer', dataIndex: 'qty_komputer' },
          { title: 'Qty Alokasi', dataIndex: 'qty_alokasi' },
          { title: 'Qty Ditolak', dataIndex: 'qty_ditolak' },
          { title: 'Alasan', dataIndex: 'alasan', render: (value: string) => alasanTag(value) },
        ]}
      />
    </div>
  )
}
