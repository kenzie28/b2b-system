import { useEffect, useState } from 'react'
import { Alert, Button, Modal, Table, Typography } from 'antd'
import type { RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import { errorsOf, postReserve, previewReserve } from './api.ts'
import type { ReserveLine, ReservePreview } from './api.ts'

/** Reserve stock on PENDING orders (map/processes/pending-reserve.md): preview per order and line, then post.
 *  Orders are reserved oldest first; each takes the computer stock that is free now, up to qty diminta. */
export default function ReserveModal({
  orders,
  onClose,
  onDone,
}: {
  orders: string[]
  onClose: () => void
  onDone: (reserved: number) => void
}) {
  const [preview, setPreview] = useState<ReservePreview | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    previewReserve(orders)
      .then((data) => !cancelled && setPreview(data))
      .catch((error: unknown) => !cancelled && setErrors(errorsOf(error)))
    return () => {
      cancelled = true
    }
  }, [orders])

  const post = async () => {
    setBusy(true)
    setErrors([])
    try {
      const result = await postReserve(orders)
      onDone(result.orders.reduce((sum, item) => sum + item.reserved, 0))
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open
      width={900}
      title={`Reserve Stock · ${orders.length} order${orders.length === 1 ? '' : 's'}`}
      onCancel={onClose}
      footer={[
        <Button key="cancel" onClick={onClose} disabled={busy}>
          Cancel
        </Button>,
        <Button key="post" type="primary" loading={busy} disabled={!preview?.can_post} onClick={() => void post()}>
          Reserve
        </Button>,
      ]}
    >
      <Typography.Paragraph type="secondary">
        Holds the stock that is free now, oldest order first. The orders stay Pending; new orders can no longer take
        this stock. A reservation cannot be cancelled on its own: cancel the order to free it.
      </Typography.Paragraph>
      {errors.length > 0 && <Alert type="error" showIcon style={{ marginBottom: 12 }} title={errors.map(formatError).join(' ')} />}
      {preview && !preview.can_post && (
        <Alert type="info" showIcon style={{ marginBottom: 12 }} title="Nothing new to reserve: no free stock on these lines." />
      )}
      {preview?.orders.map((item) => (
        <div key={item.order} style={{ marginBottom: 12 }}>
          <Typography.Text strong>
            {item.order} · {item.type} · {item.tanggal}
          </Typography.Text>
          <Table
            size="small"
            rowKey="barang"
            pagination={false}
            dataSource={item.lines}
            columns={[
              { title: 'Barang', render: (_: unknown, line: ReserveLine) => `${line.barang} · ${line.nama}` },
              { title: 'Qty Diminta', dataIndex: 'qty_diminta' },
              { title: 'Already Reserved', dataIndex: 'qty_reserved' },
              { title: 'Computer Stock (Now)', dataIndex: 'computer_stock' },
              {
                title: 'Will Reserve',
                dataIndex: 'reserve',
                render: (value: number) => (value > 0 ? <strong>{value}</strong> : '0'),
              },
            ]}
          />
        </div>
      ))}
    </Modal>
  )
}
