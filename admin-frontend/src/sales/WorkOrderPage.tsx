import { useCallback, useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Card, Descriptions, Input, Select, Space, Table, Tag, Typography } from 'antd'
import { Link, useLocation, useParams } from 'react-router-dom'
import { downloadCsv } from '../api/client.ts'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { ErrorAlert } from '../components/Errors.tsx'
import { titleCase } from '../titleCase.ts'
import DeliveryEditCard from './DeliveryEditCard.tsx'
import { FileButton } from './LineGrid.tsx'
import { STATE_COLORS, STATE_LABELS, getWorkOrder, gridCsv, woGet, woPost } from './api.ts'
import type { Claim, WorkOrder } from './api.ts'

type Rows = Record<string, unknown>[]

function Errors({ errors }: { errors: RowError[] }) {
  return <ErrorAlert errors={errors} style={{ margin: '8px 0' }} />
}

function formatTime(iso: string) {
  return new Date(iso).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' })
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

export default function WorkOrderPage() {
  const { id = '' } = useParams()
  const { message } = AntApp.useApp()
  const [wo, setWo] = useState<WorkOrder | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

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

  const loadedLines = wo.lines.filter((line) => line.qty_ketemu > 0)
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
              <Button>Print Surat Jalan {wo.surat_jalan}</Button>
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
        <Descriptions.Item label="Picker">
          {wo.picker ? `${wo.picker}${wo.picker_nama ? ` · ${wo.picker_nama}` : ''}` : '—'}
        </Descriptions.Item>
        <Descriptions.Item label="Diterima">{wo.diterima ? formatTime(wo.diterima) : '—'}</Descriptions.Item>
        <Descriptions.Item label="Picker Selesai">
          {wo.selesai ? `${formatTime(wo.selesai)}${wo.packing ? ` · ${wo.packing}` : ''}` : '—'}
        </Descriptions.Item>
        <Descriptions.Item label="Checker">
          {wo.checker ? `${wo.checker}${wo.checker_nama ? ` · ${wo.checker_nama}` : ''}` : '—'}
        </Descriptions.Item>
        <Descriptions.Item label="Checker Selesai">{wo.checker_selesai ? formatTime(wo.checker_selesai) : '—'}</Descriptions.Item>
        <Descriptions.Item label="Surat Jalan">{wo.surat_jalan ?? '—'}</Descriptions.Item>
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
          { title: 'Qty Order', dataIndex: 'qty_order' },
          { title: 'Qty Picker', dataIndex: 'qty_dipick' },
          { title: 'Qty Checker', dataIndex: 'qty_ketemu' },
          { title: 'Hilang', dataIndex: 'qty_hilang' },
          ...(wo.handed_off ? [{ title: 'Qty Terkirim', dataIndex: 'qty_terkirim' }] : []),
        ]}
      />
      <Typography.Title level={5} style={{ marginTop: 16 }}>Reservasi</Typography.Title>
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={wo.claims}
        columns={[
          { title: 'ID', dataIndex: 'id' },
          { title: 'Barang', render: (_: unknown, claim: Claim) => `${claim.barang} · ${claim.nama}` },
          { title: 'Lokasi', dataIndex: 'lokasi' },
          { title: 'Qty Reservasi', dataIndex: 'qty_reservasi' },
          { title: 'Qty Dipakai', dataIndex: 'qty_dipakai' },
          { title: 'Qty Dibatal', dataIndex: 'qty_dibatal' },
          { title: 'Qty Sisa', dataIndex: 'qty_sisa' },
        ]}
      />

      {wo.state === 'PROSES_GUDANG' && (
        <Alert
          style={{ marginTop: 16 }}
          type="info"
          showIcon
          title={
            wo.picker
              ? `Sedang dikerjakan picker ${wo.picker_nama || wo.picker} di aplikasi gudang.`
              : 'Menunggu picker: diambil lewat Terima Work Order di aplikasi gudang.'
          }
          description="Picker memindahkan barang ke area checker lalu menekan Selesai. Reservasi ditutup saat itu."
        />
      )}
      {wo.state === 'PROSES_CHECKER' && (
        <Alert
          style={{ marginTop: 16 }}
          type="info"
          showIcon
          title={
            wo.checker
              ? `Sedang dicek oleh ${wo.checker_nama || wo.checker} di aplikasi gudang.`
              : 'Menunggu checker: diambil lewat Check Work Order di aplikasi gudang.'
          }
          description="Checker menghitung tanpa melihat qty work order. Hasil hitungan menjadi qty akhir dan Surat Jalan dibuat; setelah itu Surat Jalan bisa dicetak di sini."
        />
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
                columns={['kind', 'barang', 'dari', 'ke', 'qty', 'konsinyasi'].map((name) => ({ title: titleCase(name), dataIndex: name }))}
              />
              {agreement.delivery_edit && (
                <Alert
                  style={{ marginTop: 8 }}
                  type="warning"
                  title={`Mismatch: work order by ${String(agreement.penalty.work_order)}; load by ${(agreement.penalty.load as string[]).join(', ') || '—'}; short packs: ${
                    (agreement.penalty.short_pack as Record<string, string>[])
                      .map((row) => `${row.barang} (picker ${row.picker ?? '—'}, opname ${row.stock_opname_user ?? '—'})`)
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
