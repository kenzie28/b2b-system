import { useCallback, useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Card, Descriptions, Input, Select, Space, Table, Tag, Typography } from 'antd'
import { Link, useLocation, useParams } from 'react-router-dom'
import { listMasters } from '../masters/api.ts'
import type { MasterRecord, RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import DeliveryEditCard from './DeliveryEditCard.tsx'
import { FileButton } from './LineGrid.tsx'
import { titleCase } from '../titleCase.ts'
import { STATE_COLORS, STATE_LABELS, downloadCsv, errorsOf, getWorkOrder, gridCsv, woGet, woPost } from './api.ts'
import type { Claim, WorkOrder } from './api.ts'

type Rows = Record<string, unknown>[]

function Errors({ errors }: { errors: RowError[] }) {
  if (!errors.length) {
    return null
  }
  return (
    <Alert
      type="error"
      showIcon
      style={{ margin: '8px 0' }}
      title={
        <ul className="error-list">
          {errors.map((error, index) => (
            <li key={index}>{formatError(error)}</li>
          ))}
        </ul>
      }
    />
  )
}

function CsvButton({ grid, onRows, onErrors }: { grid: string; onRows: (rows: Record<string, string>[]) => void; onErrors: (e: RowError[]) => void }) {
  return (
    <FileButton
      label="Fill From CSV"
      onFile={async (file) => {
        try {
          const result = await gridCsv(grid, file)
          onErrors(result.errors)
          if (!result.errors.length) {
            onRows(result.rows)
          }
        } catch (error: unknown) {
          onErrors(errorsOf(error))
        }
      }}
    />
  )
}

function claimLokasi(claim: Claim) {
  return claim.gudang ? `${claim.lokasi} (${claim.gudang})` : claim.lokasi
}

export default function WorkOrderPage() {
  const { id = '' } = useParams()
  const { message } = AntApp.useApp()
  const [wo, setWo] = useState<WorkOrder | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  // Cancel
  const [cancelQty, setCancelQty] = useState<Record<string, string>>({})
  const [cancelPreview, setCancelPreview] = useState<Rows | null>(null)
  // Checkout
  const [packingOptions, setPackingOptions] = useState<MasterRecord[]>([])
  const [packing, setPacking] = useState<string | undefined>()
  const [packQty, setPackQty] = useState<Record<string, string>>({})
  const [checkoutPreview, setCheckoutPreview] = useState<Rows | null>(null)
  // Load
  const [loadPreview, setLoadPreview] = useState<{ lines: Rows; logs: Rows } | null>(null)
  // Agreement
  const [diterima, setDiterima] = useState<Record<string, string>>({})
  const [alasan, setAlasan] = useState<string | undefined>()
  const [tanggal, setTanggal] = useState('')
  const [agreement, setAgreement] = useState<{ rows: Rows; moves: Rows; delivery_edit: boolean; penalty: Record<string, unknown>; can_post: boolean } | null>(null)

  const reload = useCallback(() => {
    getWorkOrder(id)
      .then((data) => {
        setWo(data)
        setErrors([])
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  useEffect(reload, [reload])
  const location = useLocation()
  useEffect(() => {
    if (wo?.can_delivery_edit && location.hash === '#delivery-edit') {
      document.getElementById('delivery-edit')?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [wo, location.hash])
  useEffect(() => {
    listMasters('lokasi-stock', { tipe: 'DELIVERY', aktif: '1', pageSize: 100 })
      .then((data) => setPackingOptions(data.results.filter((row) => !['DLV01', 'OUT01'].includes(String(row.id)))))
      .catch(() => undefined)
  }, [])

  const call = async <T,>(fn: () => Promise<T>, done?: (result: T) => void) => {
    setBusy(true)
    setErrors([])
    try {
      const result = await fn()
      done?.(result)
      return result
    } catch (error: unknown) {
      setErrors(errorsOf(error))
      return null
    } finally {
      setBusy(false)
    }
  }

  if (!wo) {
    return <div className="page-card"><Errors errors={errors} /></div>
  }

  const openClaims = wo.claims.filter((claim) => claim.qty_sisa > 0)
  const loadedLines = wo.lines.filter((line) => line.qty_ketemu > 0)
  const cancelEntries = Object.fromEntries(Object.entries(cancelQty).filter(([, value]) => value.trim() !== ''))
  const packEntries = packQty
  const agreementEntries = diterima

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>
          {wo.id} <Tag color={STATE_COLORS[wo.state]}>{STATE_LABELS[wo.state]}</Tag>
        </Typography.Title>
        <div className="toolbar">
          {wo.can_print && (
            <Link to={`/work-orders/${wo.id}/print`} target="_blank">
              <Button>Print Surat Jalan</Button>
            </Link>
          )}
          {wo.has_faktur && (
            <Button onClick={() => void downloadCsv(`/api/sales/work-orders/${wo.id}/faktur/`, `faktur-${wo.order}.csv`)}>
              Download Faktur
            </Button>
          )}
        </div>
      </div>
      <Errors errors={errors} />
      <Descriptions size="small" bordered column={2}>
        <Descriptions.Item label="Order">
          <Link to={`/orders/${wo.order}`}>{wo.order}</Link> ({wo.type})
        </Descriptions.Item>
        <Descriptions.Item label="Tanggal">{wo.tanggal}</Descriptions.Item>
        <Descriptions.Item label="User">{wo.user}</Descriptions.Item>
        <Descriptions.Item label="Delivery Edits">
          {wo.delivery_edits.length
            ? wo.delivery_edits.map((de) => `${de.id} (${de.tanggal}, ${titleCase(de.alasan.toLowerCase())})`).join('; ')
            : '—'}
        </Descriptions.Item>
      </Descriptions>

      <Typography.Title level={5} style={{ marginTop: 16 }}>Lines</Typography.Title>
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={wo.lines}
        columns={[
          { title: 'Barang', dataIndex: 'barang' },
          { title: 'Nama', dataIndex: 'nama' },
          { title: 'Qty Diminta', dataIndex: 'qty_diminta' },
          { title: 'Qty Ketemu', dataIndex: 'qty_ketemu' },
          { title: 'Hilang', dataIndex: 'qty_hilang' },
          ...(wo.handed_off ? [{ title: 'Qty Terkirim', dataIndex: 'qty_terkirim' }] : []),
        ]}
      />
      <Typography.Title level={5} style={{ marginTop: 16 }}>Claims (SR)</Typography.Title>
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={wo.claims}
        columns={[
          { title: 'SR', dataIndex: 'id' },
          { title: 'Barang', render: (_: unknown, claim: Claim) => `${claim.barang} · ${claim.nama}` },
          { title: 'Lokasi', render: (_: unknown, claim: Claim) => claimLokasi(claim) },
          { title: 'Qty', dataIndex: 'qty' },
          { title: 'Qty Sisa', dataIndex: 'qty_sisa' },
        ]}
      />

      {wo.can_cancel && openClaims.length > 0 && (
        <Card size="small" title="Cancel A Claim" style={{ marginTop: 16 }}>
          <Table
            size="small"
            rowKey="id"
            pagination={false}
            dataSource={openClaims}
            columns={[
              { title: 'SR', dataIndex: 'id' },
              { title: 'Barang', render: (_: unknown, claim: Claim) => `${claim.barang} · ${claim.nama}` },
              { title: 'Lokasi', render: (_: unknown, claim: Claim) => claimLokasi(claim) },
              { title: 'Qty Sisa', dataIndex: 'qty_sisa' },
              {
                title: 'Batal Qty',
                render: (_: unknown, claim: Claim) => (
                  <Input
                    size="small"
                    style={{ width: 90 }}
                    value={cancelQty[claim.id] ?? ''}
                    onChange={(event) => setCancelQty({ ...cancelQty, [claim.id]: event.target.value })}
                  />
                ),
              },
            ]}
          />
          {cancelPreview && (
            <Alert
              style={{ marginTop: 8 }}
              type="info"
              title={`Will write ${cancelPreview.length} BR: ${cancelPreview.map((row) => `${row.id} −${row.batal}`).join(', ')}`}
            />
          )}
          <Space style={{ marginTop: 8 }}>
            <Button onClick={() => void call(() => woPost<{ rows: Rows }>(wo.id, 'cancel/preview', { entries: cancelEntries }), (r) => setCancelPreview(r.rows))}>
              Review
            </Button>
            <Button
              type="primary"
              danger
              loading={busy}
              disabled={!cancelPreview}
              onClick={() =>
                void call(
                  () => woPost<{ work_orders_created: string[] }>(wo.id, 'cancel', { entries: cancelEntries }),
                  (r) => {
                    message.success(
                      `Cancel posted.${r.work_orders_created.length ? ` Waiting orders reserved: ${r.work_orders_created.join(', ')}` : ''}`,
                    )
                    setCancelQty({})
                    setCancelPreview(null)
                    reload()
                  },
                )
              }
            >
              Post Cancel
            </Button>
          </Space>
        </Card>
      )}

      {wo.can_checkout && (
        <Card size="small" title="Checkout" style={{ marginTop: 16 }}>
          <Space style={{ marginBottom: 8 }} wrap>
            <span>Packing Lokasi</span>
            <Select
              style={{ width: 220 }}
              value={packing}
              onChange={setPacking}
              options={packingOptions.map((row) => ({ value: String(row.id), label: `${row.id} · ${row.nama}` }))}
            />
            <CsvButton
              grid="checkout"
              onErrors={setErrors}
              onRows={(rows) => setPackQty(Object.fromEntries(rows.map((row) => [row.id, row.qty])))}
            />
          </Space>
          <Table
            size="small"
            rowKey="id"
            pagination={false}
            dataSource={checkoutPreview ?? (openClaims as unknown as Rows)}
            columns={[
              { title: 'SR', dataIndex: 'id' },
              { title: 'Barang', render: (_: unknown, claim: Record<string, unknown>) => `${claim.barang} · ${claim.nama}` },
              { title: 'Lokasi', render: (_: unknown, claim: Record<string, unknown>) => claimLokasi(claim as unknown as Claim) },
              { title: 'Qty Sisa', dataIndex: 'qty_sisa' },
              {
                title: 'Qty Packed',
                render: (_: unknown, claim: Record<string, unknown>) => (
                  <Input
                    size="small"
                    style={{ width: 90 }}
                    value={packQty[String(claim.id)] ?? ''}
                    onChange={(event) => {
                      setPackQty({ ...packQty, [String(claim.id)]: event.target.value })
                      setCheckoutPreview(null)
                    }}
                  />
                ),
              },
              { title: 'Missing', dataIndex: 'missing', render: (value: number | null) => (value ? <Tag color="red">{value}</Tag> : value ?? '') },
              {
                title: 'Latest Opname',
                render: (_: unknown, row: Record<string, unknown>) => {
                  const opname = row.latest_opname as Record<string, unknown> | null | undefined
                  if (opname === undefined) {
                    return ''
                  }
                  if (!opname) {
                    return 'none'
                  }
                  const short = Number(row.missing ?? 0) > 0
                  return (
                    <span className={short ? 'text-danger' : undefined}>
                      {String(opname.user)} · {String(opname.tanggal)} · komputer {String(opname.qty_komputer)} / fisik {String(opname.qty_fisik)}
                      {short ? ' — count not fully realized' : ''}
                    </span>
                  )
                },
              },
            ]}
          />
          <Space style={{ marginTop: 8 }}>
            <Button
              onClick={() =>
                void call(
                  () => woPost<{ rows: Rows; errors: RowError[] }>(wo.id, 'checkout/preview', { lokasi: packing, entries: packEntries }),
                  (r) => {
                    setCheckoutPreview(r.rows)
                    setErrors(r.errors)
                  },
                )
              }
            >
              Review
            </Button>
            <Button
              type="primary"
              loading={busy}
              disabled={!checkoutPreview || errors.length > 0}
              onClick={() =>
                void call(() => woPost(wo.id, 'checkout', { lokasi: packing, entries: packEntries }), () => {
                  message.success('Checkout posted.')
                  setCheckoutPreview(null)
                  reload()
                })
              }
            >
              Post Checkout
            </Button>
          </Space>
        </Card>
      )}

      {wo.can_load && (
        <Card size="small" title="Load" style={{ marginTop: 16 }}>
          {loadPreview ? (
            <>
              <Table
                size="small"
                rowKey="__key"
                pagination={false}
                dataSource={loadPreview.logs.map((row, index) => ({ ...row, __key: String(index) }))}
                columns={['barang', 'dari', 'ke', 'qty'].map((name) => ({ title: titleCase(name), dataIndex: name }))}
              />
              <Button
                type="primary"
                style={{ marginTop: 8 }}
                loading={busy}
                onClick={() =>
                  void call(() => woPost(wo.id, 'load'), () => {
                    message.success('Load posted.')
                    setLoadPreview(null)
                    reload()
                  })
                }
              >
                Confirm the qty on the print and post load
              </Button>
            </>
          ) : (
            <Button onClick={() => void call(() => woGet<{ lines: Rows; logs: Rows }>(wo.id, 'load'), setLoadPreview)}>Review Load</Button>
          )}
        </Card>
      )}

      {wo.can_agree && (
        <Card size="small" title="Agreement" style={{ marginTop: 16 }}>
          <Space style={{ marginBottom: 8 }} wrap>
            <CsvButton
              grid="agreement"
              onErrors={setErrors}
              onRows={(rows) => setDiterima(Object.fromEntries(rows.map((row) => [row.barang, row.qty_diterima])))}
            />
            <span>Alasan (When A Qty Differs)</span>
            <Select
              allowClear
              style={{ width: 180 }}
              value={alasan}
              onChange={setAlasan}
              options={['SALAH_KIRIM', 'BARANG_RUSAK'].map((value) => ({ value, label: value }))}
            />
            <span>Tanggal</span>
            <Input type="date" style={{ width: 160 }} value={tanggal} onChange={(event) => setTanggal(event.target.value)} />
          </Space>
          <Table
            size="small"
            rowKey="barang"
            pagination={false}
            dataSource={loadedLines}
            columns={[
              { title: 'Barang', dataIndex: 'barang' },
              { title: 'Nama', dataIndex: 'nama' },
              { title: 'Qty Dikirim', dataIndex: 'qty_ketemu' },
              {
                title: 'Qty Diterima',
                render: (_: unknown, line: { barang: string }) => (
                  <Input
                    size="small"
                    style={{ width: 90 }}
                    value={diterima[line.barang] ?? ''}
                    onChange={(event) => {
                      setDiterima({ ...diterima, [line.barang]: event.target.value })
                      setAgreement(null)
                    }}
                  />
                ),
              },
            ]}
          />
          {agreement && (
            <>
              <Typography.Paragraph style={{ marginTop: 8 }}>
                {agreement.delivery_edit ? 'A delivery edit will be created.' : 'No delivery edit: every qty matches.'}
              </Typography.Paragraph>
              <Table
                size="small"
                rowKey="__key"
                pagination={false}
                dataSource={agreement.moves.map((row, index) => ({ ...row, __key: String(index) }))}
                columns={['kind', 'barang', 'dari', 'ke', 'qty'].map((name) => ({ title: titleCase(name), dataIndex: name }))}
              />
              {agreement.delivery_edit && (
                <Alert
                  style={{ marginTop: 8 }}
                  type="warning"
                  title={`Mismatch: work order by ${String(agreement.penalty.work_order)}; load by ${(agreement.penalty.load as string[]).join(', ') || '—'}; short packs: ${
                    (agreement.penalty.short_pack as Record<string, string>[])
                      .map((row) => `${row.barang} (BR ${row.batal_reservasi_user}, opname ${row.stock_opname_user ?? '—'})`)
                      .join(', ') || 'none'
                  }`}
                />
              )}
            </>
          )}
          <Space style={{ marginTop: 8 }}>
            <Button
              onClick={() =>
                void call(
                  () =>
                    woPost<{ rows: Rows; moves: Rows; delivery_edit: boolean; penalty: Record<string, unknown>; can_post: boolean; errors: RowError[] }>(
                      wo.id,
                      'agreement/preview',
                      { entries: agreementEntries, alasan, tanggal },
                    ),
                  (r) => {
                    setAgreement(r)
                    setErrors(r.errors)
                  },
                )
              }
            >
              Review
            </Button>
            <Button
              type="primary"
              loading={busy}
              disabled={!agreement?.can_post}
              onClick={() =>
                void call(
                  () => woPost<{ faktur: boolean }>(wo.id, 'agreement', { entries: agreementEntries, alasan, tanggal }),
                  async (r) => {
                    message.success('Agreement posted.')
                    setAgreement(null)
                    if (r.faktur) {
                      await downloadCsv(`/api/sales/work-orders/${wo.id}/faktur/`, `faktur-${wo.order}.csv`)
                    }
                    reload()
                  },
                )
              }
            >
              Post Agreement
            </Button>
          </Space>
        </Card>
      )}
      {wo.can_delivery_edit && <DeliveryEditCard wo={wo} onErrors={setErrors} onDone={reload} />}
    </div>
  )
}
