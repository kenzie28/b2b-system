// Receive a purchase order (PB): qty, DPP and PPN per line, onto the one gudang.
import { useEffect, useState } from 'react'
import { Alert, Button, Card, Input, Space, Table } from 'antd'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors, lineError } from '../components/Errors.tsx'
import { getGudang, receivePurchaseOrder } from './api.ts'
import type { Gudang, PoLine, PurchaseOrder } from './api.ts'
import { formatMoney, scaleMoney, sumMoney } from './money.ts'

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

export default function ReceiveForm({ po, onCancel, onDone }: { po: PurchaseOrder; onCancel: () => void; onDone: (po: PurchaseOrder) => void }) {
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
