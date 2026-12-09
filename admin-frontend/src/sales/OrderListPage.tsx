import { useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Input, Pagination, Select, Space, Table, Tag, Typography } from 'antd'
import { Link, useNavigate } from 'react-router-dom'
import type { RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import SalesCsvModal from './SalesCsvModal.tsx'
import { ORDER_TYPES, STATE_COLORS, STATE_LABELS, errorsOf, listOrders } from './api.ts'
import type { Order, OrderType } from './api.ts'

export default function OrderListPage() {
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [page, setPage] = useState(1)
  const [type, setType] = useState<string | undefined>()
  const [state, setState] = useState<string | undefined>()
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [rows, setRows] = useState<Order[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [errors, setErrors] = useState<RowError[]>([])
  const [tick, setTick] = useState(0)
  const [csvType, setCsvType] = useState<OrderType | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    listOrders({ page, type, state, q: query })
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
  }, [page, type, state, query, tick])

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Orders</Typography.Title>
        <div className="toolbar">
          {ORDER_TYPES.map((item) => (
            <Button key={item.code} type={item.code === 'SO' ? 'primary' : 'default'} onClick={() => navigate(`/orders/new/${item.code}`)}>
              New {item.code}
            </Button>
          ))}
          <Select
            placeholder="Import CSV"
            style={{ width: 150 }}
            value={null}
            options={ORDER_TYPES.map((item) => ({ value: item.code, label: `Import ${item.code} CSV` }))}
            onChange={(value: OrderType) => setCsvType(value)}
          />
        </div>
      </div>
      <Space wrap style={{ marginBottom: 12 }}>
        <Select
          allowClear
          placeholder="Type"
          style={{ width: 180 }}
          value={type}
          options={ORDER_TYPES.map((item) => ({ value: item.code, label: `${item.code} · ${item.label}` }))}
          onChange={(value) => {
            setType(value)
            setPage(1)
          }}
        />
        <Select
          allowClear
          placeholder="State"
          style={{ width: 170 }}
          value={state}
          options={Object.entries(STATE_LABELS).map(([value, label]) => ({ value, label }))}
          onChange={(value) => {
            setState(value)
            setPage(1)
          }}
        />
        <Input.Search
          placeholder="Order id, customer, store"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onSearch={(value) => {
            setQuery(value.trim())
            setPage(1)
          }}
          style={{ width: 280 }}
        />
      </Space>
      {errors.length > 0 && <Alert type="error" showIcon title={errors.map(formatError).join(' ')} />}
      <Table
        size="small"
        rowKey="id"
        loading={loading}
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: 'Order', dataIndex: 'id', render: (id: string) => <Link to={`/orders/${id}`}>{id}</Link> },
          { title: 'Type', dataIndex: 'type' },
          { title: 'Tanggal', dataIndex: 'tanggal' },
          {
            title: 'Customer / store',
            render: (_: unknown, row: Order) =>
              row.type === 'OO' ? `${row.online_store} · ${row.online_store_name}` : `${row.customer} · ${row.customer_nama}`,
          },
          {
            title: 'State',
            dataIndex: 'state',
            render: (value: string) => <Tag color={STATE_COLORS[value]}>{STATE_LABELS[value] ?? value}</Tag>,
          },
          {
            title: 'Lines (qty / computer stock)',
            render: (_: unknown, row: Order) => (
              <div>
                {row.lines.map((line) => (
                  <div key={line.barang} className={!row.work_order && line.computer_stock < (line.min_qty ?? 0) ? 'text-danger' : undefined}>
                    {line.barang} · {line.qty} / {line.computer_stock}
                    {line.qty_work_order != null && line.selisih ? ` · WO ${line.qty_work_order} (${line.selisih})` : ''}
                  </div>
                ))}
              </div>
            ),
          },
          {
            title: 'Work order',
            dataIndex: 'work_order',
            render: (id: string | null) => (id ? <Link to={`/work-orders/${id}`}>{id}</Link> : '—'),
          },
        ]}
      />
      <Pagination style={{ marginTop: 12 }} current={page} total={total} pageSize={20} showSizeChanger={false} onChange={setPage} />
      {csvType && (
        <SalesCsvModal
          open
          title={`${csvType} order`}
          base="/api/sales/orders"
          query={`?type=${csvType}`}
          templateName={`order-${csvType}.csv`}
          onClose={() => setCsvType(null)}
          onDone={(created) => {
            message.success(`${created.length} order${created.length === 1 ? '' : 's'} saved.`)
            setCsvType(null)
            setTick((value) => value + 1)
          }}
        />
      )}
    </div>
  )
}
