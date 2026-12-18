import { useEffect, useState } from 'react'
import { Button, Input, Pagination, Segmented, Table, Tag, Typography } from 'antd'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors } from '../components/Errors.tsx'
import { rowLink } from '../components/rowLink.ts'
import { STATUS_COLORS, STATUS_LABELS, listPurchaseOrders } from './api.ts'
import type { PoStatus, PurchaseOrder } from './api.ts'
import { formatMoney } from './money.ts'

export default function PurchaseListPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const status = params.get('status') ?? 'OPEN'
  const q = params.get('q') ?? ''
  const page = Number(params.get('page') ?? '1')
  const [rows, setRows] = useState<PurchaseOrder[]>([])
  const [total, setTotal] = useState(0)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    listPurchaseOrders({ page, status: status === 'ALL' ? '' : status, q })
      .then((data) => {
        setRows(data.results)
        setTotal(data.count)
        setErrors([])
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [page, status, q])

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
        <Typography.Title level={3}>Purchase Orders</Typography.Title>
        <div className="toolbar">
          <Button type="primary" onClick={() => navigate('/purchase-orders/new')}>
            Create
          </Button>
        </div>
      </div>
      <div className="toolbar" style={{ marginBottom: 12 }}>
        <Segmented
          value={status}
          onChange={(value) => update({ status: String(value), page: '' })}
          options={[
            { value: 'OPEN', label: 'Open' },
            { value: 'RECEIVED', label: 'Received' },
            { value: 'CANCELLED', label: 'Cancelled' },
            { value: 'ALL', label: 'All' },
          ]}
        />
        <Input.Search
          allowClear
          defaultValue={q}
          placeholder="Id, supplier, or barang"
          style={{ maxWidth: 320 }}
          onSearch={(value) => update({ q: value.trim(), page: '' })}
        />
      </div>
      <Errors errors={errors} />
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        onRow={rowLink<PurchaseOrder>(navigate, (row) => `/purchase-orders/${row.id}`)}
        columns={[
          { title: 'Id', dataIndex: 'id', },
          { title: 'Supplier', render: (_: unknown, row: PurchaseOrder) => `${row.supplier} · ${row.supplier_nama}` },
          { title: 'Tanggal', dataIndex: 'tanggal' },
          { title: 'DPP', dataIndex: 'dpp', align: 'right' as const, render: formatMoney },
          { title: 'PPN', dataIndex: 'ppn', align: 'right' as const, render: formatMoney },
          {
            title: 'Status',
            dataIndex: 'status',
            render: (value: PoStatus) => <Tag color={STATUS_COLORS[value]}>{STATUS_LABELS[value]}</Tag>,
          },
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
