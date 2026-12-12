import { useCallback, useEffect, useState } from 'react'
import {
  Alert,
  App as AntApp,
  Button,
  Card,
  Descriptions,
  Input,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd'
import { Link, useNavigate, useParams } from 'react-router-dom'
import type { RowError } from '../masters/types.ts'
import {
  KETERANGAN,
  STATUS_COLORS,
  STATUS_LABELS,
  cancelPurchaseOrder,
  correctPurchaseOrder,
  errorsOf,
  formatMoney,
  getPurchaseOrder,
  getGudang,
  receivePurchaseOrder,
  scaleMoney,
  sumMoney,
  times,
} from './api.ts'
import type { BarangOption, Gudang, PoLine, PurchaseOrder, ReceiptRow } from './api.ts'
import { BarangPicker, Errors, lineError } from './shared.tsx'

function localToday() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

export default function PurchaseDetailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [po, setPo] = useState<PurchaseOrder | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [mode, setMode] = useState<'view' | 'receive' | 'correct'>('view')

  const load = useCallback(() => {
    getPurchaseOrder(id)
      .then((data) => {
        setPo(data)
        setErrors([])
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  useEffect(load, [load])

  if (!po) {
    return (
      <div className="page-card">
        <Errors errors={errors} />
      </div>
    )
  }

  const cancel = async () => {
    try {
      setPo(await cancelPurchaseOrder(po.id))
      message.success('Purchase order cancelled.')
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const done = (data: PurchaseOrder, text: string) => {
    setPo(data)
    setMode('view')
    message.success(text)
    if (data.released_work_orders?.length) {
      message.info(`Waiting orders released: ${data.released_work_orders.length} work order(s) created.`)
    }
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>
          {po.id} <Tag color={STATUS_COLORS[po.status]}>{STATUS_LABELS[po.status]}</Tag>
        </Typography.Title>
        <div className="toolbar">
          {po.status === 'OPEN' && mode === 'view' && (
            <>
              <Button type="primary" onClick={() => setMode('receive')}>
                Receive
              </Button>
              <Button onClick={() => navigate(`/purchase-orders/${po.id}/edit`)}>Edit</Button>
              <Popconfirm title="Cancel this purchase order?" okText="Cancel Order" cancelText="Keep" onConfirm={() => void cancel()}>
                <Button danger>Cancel Order</Button>
              </Popconfirm>
            </>
          )}
          {po.status === 'RECEIVED' && mode === 'view' && (
            <Button type="primary" onClick={() => setMode('correct')}>
              New Correction
            </Button>
          )}
          <Button onClick={() => navigate('/purchase-orders')}>Back To List</Button>
        </div>
      </div>
      <Errors errors={errors} />
      <Descriptions size="small" bordered column={{ xs: 1, md: 2 }} style={{ marginBottom: 16 }}>
        <Descriptions.Item label="Supplier">
          {po.supplier} · {po.supplier_nama} {!po.supplier_aktif && <Tag>Inactive</Tag>}
        </Descriptions.Item>
        <Descriptions.Item label="Termin">{po.termin_hari} hari</Descriptions.Item>
        <Descriptions.Item label="Tanggal">{po.tanggal}</Descriptions.Item>
        <Descriptions.Item label="Dibuat">
          {po.dibuat.slice(0, 16).replace('T', ' ')} · {po.user}
        </Descriptions.Item>
        <Descriptions.Item label="DPP (Ordered)">{formatMoney(po.dpp)}</Descriptions.Item>
        <Descriptions.Item label="PPN (Ordered)">{formatMoney(po.ppn)}</Descriptions.Item>
        {po.saran && po.saran.length > 0 && (
          <Descriptions.Item label="From Saran" span={2}>
            {po.saran.length} <Link to="/saran-purchase-order">Saran Purchase Order</Link> (Dalam Proses on this PO until it is
            received, then Fulfilled; cancelling it before then puts them back to Pending)
          </Descriptions.Item>
        )}
      </Descriptions>

      {mode === 'receive' && <ReceiveForm po={po} onCancel={() => setMode('view')} onDone={(data) => done(data, 'Received.')} />}
      {mode === 'correct' && (
        <CorrectionForm po={po} onCancel={() => setMode('view')} onDone={(data) => done(data, 'Correction posted.')} />
      )}

      <Typography.Title level={5}>Ordered Lines</Typography.Title>
      <Table
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={po.lines ?? []}
        columns={[
          { title: 'Barang', render: (_: unknown, line: PoLine) => `${line.barang} · ${line.nama}` },
          { title: 'Qty', dataIndex: 'qty', align: 'right' as const },
          { title: 'Satuan', dataIndex: 'satuan' },
          { title: 'DPP', dataIndex: 'dpp', align: 'right' as const, render: formatMoney },
          { title: 'PPN', dataIndex: 'ppn', align: 'right' as const, render: formatMoney },
        ]}
      />

      {po.penerimaan && (
        <>
          <Typography.Title level={5} style={{ marginTop: 24 }}>
            Receipt
          </Typography.Title>
          <Descriptions size="small" bordered column={{ xs: 1, md: 2 }} style={{ marginBottom: 12 }}>
            <Descriptions.Item label="Penerimaan">
              {po.penerimaan.id} · {po.penerimaan.tanggal} · {po.penerimaan.user}
            </Descriptions.Item>
            <Descriptions.Item label="Gudang">{po.penerimaan.gudang}</Descriptions.Item>
            <Descriptions.Item label="DPP / PPN At Receipt">
              {formatMoney(po.penerimaan.dpp_final)} / {formatMoney(po.penerimaan.ppn_final)}
            </Descriptions.Item>
            <Descriptions.Item label="DPP / PPN Now">
              <strong>
                {formatMoney(po.penerimaan.dpp_now)} / {formatMoney(po.penerimaan.ppn_now)}
              </strong>
            </Descriptions.Item>
          </Descriptions>
          <Table
            size="small"
            rowKey="barang"
            pagination={false}
            dataSource={po.receipt ?? []}
            columns={[
              { title: 'Barang', render: (_: unknown, row: ReceiptRow) => `${row.barang} · ${row.nama}` },
              { title: 'PO Qty', dataIndex: 'po_qty', align: 'right' as const },
              { title: 'PB Qty', dataIndex: 'pb_qty', align: 'right' as const },
              { title: 'Qty Now', dataIndex: 'qty_now', align: 'right' as const, render: (value: number) => <strong>{value}</strong> },
              { title: 'DPP Now', dataIndex: 'dpp_now', align: 'right' as const, render: formatMoney },
              { title: 'PPN Now', dataIndex: 'ppn_now', align: 'right' as const, render: formatMoney },
            ]}
          />
          <Typography.Title level={5} style={{ marginTop: 24 }}>
            Corrections
          </Typography.Title>
          {po.edits?.length ? (
            <Table
              size="small"
              rowKey="id"
              pagination={false}
              dataSource={po.edits}
              scroll={{ x: 'max-content' }}
              expandable={{
                expandedRowRender: (edit) => (
                  <Table
                    size="small"
                    rowKey="barang"
                    pagination={false}
                    dataSource={edit.lines}
                    columns={[
                      { title: 'Barang', dataIndex: 'barang' },
                      { title: 'Qty Delta', dataIndex: 'qty_delta', align: 'right' as const },
                      { title: 'DPP Terbaru', dataIndex: 'dpp_terbaru', align: 'right' as const, render: formatMoney },
                      { title: 'PPN Terbaru', dataIndex: 'ppn_terbaru', align: 'right' as const, render: formatMoney },
                    ]}
                  />
                ),
              }}
              columns={[
                { title: 'Id', dataIndex: 'id' },
                { title: 'Tanggal Edit', dataIndex: 'tanggal_edit' },
                { title: 'Posted', dataIndex: 'tanggal_dokumen' },
                {
                  title: 'Keterangan',
                  dataIndex: 'keterangan',
                  render: (value: string) => KETERANGAN.find((item) => item.value === value)?.label ?? value,
                },
                { title: 'DPP Change', dataIndex: 'dpp_selisih', align: 'right' as const, render: formatMoney },
                { title: 'PPN Change', dataIndex: 'ppn_selisih', align: 'right' as const, render: formatMoney },
                { title: 'User', dataIndex: 'user' },
              ]}
            />
          ) : (
            <Typography.Text type="secondary">No corrections.</Typography.Text>
          )}
        </>
      )}
      <div style={{ marginTop: 16 }}>
        <Link to="/putaway">Putaway To Rak →</Link>
      </div>
    </div>
  )
}

// Receive ----------------------------------------------------------------------------

interface ReceiveLine {
  line: PoLine
  qty: string
  dpp: string
  ppn: string
  touched: boolean
}

function suggestReceive(line: PoLine, qtyText: string) {
  const qty = Number(qtyText)
  if (!Number.isInteger(qty) || qty < 1) {
    return { dpp: line.dpp, ppn: line.ppn }
  }
  return { dpp: scaleMoney(line.dpp, qty, line.qty), ppn: scaleMoney(line.ppn, qty, line.qty) }
}

function ReceiveForm({ po, onCancel, onDone }: { po: PurchaseOrder; onCancel: () => void; onDone: (po: PurchaseOrder) => void }) {
  const [gudang, setGudang] = useState<Gudang | null>(null)
  const [rows, setRows] = useState<ReceiveLine[]>(
    (po.lines ?? []).map((line) => ({ line, qty: String(line.qty), dpp: line.dpp, ppn: line.ppn, touched: false })),
  )
  const [scan, setScan] = useState('')
  const [errors, setErrors] = useState<RowError[]>([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getGudang()
      .then(setGudang)
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [])

  const setRow = (index: number, changes: Partial<ReceiveLine>) =>
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...changes } : row)))

  const onScan = (code: string) => {
    const text = code.trim()
    setScan('')
    if (!text) {
      return
    }
    const byId = (po.lines ?? []).find((item) => item.barang === text)
    const byBarcode = (po.lines ?? []).filter((item) => item.barcode === text)
    if (!byId && byBarcode.length > 1) {
      // A shared barcode (see Barcode ganda): never guess which line was scanned.
      setErrors([{
        row: null, field: null, child: null, index: null,
        message: `Barcode ${text} belongs to ${byBarcode.map((item) => item.barang).join(', ')}. Type the barang id instead.`,
      }])
      return
    }
    const line = byId ?? byBarcode[0]
    if (!line) {
      setErrors([{ row: null, field: null, child: null, index: null, message: `Barcode ${text} is not on this purchase order.` }])
      return
    }
    setErrors([])
    if (!rows.some((row) => row.line.barang === line.barang)) {
      setRows((current) => [...current, { line, qty: String(line.qty), dpp: line.dpp, ppn: line.ppn, touched: false }])
    }
    window.setTimeout(() => document.getElementById(`receive-qty-${line.barang}`)?.focus(), 0)
  }

  const save = async () => {
    setSaving(true)
    setErrors([])
    try {
      onDone(
        await receivePurchaseOrder(po.id, {
          lines: rows.map((row) => ({ barang: row.line.barang, qty: row.qty, dpp: row.dpp, ppn: row.ppn })),
        }),
      )
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card title="Receive (Penerimaan Barang)" size="small" style={{ marginBottom: 24 }}>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        title="Save when the whole shipment is accepted. The order is then received, even if a qty is short. Later fixes are corrections."
      />
      {gudang && !gudang.ready && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          title={`Gudang ${gudang.id} is not registered or not active. Receiving is blocked until it is.`}
        />
      )}
      <Space wrap style={{ marginBottom: 12 }}>
        <span>
          Into gudang <strong>{gudang ? `${gudang.id}${gudang.nama ? ` · ${gudang.nama}` : ''}` : '…'}</strong>
        </span>
        <Input
          placeholder="Scan barcode"
          value={scan}
          onChange={(event) => setScan(event.target.value)}
          onPressEnter={() => onScan(scan)}
          style={{ width: 200 }}
        />
      </Space>
      <Table
        size="small"
        rowKey={(row) => row.line.barang}
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: 'Barang', render: (_: unknown, row: ReceiveLine) => `${row.line.barang} · ${row.line.nama}` },
          { title: 'PO Qty', render: (_: unknown, row: ReceiveLine) => row.line.qty, align: 'right' as const },
          {
            title: 'Received Qty',
            render: (_: unknown, row: ReceiveLine, index: number) => (
              <Input
                id={`receive-qty-${row.line.barang}`}
                size="small"
                style={{ width: 90 }}
                value={row.qty}
                status={lineError(errors, index, 'qty') ? 'error' : undefined}
                onChange={(event) => {
                  const qty = event.target.value
                  setRow(index, row.touched ? { qty } : { qty, ...suggestReceive(row.line, qty) })
                }}
              />
            ),
          },
          ...(['dpp', 'ppn'] as const).map((field) => ({
            title: field.toUpperCase(),
            render: (_: unknown, row: ReceiveLine, index: number) => (
              <Input
                size="small"
                style={{ width: 140 }}
                value={row[field]}
                status={lineError(errors, index, field) ? 'error' : undefined}
                onChange={(event) => setRow(index, { [field]: event.target.value, touched: true })}
              />
            ),
          })),
          {
            title: '',
            render: (_: unknown, row: ReceiveLine, index: number) => (
              <Space size={4}>
                {row.touched && (
                  <Button size="small" type="link" onClick={() => setRow(index, { touched: false, ...suggestReceive(row.line, row.qty) })}>
                    Use Suggestion
                  </Button>
                )}
                <Button size="small" type="text" onClick={() => setRows((current) => current.filter((_, i) => i !== index))}>
                  ✕
                </Button>
              </Space>
            ),
          },
        ]}
        summary={() => (
          <Table.Summary.Row>
            <Table.Summary.Cell index={0} colSpan={3}>
              Total
            </Table.Summary.Cell>
            <Table.Summary.Cell index={3}>{formatMoney(sumMoney(rows.map((row) => row.dpp)))}</Table.Summary.Cell>
            <Table.Summary.Cell index={4}>{formatMoney(sumMoney(rows.map((row) => row.ppn)))}</Table.Summary.Cell>
            <Table.Summary.Cell index={5} />
          </Table.Summary.Row>
        )}
      />
      <Errors errors={errors} />
      <div className="toolbar" style={{ marginTop: 12 }}>
        <Button type="primary" loading={saving} disabled={!rows.length || !gudang?.ready} onClick={() => void save()}>
          Save Receipt
        </Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </Card>
  )
}

