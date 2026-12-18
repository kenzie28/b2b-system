// Correct a received purchase order (PE): qty up or down per barang, any time after the receipt.
import { useState } from 'react'
import { Alert, Button, Card, Input, Select, Space, Table, Tag } from 'antd'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors, lineError } from '../components/Errors.tsx'
import { KETERANGAN, correctPurchaseOrder } from './api.ts'
import type { BarangOption, PurchaseOrder, ReceiptRow } from './api.ts'
import { scaleMoney, times } from './money.ts'
import { BarangPicker } from './pickers.tsx'

function localToday() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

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

export default function CorrectionForm({ po, onCancel, onDone }: { po: PurchaseOrder; onCancel: () => void; onDone: (po: PurchaseOrder) => void }) {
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
