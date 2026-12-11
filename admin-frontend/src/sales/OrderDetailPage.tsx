import { useCallback, useEffect, useState } from 'react'
import {
  Alert,
  App as AntApp,
  Button,
  Descriptions,
  InputNumber,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd'
import { Link, useNavigate, useParams } from 'react-router-dom'
import type { RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import {
  STATE_COLORS,
  STATE_LABELS,
  deleteOrder,
  errorsOf,
  getOrder,
  postStockCheck,
  previewStockCheck,
  updateAlamat,
} from './api.ts'
import type { Order, Plan, PlanRow } from './api.ts'

const RESULT_COLORS: Record<string, string> = { SHIP: 'green', WAIT: 'gold', REMOVE: 'red' }

function purchaseText(row: PlanRow) {
  const purchase = row.purchase
  if (!purchase) {
    return '—'
  }
  if (purchase.kind === 'NEW') {
    return `New PO ${purchase.qty} (${purchase.supplier})`
  }
  if (purchase.kind === 'OPEN') {
    return `Open PO ${purchase.purchase_orders?.join(', ')}`
  }
  if (purchase.kind === 'SHORT') {
    return `Short ${purchase.qty}`
  }
  return 'Blocked'
}

function ErrorList({ errors }: { errors: RowError[] }) {
  if (!errors.length) {
    return null
  }
  return (
    <Alert
      type="error"
      showIcon
      style={{ margin: '12px 0' }}
      title={
        <ul className="error-list">
          {errors.map((error, index) => (
            <li key={index}>{formatError(error)}</li>
          ))}
        </ul>
      }
    />
  )
}

export default function OrderDetailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [order, setOrder] = useState<Order | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [plan, setPlan] = useState<Plan | null>(null)
  const [promised, setPromised] = useState<Record<string, number>>({})
  const [busy, setBusy] = useState(false)

  const reload = useCallback(() => {
    getOrder(id)
      .then((data) => {
        setOrder(data)
        setErrors([])
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  useEffect(reload, [reload])

  const runPreview = async (next: Record<string, number>) => {
    try {
      setPlan(await previewStockCheck(id, next))
      setErrors([])
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const postPlan = async () => {
    if (!plan) {
      return
    }
    setBusy(true)
    const expected = Object.fromEntries(plan.rows.map((row) => [row.barang, row.computer_stock]))
    try {
      const result = await postStockCheck(id, promised, expected)
      message.success(result.work_order ? `Work order ${result.work_order} created.` : 'Stock check posted.')
      setPlan(null)
      reload()
    } catch (error: unknown) {
      setErrors(errorsOf(error))
      void runPreview({})
    } finally {
      setBusy(false)
    }
  }

  if (!order) {
    return <div className="page-card"><ErrorList errors={errors} /></div>
  }

  const editable = !order.work_order
  const customerKind = order.type !== 'OO'
  const canCheck = editable && (order.state === 'ENTERED' || order.state === 'WAITING' || order.state === 'BLOCKED')

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>
          {order.id} <Tag color={STATE_COLORS[order.state]}>{STATE_LABELS[order.state]}</Tag>
        </Typography.Title>
        <div className="toolbar">
          {editable && <Button onClick={() => navigate(`/orders/${order.id}/edit`)}>Edit</Button>}
          {editable && (
            <Popconfirm
              title="Delete this order?"
              onConfirm={async () => {
                try {
                  await deleteOrder(order.id)
                  message.success('Order deleted.')
                  navigate('/orders')
                } catch (error: unknown) {
                  setErrors(errorsOf(error))
                }
              }}
            >
              <Button danger>Delete</Button>
            </Popconfirm>
          )}
          {canCheck && (
            <Button
              type="primary"
              onClick={() => {
                setPromised({})
                void runPreview({})
              }}
            >
              Check Stock
            </Button>
          )}
          {order.can_delivery_edit && (
            <Button onClick={() => navigate(`/work-orders/${order.work_order}#delivery-edit`)}>Create Delivery Edit</Button>
          )}
          {order.work_order && (
            <Button type="primary" onClick={() => navigate(`/work-orders/${order.work_order}`)}>
              Work Order
            </Button>
          )}
        </div>
      </div>
      <ErrorList errors={errors} />
      <Descriptions size="small" bordered column={2}>
        <Descriptions.Item label="Type">{order.type}</Descriptions.Item>
        <Descriptions.Item label="Tanggal">{order.tanggal}</Descriptions.Item>
        {customerKind ? (
          <>
            <Descriptions.Item label="Customer">
              {order.customer} · {order.customer_nama} {order.customer_aktif ? '' : <Tag color="red">Inactive</Tag>}
            </Descriptions.Item>
            <Descriptions.Item label="Lokasi">
              {order.customer_lokasi} · {order.nama_pic} {order.no_hp}
            </Descriptions.Item>
            <Descriptions.Item label="Jenis Alamat">
              <Select
                size="small"
                style={{ width: 180 }}
                value={order.jenis_alamat}
                disabled={['IN_DELIVERY', 'CLOSED'].includes(order.state)}
                options={['ALAMAT_KIRIM', 'ALAMAT_TOKO', 'ALAMAT_PT'].map((value) => ({ value, label: value }))}
                onChange={async (value: string) => {
                  try {
                    setOrder(await updateAlamat(order.id, value))
                  } catch (error: unknown) {
                    setErrors(errorsOf(error))
                  }
                }}
              />
            </Descriptions.Item>
            <Descriptions.Item label="Min Qty Ditunggu">{order.min_qty_ditunggu ? 'Yes' : 'No'}</Descriptions.Item>
          </>
        ) : (
          <Descriptions.Item label="Online Store">
            {order.online_store} · {order.online_store_name} ({order.platform})
          </Descriptions.Item>
        )}
        <Descriptions.Item label="Alamat" span={2}>{order.alamat}</Descriptions.Item>
        <Descriptions.Item label="Dibuat">{order.user} · {order.dibuat.slice(0, 16).replace('T', ' ')}</Descriptions.Item>
        <Descriptions.Item label="Update Terakhir">{order.update_terakhir.slice(0, 16).replace('T', ' ')}</Descriptions.Item>
        {order.work_order && (
          <Descriptions.Item label="Work Order" span={2}>
            <Link to={`/work-orders/${order.work_order}`}>{order.work_order}</Link>
          </Descriptions.Item>
        )}
      </Descriptions>

      <Typography.Title level={5} style={{ marginTop: 16 }}>Lines</Typography.Title>
      <Table
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={order.lines}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: 'Barang', dataIndex: 'barang' },
          { title: 'Nama', dataIndex: 'nama' },
          { title: 'Qty Diminta', dataIndex: 'qty' },
          ...(customerKind ? [{ title: 'Min Qty', dataIndex: 'min_qty' }] : []),
          { title: 'Computer Stock', dataIndex: 'computer_stock' },
          ...(order.work_order
            ? [
                { title: 'Qty Work Order', dataIndex: 'qty_work_order' },
                {
                  title: 'Selisih',
                  dataIndex: 'selisih',
                  render: (value: number) => (value ? <Tag color="orange">{value}</Tag> : '0'),
                },
                { title: 'Qty Ketemu', dataIndex: 'qty_ketemu' },
              ]
            : []),
          ...(order.type === 'SO'
            ? [
                { title: 'MSRP', dataIndex: 'msrp' },
                { title: 'Diskon %', dataIndex: 'diskon' },
              ]
            : []),
          ...(order.type === 'OO'
            ? [
                { title: 'Hrg Jual', dataIndex: 'hrg_jual' },
                { title: 'Diskon Nominal', dataIndex: 'diskon_nominal' },
              ]
            : []),
        ]}
      />

      {plan && (
        <div style={{ marginTop: 24 }}>
          <Typography.Title level={4}>
            Stock Check: {plan.outcome === 'HOLD' ? 'Hold (Order Waits)' : plan.outcome === 'RESERVE' ? 'Reserve' : 'Not Available'}
          </Typography.Title>
          {plan.blocked_reason && <Alert type="warning" showIcon title={plan.blocked_reason} style={{ marginBottom: 12 }} />}
          <ErrorList errors={plan.errors} />
          <Table
            size="small"
            rowKey="barang"
            pagination={false}
            dataSource={plan.rows}
            scroll={{ x: 'max-content' }}
            columns={[
              { title: 'Barang', render: (_: unknown, row: PlanRow) => `${row.barang} · ${row.nama}` },
              { title: 'Qty', dataIndex: 'qty' },
              { title: 'Min Qty', dataIndex: 'min_qty', render: (value: number | null) => value ?? 0 },
              { title: 'Computer Stock', dataIndex: 'computer_stock' },
              {
                title: 'Promised',
                render: (_: unknown, row: PlanRow) =>
                  plan.outcome === 'RESERVE' && row.result === 'SHIP' ? (
                    <InputNumber
                      size="small"
                      min={Math.max(row.min_qty ?? 0, 1)}
                      max={Math.min(row.qty, row.computer_stock)}
                      value={promised[row.barang] ?? row.promised ?? undefined}
                      onChange={(value) => {
                        const next = { ...promised }
                        if (value == null) {
                          delete next[row.barang]
                        } else {
                          next[row.barang] = Number(value)
                        }
                        setPromised(next)
                        void runPreview(next)
                      }}
                    />
                  ) : (
                    '—'
                  ),
              },
              { title: 'Result', dataIndex: 'result', render: (value: string) => <Tag color={RESULT_COLORS[value]}>{value}</Tag> },
              { title: 'Need', dataIndex: 'need' },
              { title: 'Purchase', render: (_: unknown, row: PlanRow) => purchaseText(row) },
              {
                title: 'Slices',
                render: (_: unknown, row: PlanRow) => row.slices.map((slice) => `${slice.lokasi}: ${slice.qty}`).join(', ') || '—',
              },
            ]}
          />
          <Space style={{ marginTop: 12 }}>
            <Button type="primary" disabled={!plan.can_post} loading={busy} onClick={() => void postPlan()}>
              Post
            </Button>
            <Button onClick={() => setPlan(null)}>Close</Button>
          </Space>
        </div>
      )}
    </div>
  )
}
