import { useState } from 'react'
import { Alert, App as AntApp, Button, Card, Input, Select, Space, Table, Typography } from 'antd'
import { downloadCsv } from '../api/client.ts'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { titleCase } from '../titleCase.ts'
import { woPost } from './api.ts'
import type { WorkOrder } from './api.ts'

type Preview = {
  /** qty_minimal: what a Sales / Online / Transfer Retur holds; the new qty may not go below it. */
  rows: { barang: string; nama: string; qty_asli: number; qty_final: number; qty_selisih: number; qty_minimal: number }[]
  moves: Record<string, unknown>[]
  destination: string
  back_to: string
  konsinyasi: string | null
  errors: RowError[]
  can_post: boolean
}

const ALASAN = [
  { value: 'SALAH_KIRIM', label: 'Salah Kirim (Returns Go To The Gudang)' },
  { value: 'BARANG_RUSAK', label: 'Barang Rusak (Returns Become A Barang Rusak)' },
]

/** Correct what a closed order delivered. Any number of times; each starts from the current qty. */
export default function DeliveryEditCard({
  wo,
  onErrors,
  onDone,
}: {
  wo: WorkOrder
  onErrors: (errors: RowError[]) => void
  onDone: () => void
}) {
  const { message } = AntApp.useApp()
  const [qty, setQty] = useState<Record<string, string>>({})
  const [alasan, setAlasan] = useState<string | undefined>()
  const [tanggal, setTanggal] = useState('')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [busy, setBusy] = useState(false)

  const delivered = wo.lines.filter((line) => line.qty_terkirim != null)
  const entries = Object.fromEntries(Object.entries(qty).filter(([, value]) => value.trim() !== ''))
  const body = { entries, alasan, tanggal }

  const run = async <T,>(fn: () => Promise<T>, done: (result: T) => void | Promise<void>) => {
    setBusy(true)
    onErrors([])
    try {
      await done(await fn())
    } catch (error: unknown) {
      onErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card id="delivery-edit" size="small" title="Create Delivery Edit" style={{ marginTop: 16 }}>
      <Typography.Paragraph type="secondary">
        Enter the qty the customer has now. Fewer units come back from the customer; more units are taken from
        sellable stock. Units a Retur already holds cannot be taken back here (Min after the review).
      </Typography.Paragraph>
      <Space wrap style={{ marginBottom: 8 }}>
        <span>Alasan</span>
        <Select
          style={{ width: 300 }}
          value={alasan}
          onChange={(value) => {
            setAlasan(value)
            setPreview(null)
          }}
          options={ALASAN}
        />
        <span>Tanggal</span>
        <Input type="date" style={{ width: 160 }} value={tanggal} onChange={(event) => setTanggal(event.target.value)} />
      </Space>
      <Table
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={delivered}
        columns={[
          { title: 'Barang', dataIndex: 'barang' },
          { title: 'Nama', dataIndex: 'nama' },
          { title: 'Qty Now', dataIndex: 'qty_terkirim' },
          {
            title: 'Min',
            render: (_: unknown, line: { barang: string }) =>
              preview?.rows.find((row) => row.barang === line.barang)?.qty_minimal || '',
          },
          {
            title: 'New Qty',
            render: (_: unknown, line: { barang: string }) => (
              <Input
                size="small"
                style={{ width: 90 }}
                value={qty[line.barang] ?? ''}
                onChange={(event) => {
                  setQty({ ...qty, [line.barang]: event.target.value })
                  setPreview(null)
                }}
              />
            ),
          },
        ]}
      />
      {preview && (
        <>
          <Typography.Paragraph style={{ marginTop: 8 }}>
            Customer side: {preview.destination}
            {preview.konsinyasi ? ` (stock konsinyasi ${preview.konsinyasi})` : ''}. Returns go to {preview.back_to}.
          </Typography.Paragraph>
          <Table
            size="small"
            rowKey="__key"
            pagination={false}
            dataSource={preview.moves.map((row, index) => ({ ...row, __key: String(index) }))}
            columns={['kind', 'barang', 'dari', 'ke', 'qty', 'konsinyasi'].map((name) => ({ title: titleCase(name), dataIndex: name }))}
          />
          {!preview.can_post && <Alert style={{ marginTop: 8 }} type="warning" showIcon title="Fix The Marked Rows First" />}
        </>
      )}
      <Space style={{ marginTop: 8 }}>
        <Button
          onClick={() =>
            void run(
              () => woPost<Preview>(wo.id, 'delivery-edit/preview', body),
              (result) => {
                setPreview(result)
                onErrors(result.errors)
              },
            )
          }
        >
          Review
        </Button>
        <Button
          type="primary"
          loading={busy}
          disabled={!preview?.can_post}
          onClick={() =>
            void run(
              () => woPost<{ delivery_edit: string; faktur: boolean }>(wo.id, 'delivery-edit', body),
              async (result) => {
                message.success(`Delivery Edit ${result.delivery_edit} posted.`)
                setPreview(null)
                setQty({})
                if (result.faktur) {
                  await downloadCsv(`/api/sales/work-orders/${wo.id}/faktur/`, `faktur-${wo.order}.csv`)
                }
                onDone()
              },
            )
          }
        >
          Post Delivery Edit
        </Button>
      </Space>
    </Card>
  )
}
