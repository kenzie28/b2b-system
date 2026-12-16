import { useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Checkbox, Dropdown, Input, Pagination, Segmented, Space, Table, Tag, Typography } from 'antd'
import { Link, useNavigate } from 'react-router-dom'
import type { RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import ReserveModal from './ReserveModal.tsx'
import SalesCsvModal from './SalesCsvModal.tsx'
import { ORDER_EXAMPLES } from './csvExamples.ts'
import { ORDER_TYPES, STATE_COLORS, STATE_LABELS, errorsOf, listOrders } from './api.ts'
import type { Order, OrderType } from './api.ts'
import { rowLink } from '../components/rowLink.ts'

const ALL_TYPES = ORDER_TYPES.map((item) => item.code as string)

function typeSummary(types: string[]) {
  if (types.length === ALL_TYPES.length) {
    return 'All'
  }
  if (types.length === 0) {
    return 'None'
  }
  return ORDER_TYPES.filter((item) => types.includes(item.code))
    .map((item) => item.label)
    .join(', ')
}

/** All orders, or one type's orders when `fixedType` is set (the per-type pages under Penjualan). */
export default function OrderListPage({ fixedType }: { fixedType?: OrderType }) {
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [page, setPage] = useState(1)
  const [types, setTypes] = useState<string[]>(fixedType ? [fixedType] : ALL_TYPES)
  // Every order list opens on the Pending tab (owner, 2026-12-13).
  const [state, setState] = useState('PENDING')
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [rows, setRows] = useState<Order[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [errors, setErrors] = useState<RowError[]>([])
  const [tick, setTick] = useState(0)
  const [csvType, setCsvType] = useState<OrderType | null>(null)
  // Reserve stock: only on the Pending filter.
  const [selected, setSelected] = useState<string[]>([])
  const [reserving, setReserving] = useState(false)
  const pendingView = state === 'PENDING'

  useEffect(() => {
    let cancelled = false
    if (types.length === 0) {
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
      state: state === 'ALL' ? undefined : state,
      q: query,
    })
      .then((data) => {
        if (!cancelled) {
          setRows(data.results)
          setSelected([])
          setTotal(data.count)
          setErrors([])
        }
      })
      .catch((error: unknown) => !cancelled && setErrors(errorsOf(error)))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [page, types, state, query, tick])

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
            <Dropdown
              trigger={['click']}
              popupRender={() => (
                <div className="type-filter-popup">
                  <Checkbox
                    checked={types.length === ALL_TYPES.length}
                    indeterminate={types.length > 0 && types.length < ALL_TYPES.length}
                    onChange={(event) => {
                      setTypes(event.target.checked ? ALL_TYPES : [])
                      setPage(1)
                    }}
                  >
                    All Types
                  </Checkbox>
                  <Checkbox.Group
                    className="type-filter-options"
                    value={types}
                    options={ORDER_TYPES.map((item) => ({ value: item.code, label: item.label }))}
                    onChange={(value) => {
                      setTypes(value as string[])
                      setPage(1)
                    }}
                  />
                </div>
              )}
            >
              <Button>
                Type: {typeSummary(types)} <span aria-hidden="true">▾</span>
              </Button>
            </Dropdown>
          </div>
        )}
        <div>
          <Segmented
            value={state}
            onChange={(value) => {
              setState(String(value))
              setPage(1)
            }}
            options={[
              ...Object.entries(STATE_LABELS).map(([value, label]) => ({ value, label })),
              { value: 'ALL', label: 'All' },
            ]}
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
        {pendingView && (
          <Button type="primary" disabled={selected.length === 0} onClick={() => setReserving(true)}>
            Reserve Selected{selected.length ? ` (${selected.length})` : ''}
          </Button>
        )}
      </Space>
      {errors.length > 0 && <Alert type="error" showIcon title={errors.map(formatError).join(' ')} />}
      <Table
        size="small"
        rowKey="id"
        loading={loading}
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        rowSelection={
          pendingView
            ? {
                selectedRowKeys: selected,
                onChange: (keys) => setSelected(keys as string[]),
                getCheckboxProps: (row: Order) => ({ disabled: !row.can_reserve }),
              }
            : undefined
        }
        onRow={rowLink<Order>(navigate, (row) => `/orders/${row.id}`)}
        columns={[
          { title: 'Order', dataIndex: 'id' },
          { title: 'Type', dataIndex: 'type' },
          { title: 'Tanggal', dataIndex: 'tanggal' },
          {
            title: 'Customer / Store',
            render: (_: unknown, row: Order) =>
              row.type === 'OO' ? `${row.online_store} · ${row.online_store_name}` : `${row.customer} · ${row.customer_nama}`,
          },
          // Only the All tab mixes states; on a state tab the column would repeat the tab (owner, 2026-12-13).
          ...(state === 'ALL'
            ? [
                {
                  title: 'State',
                  dataIndex: 'state',
                  render: (value: string) => <Tag color={STATE_COLORS[value]}>{STATE_LABELS[value] ?? value}</Tag>,
                },
              ]
            : []),
          {
            title: 'Lines (Diminta / Alokasi)',
            render: (_: unknown, row: Order) => (
              <div>
                {row.lines.map((line) =>
                  line.qty_alokasi == null ? (
                    // PENDING: what it is waiting for, against live computer stock plus what it holds.
                    <div
                      key={line.barang}
                      className={(line.computer_stock ?? 0) + (line.qty_reserved ?? 0) < (line.min_qty_diminta ?? 0) ? 'text-danger' : undefined}
                    >
                      {line.barang} · {line.qty_diminta} / stock {line.computer_stock ?? '—'}
                      {line.qty_reserved ? ` · reserved ${line.qty_reserved}` : ''}
                    </div>
                  ) : (
                    <div key={line.barang} className={line.qty_alokasi < line.qty_diminta ? 'text-danger' : undefined}>
                      {line.barang} · {line.qty_diminta} / {line.qty_alokasi}
                    </div>
                  ),
                )}
              </div>
            ),
          },
          ...(pendingView
            ? [
                {
                  title: 'Reserved',
                  render: (_: unknown, row: Order) =>
                    `${row.qty_reserved} / ${row.lines.reduce((sum, line) => sum + line.qty_diminta, 0)}`,
                },
              ]
            : []),
          {
            title: 'Work Order',
            dataIndex: 'work_order',
            render: (id: string | null) => (id ? <Link to={`/work-orders/${id}`}>{id}</Link> : '—'),
          },
        ]}
      />
      <Pagination style={{ marginTop: 12 }} current={page} total={total} pageSize={20} showSizeChanger={false} onChange={setPage} />
      {reserving && (
        <ReserveModal
          orders={selected}
          onClose={() => setReserving(false)}
          onDone={(reserved) => {
            message.success(reserved ? `${reserved} reserved.` : 'Nothing new to reserve.')
            setReserving(false)
            setTick((value) => value + 1)
          }}
        />
      )}
      {csvType && (
        <SalesCsvModal
          open
          title={`New ${csvType} · ${ORDER_TYPES.find((item) => item.code === csvType)?.label}`}
          base="/api/sales/orders"
          query={`?type=${csvType}`}
          templateName={`order-${csvType}.csv`}
          example={ORDER_EXAMPLES[csvType]}
          pickLokasi={csvType === 'OO' ? undefined : csvType}
          onClose={() => setCsvType(null)}
          onDone={(created) => {
            message.success(`${created.length} order${created.length === 1 ? '' : 's'} saved and allocated.`)
            setCsvType(null)
            setTick((value) => value + 1)
          }}
        />
      )}
    </div>
  )
}
