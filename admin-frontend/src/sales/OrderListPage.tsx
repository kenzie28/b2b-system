import { useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Checkbox, Input, Pagination, Space, Table, Tag, Typography } from 'antd'
import { Link } from 'react-router-dom'
import type { RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import SalesCsvModal from './SalesCsvModal.tsx'
import { ORDER_EXAMPLES } from './csvExamples.ts'
import { ORDER_TYPES, STATE_COLORS, STATE_LABELS, errorsOf, listOrders } from './api.ts'
import type { Order, OrderType } from './api.ts'

const ALL_TYPES = ORDER_TYPES.map((item) => item.code as string)
const ALL_STATES = Object.keys(STATE_LABELS)

/** All orders, or one type's orders when `fixedType` is set (the per-type pages under Penjualan). */
export default function OrderListPage({ fixedType }: { fixedType?: OrderType }) {
  const { message } = AntApp.useApp()
  const [page, setPage] = useState(1)
  const [types, setTypes] = useState<string[]>(fixedType ? [fixedType] : ALL_TYPES)
  const [states, setStates] = useState<string[]>(ALL_STATES)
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
    if (types.length === 0 || states.length === 0) {
      setRows([])
      setTotal(0)
      setErrors([])
      return
    }
    setLoading(true)
    listOrders({
      page,
      // Everything checked means no filter.
      type: !fixedType && types.length === ALL_TYPES.length ? undefined : types.join(','),
      state: states.length === ALL_STATES.length ? undefined : states.join(','),
      q: query,
    })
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
  }, [page, types, states, query, tick])

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>{fixedType ? ORDER_TYPES.find((item) => item.code === fixedType)?.label : 'Orders'}</Typography.Title>
        <div className="toolbar">
          {ORDER_TYPES.filter((item) => !fixedType || item.code === fixedType).map((item) => (
            <Button key={item.code} onClick={() => setCsvType(item.code)}>
              New {item.code}
            </Button>
          ))}
        </div>
      </div>
      <div className="order-filters" style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 12 }}>
        {!fixedType && (
          <div>
            <Typography.Text strong style={{ marginRight: 12 }}>Type</Typography.Text>
            <Checkbox.Group
              value={types}
              options={ORDER_TYPES.map((item) => ({ value: item.code, label: `${item.code} · ${item.label}` }))}
              onChange={(value) => {
                setTypes(value as string[])
                setPage(1)
              }}
            />
          </div>
        )}
        <div>
          <Typography.Text strong style={{ marginRight: 12 }}>State</Typography.Text>
          <Checkbox.Group
            value={states}
            options={Object.entries(STATE_LABELS).map(([value, label]) => ({ value, label }))}
            onChange={(value) => {
              setStates(value as string[])
              setPage(1)
            }}
          />
        </div>
      </div>
      <Space wrap style={{ marginBottom: 12 }}>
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
          title={`New ${csvType} · ${ORDER_TYPES.find((item) => item.code === csvType)?.label}`}
          base="/api/sales/orders"
          query={`?type=${csvType}`}
          templateName={`order-${csvType}.csv`}
          example={ORDER_EXAMPLES[csvType]}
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