// Correction -------------------------------------------------------------------------

interface CorrectionLine {
  barang: string
  nama: string
  price: string // last buy price, for a barang new to this receipt
  current: ReceiptRow | null
  delta: string
  dpp: string
  ppn: string
  touched: boolean
}

function suggestCorrection(row: CorrectionLine, deltaText: string) {
  const delta = Number(deltaText || '0')
  if (!Number.isInteger(delta)) {
    return { dpp: row.dpp, ppn: row.ppn }
  }
  if (!row.current) {
    return { dpp: times(row.price, delta), ppn: '0.00' }
  }
  const after = row.current.qty_now + delta
  if (after <= 0) {
    return { dpp: '0.00', ppn: '0.00' }
  }
  return {
    dpp: scaleMoney(row.current.dpp_now, after, row.current.qty_now),
    ppn: scaleMoney(row.current.ppn_now, after, row.current.qty_now),
  }
}

function CorrectionForm({ po, onCancel, onDone }: { po: PurchaseOrder; onCancel: () => void; onDone: (po: PurchaseOrder) => void }) {
  const receipt = po.receipt ?? []
  const minDate = po.penerimaan?.tanggal ?? ''
  const [keterangan, setKeterangan] = useState<string>()
  const [tanggal, setTanggal] = useState(localToday())
  const [rows, setRows] = useState<CorrectionLine[]>([])
  const [errors, setErrors] = useState<RowError[]>([])
  const [saving, setSaving] = useState(false)
  const rusak = keterangan === 'BARANG_RUSAK'

  const setRow = (index: number, changes: Partial<CorrectionLine>) =>
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...changes } : row)))

  const addReceiptRow = (barang: string) => {
    const current = receipt.find((row) => row.barang === barang)
    if (!current || rows.some((row) => row.barang === barang)) {
      return
    }
    setRows((list) => [
      ...list,
      { barang, nama: current.nama, price: '', current, delta: '0', dpp: current.dpp_now, ppn: current.ppn_now, touched: false },
    ])
  }

  const addNew = (barang: BarangOption) => {
    if (receipt.some((row) => row.barang === barang.id)) {
      addReceiptRow(barang.id)
      return
    }
    if (rows.some((row) => row.barang === barang.id)) {
      return
    }
    setRows((list) => [
      ...list,
      {
        barang: barang.id,
        nama: barang.nama,
        price: barang.last_price,
        current: null,
        delta: '1',
        dpp: times(barang.last_price, 1),
        ppn: '0.00',
        touched: false,
      },
    ])
  }

  const save = async () => {
    setSaving(true)
    setErrors([])
    try {
      onDone(
        await correctPurchaseOrder(po.id, {
          keterangan,
          tanggal_edit: tanggal,
          lines: rows.map((row) => ({ barang: row.barang, qty_delta: row.delta, dpp_terbaru: row.dpp, ppn_terbaru: row.ppn })),
        }),
      )
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card title="New Correction (Penerimaan Barang Edit)" size="small" style={{ marginBottom: 24 }}>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        title={
          <>
            A correction can be posted any time after the receipt, also weeks later. DPP and PPN here replace that barang&apos;s
            amounts on the receipt; leave qty delta at 0 for a price-only fix. A negative qty is taken from gudang{' '}
            {po.penerimaan?.gudang} first, then from the rak if the units were already put away.
          </>
        }
      />
      <Space wrap style={{ marginBottom: 12 }}>
        <Select
          placeholder="Keterangan"
          value={keterangan}
          style={{ width: 180 }}
          options={KETERANGAN}
          status={errors.some((error) => error.field === 'keterangan') ? 'error' : undefined}
          onChange={setKeterangan}
        />
        <span>Tanggal Edit</span>
        <Input
          type="date"
          value={tanggal}
          min={minDate}
          max={localToday()}
          style={{ width: 170 }}
          status={errors.some((error) => error.field === 'tanggal_edit') ? 'error' : undefined}
          onChange={(event) => setTanggal(event.target.value)}
        />
      </Space>
      <div className="toolbar" style={{ marginBottom: 8 }}>
        <Select
          placeholder="Add barang on this receipt"
          value={null}
          style={{ minWidth: 300 }}
          options={receipt.map((row) => ({
            value: row.barang,
            label: `${row.barang} · ${row.nama} (Now ${row.qty_now})`,
            disabled: rows.some((item) => item.barang === row.barang),
          }))}
          onChange={(value: string) => addReceiptRow(value)}
        />
        {!rusak && (
          <BarangPicker
            supplier={po.supplier}
            onPick={addNew}
            exclude={rows.map((row) => row.barang)}
            placeholder="Salah kirim: add a barang not on the receipt"
          />
        )}
      </div>
      <Table
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        columns={[
          {
            title: 'Barang',
            render: (_: unknown, row: CorrectionLine) => (
              <span>
                {row.barang} · {row.nama} {!row.current && <Tag color="gold">New To Receipt</Tag>}
              </span>
            ),
          },
          { title: 'Qty Now', align: 'right' as const, render: (_: unknown, row: CorrectionLine) => row.current?.qty_now ?? 0 },
          {
            title: 'Qty Delta',
            render: (_: unknown, row: CorrectionLine, index: number) => (
              <Input
                size="small"
                style={{ width: 90 }}
                value={row.delta}
                status={lineError(errors, index, 'qty_delta') ? 'error' : undefined}
                onChange={(event) => {
                  const delta = event.target.value
                  setRow(index, row.touched ? { delta } : { delta, ...suggestCorrection(row, delta) })
                }}
              />
            ),
          },
          {
            title: 'Qty After',
            align: 'right' as const,
            render: (_: unknown, row: CorrectionLine) => {
              const after = (row.current?.qty_now ?? 0) + (Number(row.delta) || 0)
              return <span style={{ color: after < 0 ? 'red' : undefined }}>{after}</span>
            },
          },
          ...(
            [
              ['dpp', 'dpp_terbaru', 'DPP terbaru'],
              ['ppn', 'ppn_terbaru', 'PPN terbaru'],
            ] as const
          ).map(([field, errorField, title]) => ({
            title,
            render: (_: unknown, row: CorrectionLine, index: number) => (
              <Input
                size="small"
                style={{ width: 140 }}
                value={row[field]}
                status={lineError(errors, index, errorField) ? 'error' : undefined}
                onChange={(event) => setRow(index, { [field]: event.target.value, touched: true })}
              />
            ),
          })),
          {
            title: '',
            render: (_: unknown, row: CorrectionLine, index: number) => (
              <Space size={4}>
                {row.touched && (
                  <Button size="small" type="link" onClick={() => setRow(index, { touched: false, ...suggestCorrection(row, row.delta) })}>
                    Use Suggestion
                  </Button>
                )}
                <Button size="small" type="text" onClick={() => setRows((current) => current.filter((_, i) => i !== index))}>
                  ✕
                </Button>
              </Space>
            ),
          },
        ]}
      />
      <Errors errors={errors} />
      <div className="toolbar" style={{ marginTop: 12 }}>
        <Button type="primary" loading={saving} disabled={!rows.length || !keterangan} onClick={() => void save()}>
          Post Correction
        </Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </Card>
  )
}
