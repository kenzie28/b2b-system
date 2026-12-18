import { useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Descriptions, Input, Space, Table, Tag, Typography } from 'antd'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors, lineError } from '../components/Errors.tsx'
import { createPurchaseOrder, getPurchaseOrder, updatePurchaseOrder } from './api.ts'
import type { BarangOption, PurchaseOrder, SaranPrefill } from './api.ts'
import { formatMoney, sumMoney, times } from './money.ts'
import { BarangPicker, SupplierSelect } from './pickers.tsx'

interface Line {
  barang: string
  nama: string
  satuan: string
  aktif: boolean
  price: string
  qty: string
  dpp: string
  ppn: string
}

function today() {
  const now = new Date()
  const offset = now.getTimezoneOffset() * 60000
  return new Date(now.getTime() - offset).toISOString().slice(0, 10)
}

/** Create a purchase order, or edit an open one (/purchase-orders/:id/edit). */
export default function PurchaseFormPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  // Made from Pembelian → Saran Purchase Order: supplier and lines prefilled, saran ids sent on save.
  const location = useLocation()
  const prefill = id ? undefined : (location.state as { saran?: SaranPrefill } | null)?.saran
  const [existing, setExisting] = useState<PurchaseOrder | null>(null)
  const [supplier, setSupplier] = useState(prefill?.supplier ?? '')
  const [tanggal, setTanggal] = useState(today())
  const [lines, setLines] = useState<Line[]>(
    () =>
      prefill?.lines.map((line) => ({
        barang: line.barang,
        nama: line.nama,
        satuan: line.satuan,
        aktif: line.aktif,
        price: line.price,
        qty: String(line.qty),
        dpp: times(line.price, line.qty),
        ppn: '0.00',
      })) ?? [],
  )
  const [errors, setErrors] = useState<RowError[]>([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!id) {
      return
    }
    getPurchaseOrder(id)
      .then((po) => {
        setExisting(po)
        setSupplier(po.supplier)
        setTanggal(po.tanggal)
        setLines(
          (po.lines ?? []).map((line) => ({
            barang: line.barang,
            nama: line.nama,
            satuan: line.satuan,
            aktif: line.aktif,
            price: '',
            qty: String(line.qty),
            dpp: line.dpp,
            ppn: line.ppn,
          })),
        )
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  const setLine = (index: number, changes: Partial<Line>) =>
    setLines((rows) => rows.map((row, i) => (i === index ? { ...row, ...changes } : row)))

  const add = (barang: BarangOption) => {
    if (lines.some((line) => line.barang === barang.id)) {
      return
    }
    setLines((rows) => [
      ...rows,
      {
        barang: barang.id,
        nama: barang.nama,
        satuan: barang.satuan,
        aktif: barang.aktif,
        price: barang.last_price,
        qty: '1',
        dpp: times(barang.last_price, 1),
        ppn: '0.00',
      },
    ])
  }

  const save = async () => {
    setSaving(true)
    setErrors([])
    const payload = lines.map((line) => ({ barang: line.barang, qty: line.qty, dpp: line.dpp, ppn: line.ppn }))
    try {
      const po = existing
        ? await updatePurchaseOrder(existing.id, { tanggal }, payload)
        : await createPurchaseOrder({ supplier, tanggal, ...(prefill ? { saran: prefill.saran } : {}) }, payload)
      message.success(existing ? 'Purchase order saved.' : `Purchase order ${po.id} created.`)
      navigate(`/purchase-orders/${po.id}`)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>{existing ? `Edit ${existing.id}` : 'Create Purchase Order'}</Typography.Title>
      </div>
      {prefill && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          title={`From ${prefill.saran.length} Saran Purchase Order`}
          description={
            <>
              Qty and prices can still be changed. The saran become Dalam Proses when this Purchase Order is saved,
              Fulfilled when it is received, and go back to Pending if it is cancelled first. <Link to="/saran-purchase-order">Back to Saran Purchase Order</Link>
            </>
          }
        />
      )}
      <Descriptions column={1} size="small" bordered style={{ maxWidth: 640, marginBottom: 16 }}>
        <Descriptions.Item label="Supplier">
          {existing
            ? `${existing.supplier} · ${existing.supplier_nama}`
            : prefill
              ? prefill.supplier
              : <SupplierSelect value={supplier} onChange={setSupplier} />}
        </Descriptions.Item>
        <Descriptions.Item label="Tanggal">
          <Input type="date" value={tanggal} onChange={(event) => setTanggal(event.target.value)} style={{ maxWidth: 180 }} />
        </Descriptions.Item>
      </Descriptions>
      <div className="toolbar" style={{ marginBottom: 8 }}>
        <BarangPicker supplier={supplier} onPick={add} exclude={lines.map((line) => line.barang)} />
      </div>
      <Table
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={lines}
        scroll={{ x: 'max-content' }}
        columns={[
          {
            title: 'Barang',
            render: (_: unknown, line: Line) => (
              <span>
                {line.barang} · {line.nama} {!line.aktif && <Tag>Inactive</Tag>}
              </span>
            ),
          },
          {
            title: 'Qty',
            render: (_: unknown, line: Line, index: number) => (
              <div>
                <Space.Compact>
                  <Input
                    size="small"
                    value={line.qty}
                    style={{ width: 80 }}
                    status={lineError(errors, index, 'qty') ? 'error' : undefined}
                    onChange={(event) => {
                      const qty = event.target.value
                      const changes: Partial<Line> = { qty }
                      // A fresh line keeps dpp at last buy price x qty until the operator types over it.
                      if (line.price && line.dpp === times(line.price, Number(line.qty) || 0)) {
                        changes.dpp = times(line.price, Number(qty) || 0)
                      }
                      setLine(index, changes)
                    }}
                  />
                  <Button size="small" disabled>
                    {line.satuan}
                  </Button>
                </Space.Compact>
              </div>
            ),
          },
          ...(['dpp', 'ppn'] as const).map((field) => ({
            title: field.toUpperCase(),
            render: (_: unknown, line: Line, index: number) => (
              <div>
                <Input
                  size="small"
                  value={line[field]}
                  style={{ width: 140 }}
                  status={lineError(errors, index, field) ? 'error' : undefined}
                  onChange={(event) => setLine(index, { [field]: event.target.value })}
                />
              </div>
            ),
          })),
          {
            title: '',
            render: (_: unknown, __: Line, index: number) => (
              <Button size="small" type="text" onClick={() => setLines((rows) => rows.filter((_, i) => i !== index))}>
                ✕
              </Button>
            ),
          },
        ]}
        summary={() => (
          <Table.Summary.Row>
            <Table.Summary.Cell index={0} colSpan={2}>
              Total
            </Table.Summary.Cell>
            <Table.Summary.Cell index={2}>{formatMoney(sumMoney(lines.map((line) => line.dpp)))}</Table.Summary.Cell>
            <Table.Summary.Cell index={3}>{formatMoney(sumMoney(lines.map((line) => line.ppn)))}</Table.Summary.Cell>
            <Table.Summary.Cell index={4} />
          </Table.Summary.Row>
        )}
      />
      <Errors errors={errors} />
      <div className="toolbar" style={{ marginTop: 16 }}>
        <Button type="primary" loading={saving} onClick={() => void save()} disabled={!lines.length}>
          Save
        </Button>
        <Button onClick={() => navigate(existing ? `/purchase-orders/${existing.id}` : '/purchase-orders')}>Cancel</Button>
      </div>
    </div>
  )
}
