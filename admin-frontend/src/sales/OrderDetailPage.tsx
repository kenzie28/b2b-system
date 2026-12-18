import { useCallback, useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Descriptions, Popconfirm, Select, Space, Table, Tag, Typography } from 'antd'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { ErrorAlert } from '../components/Errors.tsx'
import { RETUR_STATE_LABELS } from '../retur/api.ts'
import ReserveModal from './ReserveModal.tsx'
import { STATE_COLORS, STATE_LABELS, cancelOrder, getOrder, updateAlamat } from './api.ts'
import type { Order, OrderLine } from './api.ts'

function ErrorList({ errors }: { errors: RowError[] }) {
  return <ErrorAlert errors={errors} style={{ margin: '12px 0' }} />
}

const dash = (value: number | null | undefined) => (value == null ? '—' : value)

export default function OrderDetailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [order, setOrder] = useState<Order | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [reserving, setReserving] = useState(false)

  const reload = useCallback(() => {
    getOrder(id)
      .then((data) => {
        setOrder(data)
        setErrors([])
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  useEffect(reload, [reload])

  if (!order) {
    return <div className="page-card"><ErrorList errors={errors} /></div>
  }

  const customerKind = order.type !== 'OO'
  const pending = order.state === 'PENDING'
  const holding = pending && order.qty_reserved > 0
  // Jenis alamat changes only once the order is in the gudang, and not after load.
  // A work order exists only once the order is allocated.
  const alamatEditable = !!order.work_order && (order.state === 'PROSES_GUDANG' || order.state === 'READY')

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>
          {order.id} <Tag color={STATE_COLORS[order.state]}>{STATE_LABELS[order.state] ?? order.state}</Tag>
        </Typography.Title>
        <div className="toolbar">
          {order.can_reserve && (
            <Button onClick={() => setReserving(true)}>Reserve Stock</Button>
          )}
          {order.can_cancel && (
            <Popconfirm
              title="Cancel this pending order?"
              description={
                holding
                  ? `It becomes Batal and is never allocated. The ${order.qty_reserved} reserved are freed for other orders.`
                  : 'It becomes Batal and is never allocated.'
              }
              onConfirm={async () => {
                try {
                  setOrder(await cancelOrder(order.id))
                  message.success('Order cancelled.')
                } catch (error: unknown) {
                  setErrors(errorsOf(error))
                }
              }}
            >
              <Button danger>Cancel Order</Button>
            </Popconfirm>
          )}
          {order.order_ditolak && (
            <Button onClick={() => navigate(`/order-ditolak/${order.order_ditolak}`)}>Order Ditolak</Button>
          )}
          {order.can_delivery_edit && (
            <Button onClick={() => navigate(`/work-orders/${order.work_order}#delivery-edit`)}>Create Delivery Edit</Button>
          )}
          {order.can_retur && (
            <Button onClick={() => navigate(`/retur/new?type=${order.type === 'SO' ? 'SR' : 'OR'}&sumber=${order.id}`)}>
              Create Retur
            </Button>
          )}
          {order.work_order && (
            <Button type="primary" onClick={() => navigate(`/work-orders/${order.work_order}`)}>
              Work Order
            </Button>
          )}
        </div>
      </div>
      <ErrorList errors={errors} />
      {pending && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          title={holding ? 'Pending · sebagian direservasi' : 'Menunggu stock'}
          description={
            holding
              ? 'Order ini menahan stock yang sudah direservasi. Work order baru dibuat saat order dialokasikan. Order akan dialokasikan otomatis saat stock bertambah dan semua baris terpenuhi, termasuk stock yang sudah ditahan.'
              : 'Stock komputer pada beberapa baris masih di bawah min qty. Order akan dialokasikan otomatis saat stock bertambah dan semua baris terpenuhi.'
          }
        />
      )}
      {reserving && (
        <ReserveModal
          orders={[order.id]}
          onClose={() => setReserving(false)}
          onDone={(reserved) => {
            message.success(reserved ? `${reserved} reserved.` : 'Nothing new to reserve.')
            setReserving(false)
            reload()
          }}
        />
      )}
      <Descriptions size="small" bordered column={2}>
        <Descriptions.Item label="Type">{order.type}</Descriptions.Item>
        <Descriptions.Item label="Tanggal">{order.tanggal}</Descriptions.Item>
        {customerKind ? (
          <>
            <Descriptions.Item label="Customer">
              {order.customer} · {order.customer_nama} {order.customer_aktif ? '' : <Tag color="red">Inactive</Tag>}
            </Descriptions.Item>
            <Descriptions.Item label="Lokasi">
              {order.customer_lokasi} {order.customer_lokasi_nama} · {order.nama_pic} {order.no_hp}
            </Descriptions.Item>
            <Descriptions.Item label="Jenis Alamat">
              <Select
                size="small"
                style={{ width: 180 }}
                value={order.jenis_alamat}
                disabled={!alamatEditable}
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
        {order.no_sumber && (
          <Descriptions.Item label="No. Sumber">
            {order.no_sumber} {order.status_sumber ? <Tag>{order.status_sumber}</Tag> : null}
          </Descriptions.Item>
        )}
        {order.work_order && (
          <Descriptions.Item label="Work Order" span={2}>
            <Link to={`/work-orders/${order.work_order}`}>{order.work_order}</Link>
          </Descriptions.Item>
        )}
        {order.order_ditolak && (
          <Descriptions.Item label="Order Ditolak" span={2}>
            <Link to={`/order-ditolak/${order.order_ditolak}`}>{order.order_ditolak}</Link>
          </Descriptions.Item>
        )}
        {order.retur && order.retur.length > 0 && (
          <Descriptions.Item label="Retur" span={2}>
            <Space wrap>
              {order.retur.map((row) => (
                <Link key={row.id} to={`/retur/${row.id}`}>
                  {row.id} ({RETUR_STATE_LABELS[row.state] ?? row.state})
                </Link>
              ))}
            </Space>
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
          { title: 'Qty Diminta', dataIndex: 'qty_diminta' },
          ...(customerKind ? [{ title: 'Min Qty Diminta', dataIndex: 'min_qty_diminta' }] : []),
          ...(pending
            ? [
                {
                  title: 'Computer Stock (Now)',
                  render: (_: unknown, line: OrderLine) => {
                    const short = (line.computer_stock ?? 0) + (line.qty_reserved ?? 0) < (line.min_qty_diminta ?? 0)
                    return <span className={short ? 'text-danger' : undefined}>{line.computer_stock}</span>
                  },
                },
                { title: 'Reserved', dataIndex: 'qty_reserved' },
                {
                  title: 'Still Short',
                  render: (_: unknown, line: OrderLine) => line.qty_diminta - (line.qty_reserved ?? 0),
                },
              ]
            : [
                { title: 'Qty Komputer', dataIndex: 'qty_komputer', render: dash },
                {
                  title: 'Qty Alokasi',
                  render: (_: unknown, line: OrderLine) => {
                    if (line.qty_alokasi == null) {
                      return '—'
                    }
                    const ditolak = line.qty_diminta - line.qty_alokasi
                    return ditolak > 0 ? (
                      <>
                        {line.qty_alokasi}{' '}
                        <Tag color={line.qty_alokasi === 0 ? 'red' : 'orange'}>
                          {order.order_ditolak ? (
                            <Link to={`/order-ditolak/${order.order_ditolak}`}>−{ditolak} ditolak</Link>
                          ) : (
                            `−${ditolak}`
                          )}
                        </Tag>
                      </>
                    ) : (
                      line.qty_alokasi
                    )
                  },
                },
              ]),
          ...(order.work_order && !pending && order.state !== 'BATAL'
            ? [
                { title: 'Qty Order (WO)', dataIndex: 'qty_order' },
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
    </div>
  )
}
