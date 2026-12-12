import { useCallback, useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Input, Modal, Pagination, Segmented, Space, Table, Tag, Typography } from 'antd'
import { Link, useNavigate } from 'react-router-dom'
import type { RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import { ALASAN_COLORS, ALASAN_LABELS } from '../sales/api.ts'
import {
  SARAN_STATUS_COLORS,
  SARAN_STATUS_LABELS,
  dismissSaran,
  errorsOf,
  listSaran,
  listSaranForSupplier,
  listSaranSuppliers,
} from './api.ts'
import type { Saran, SaranCounts, SaranPrefill, SaranStatus, SaranSupplier } from './api.ts'

type View = SaranStatus | 'ALL'

const alasanTag = (value: string) => <Tag color={ALASAN_COLORS[value]}>{ALASAN_LABELS[value] ?? value}</Tag>
const when = (value: string | null) => (value ? value.slice(0, 16).replace('T', ' ') : '—')

/** Pembelian → Saran Purchase Order: what Order Ditolak lines did not get. Pending saran are made into a PO per
 *  supplier, or dismissed by someone on the System Controls list. Nothing is deleted: Fulfilled and Dismissed stay. */
export default function SaranPage() {
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [view, setView] = useState<View>('PENDING')
  const [counts, setCounts] = useState<SaranCounts | null>(null)
  const [canDismiss, setCanDismiss] = useState(false)
  const [suppliers, setSuppliers] = useState<SaranSupplier[]>([])
  const [supplier, setSupplier] = useState<string | null>(null)
  const [rows, setRows] = useState<Saran[]>([])
  const [selected, setSelected] = useState<number[]>([])
  const [listed, setListed] = useState<Saran[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [errors, setErrors] = useState<RowError[]>([])
  const [loading, setLoading] = useState(false)
  const [dismissing, setDismissing] = useState(false)
  const [alasan, setAlasan] = useState('')
  const [tick, setTick] = useState(0)
  const reload = useCallback(() => setTick((value) => value + 1), [])

  // Pending: the supplier summary, then the chosen supplier's saran.
  useEffect(() => {
    if (view !== 'PENDING') {
      return
    }
    listSaranSuppliers()
      .then((data) => {
        setSuppliers(data.results)
        setCounts(data.counts)
        setCanDismiss(data.can_dismiss)
        setSupplier((current) =>
          current && data.results.some((row) => row.supplier === current) ? current : (data.results[0]?.supplier ?? null),
        )
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [view, tick])

  useEffect(() => {
    if (view !== 'PENDING' || !supplier) {
      setRows([])
      return
    }
    setLoading(true)
    listSaranForSupplier(supplier)
      .then((data) => {
        setRows(data.results)
        setSelected(data.results.filter((row) => row.aktif).map((row) => row.id))
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
      .finally(() => setLoading(false))
  }, [view, supplier, tick])

  // Fulfilled, Dismissed, All: a paged list.
  useEffect(() => {
    if (view === 'PENDING') {
      return
    }
    setLoading(true)
    listSaran({ status: view, page, q: query })
      .then((data) => {
        setListed(data.results)
        setTotal(data.count)
        setCounts(data.counts)
        setCanDismiss(data.can_dismiss)
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
      .finally(() => setLoading(false))
  }, [view, page, query, tick])

  const makePurchaseOrder = () => {
    const picked = rows.filter((row) => selected.includes(row.id))
    // One PO line per barang: the saran qty summed.
    const byBarang = new Map<string, SaranPrefill['lines'][number]>()
    for (const row of picked) {
      const line = byBarang.get(row.barang)
      if (line) {
        line.qty += row.qty
      } else {
        byBarang.set(row.barang, {
          barang: row.barang, nama: row.nama, satuan: row.satuan, aktif: row.aktif, price: row.last_price, qty: row.qty,
        })
      }
    }
    const prefill: SaranPrefill = { supplier: supplier ?? '', saran: picked.map((row) => row.id), lines: [...byBarang.values()] }
    navigate('/purchase-orders/new', { state: { saran: prefill } })
  }

  const dismiss = async () => {
    try {
      const result = await dismissSaran(selected, alasan)
      message.success(`${result.dismissed.length} saran dismissed.`)
      setDismissing(false)
      setAlasan('')
      reload()
    } catch (error: unknown) {
      setErrors(errorsOf(error))
      setDismissing(false)
    }
  }

  const current = suppliers.find((row) => row.supplier === supplier)
  const count = (status: SaranStatus) => (counts ? ` (${counts[status]})` : '')
  const barangCell = (_: unknown, row: Saran) => (
    <span>
      {row.barang} · {row.nama} {!row.aktif && <Tag>Inactive</Tag>}
    </span>
  )
  const orderCell = (id: string) => <Link to={`/orders/${id}`}>{id}</Link>
  const remadeCell = (_: unknown, row: Saran) =>
    row.penerimaan_barang_edit ? `${row.penerimaan_barang_edit} (replaces saran ${row.asal})` : '—'

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Saran Purchase Order</Typography.Title>
      </div>
      <Typography.Paragraph type="secondary">
        Every Order Ditolak line becomes a saran: the barang and the qty that was not allocated. Pending saran are made
        into one Purchase Order per supplier (the barang's default supplier) and are Dalam Proses until it is received
        (Fulfilled), or are dismissed. A Penerimaan Barang Edit that lowers a received qty makes a new pending saran.
        Nothing is deleted.
      </Typography.Paragraph>
      <Segmented
        style={{ marginBottom: 12 }}
        value={view}
        onChange={(value) => {
          setView(value as View)
          setPage(1)
          setErrors([])
        }}
        options={[
          { value: 'PENDING', label: `Pending${count('PENDING')}` },
          { value: 'DALAM_PROSES', label: `Dalam Proses${count('DALAM_PROSES')}` },
          { value: 'FULFILLED', label: `Fulfilled${count('FULFILLED')}` },
          { value: 'DISMISSED', label: `Dismissed${count('DISMISSED')}` },
          { value: 'ALL', label: 'All' },
        ]}
      />
      {errors.length > 0 && <Alert type="error" showIcon style={{ marginBottom: 12 }} title={errors.map(formatError).join(' ')} />}

      {view === 'PENDING' ? (
        <>
          <Table
            size="small"
            rowKey="supplier"
            pagination={false}
            dataSource={suppliers}
            locale={{ emptyText: 'No pending saran.' }}
            rowClassName={(row: SaranSupplier) => (row.supplier === supplier ? 'ant-table-row-selected clickable-row' : 'clickable-row')}
            onRow={(row: SaranSupplier) => ({ onClick: () => setSupplier(row.supplier) })}
            columns={[
              {
                title: 'Supplier',
                render: (_: unknown, row: SaranSupplier) => (
                  <span>
                    {row.supplier} · {row.nama} {!row.aktif && <Tag color="red">Inactive</Tag>}
                  </span>
                ),
              },
              { title: 'Saran', dataIndex: 'saran' },
              { title: 'Barang', dataIndex: 'barang' },
              { title: 'Total Qty', dataIndex: 'qty' },
            ]}
          />
          {current && (
            <>
              <div className="page-heading" style={{ marginTop: 16 }}>
                <Typography.Title level={5}>
                  {current.supplier} · {current.nama}
                </Typography.Title>
                <Space>
                  {canDismiss && (
                    <Button danger disabled={!selected.length} onClick={() => setDismissing(true)}>
                      Dismiss{selected.length ? ` (${selected.length})` : ''}
                    </Button>
                  )}
                  <Button type="primary" disabled={!selected.length || !current.aktif} onClick={makePurchaseOrder}>
                    Make Purchase Order{selected.length ? ` (${selected.length})` : ''}
                  </Button>
                </Space>
              </div>
              {!current.aktif && (
                <Alert type="warning" showIcon style={{ marginBottom: 8 }} title="This supplier is inactive: a Purchase Order cannot be made." />
              )}
              <Table
                size="small"
                rowKey="id"
                loading={loading}
                pagination={false}
                dataSource={rows}
                scroll={{ x: 'max-content' }}
                rowSelection={{
                  selectedRowKeys: selected,
                  onChange: (keys) => setSelected(keys as number[]),
                  // An inactive barang cannot go on a PO, but can still be dismissed.
                  getCheckboxProps: (row: Saran) => ({ disabled: !row.aktif && !canDismiss }),
                }}
                columns={[
                  { title: 'Barang', render: barangCell },
                  { title: 'Qty', render: (_: unknown, row: Saran) => `${row.qty} ${row.satuan}` },
                  { title: 'Alasan', dataIndex: 'alasan', render: alasanTag },
                  { title: 'Order', dataIndex: 'order', render: orderCell },
                  {
                    title: 'Order Ditolak',
                    dataIndex: 'order_ditolak',
                    render: (id: string) => <Link to={`/order-ditolak/${id}`}>{id}</Link>,
                  },
                  { title: 'Dibuat', dataIndex: 'dibuat', render: when },
                  { title: 'From PB Edit', render: remadeCell },
                ]}
              />
            </>
          )}
        </>
      ) : (
        <>
          <Space style={{ marginBottom: 12 }}>
            <Input.Search
              placeholder="Barang or order id"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onSearch={(value) => {
                setQuery(value.trim())
                setPage(1)
              }}
              style={{ width: 280 }}
            />
          </Space>
          <Table
            size="small"
            rowKey="id"
            loading={loading}
            pagination={false}
            dataSource={listed}
            scroll={{ x: 'max-content' }}
            columns={[
              {
                title: 'Status',
                dataIndex: 'status',
                render: (value: SaranStatus) => <Tag color={SARAN_STATUS_COLORS[value]}>{SARAN_STATUS_LABELS[value]}</Tag>,
              },
              { title: 'Barang', render: barangCell },
              { title: 'Qty', dataIndex: 'qty' },
              { title: 'Supplier', render: (_: unknown, row: Saran) => `${row.supplier} · ${row.supplier_nama}` },
              { title: 'Alasan', dataIndex: 'alasan', render: alasanTag },
              { title: 'Order', dataIndex: 'order', render: orderCell },
              { title: 'Dibuat', dataIndex: 'dibuat', render: when },
              { title: 'From PB Edit', render: remadeCell },
              ...(view !== 'DISMISSED'
                ? [
                    {
                      title: 'Purchase Order',
                      dataIndex: 'purchase_order',
                      render: (id: string | null) => (id ? <Link to={`/purchase-orders/${id}`}>{id}</Link> : '—'),
                    },
                  ]
                : []),
              ...(view === 'DISMISSED' || view === 'ALL'
                ? [
                    {
                      title: 'Dismissed',
                      render: (_: unknown, row: Saran) =>
                        row.status === 'DISMISSED' ? `${when(row.dismissed_at)} · ${row.dismissed_by}: ${row.alasan_dismiss}` : '—',
                    },
                  ]
                : []),
            ]}
          />
          <Pagination style={{ marginTop: 12 }} current={page} total={total} pageSize={20} showSizeChanger={false} onChange={setPage} />
        </>
      )}

      <Modal
        open={dismissing}
        title={`Dismiss ${selected.length} saran`}
        okText="Dismiss"
        okButtonProps={{ danger: true, disabled: !alasan.trim() }}
        onOk={() => void dismiss()}
        onCancel={() => setDismissing(false)}
      >
        <Typography.Paragraph type="secondary">
          They move to Dismissed with your name, the time and this reason. They are not deleted and cannot go on a
          Purchase Order afterwards.
        </Typography.Paragraph>
        <Input.TextArea
          rows={3}
          maxLength={200}
          showCount
          placeholder="Alasan (required)"
          value={alasan}
          onChange={(event) => setAlasan(event.target.value)}
        />
      </Modal>
    </div>
  )
}
