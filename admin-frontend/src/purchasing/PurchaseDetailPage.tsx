import { useCallback, useEffect, useState } from 'react'
import { App as AntApp, Button, Descriptions, Popconfirm, Table, Tag, Typography } from 'antd'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors } from '../components/Errors.tsx'
import CorrectionForm from './CorrectionForm.tsx'
import ReceiveForm from './ReceiveForm.tsx'
import { KETERANGAN, STATUS_COLORS, STATUS_LABELS, cancelPurchaseOrder, getPurchaseOrder } from './api.ts'
import type { PoLine, PurchaseOrder, ReceiptRow } from './api.ts'
import { formatMoney } from './money.ts'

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
        <Link to="/pindah-barang">Pindah Barang →</Link>
      </div>
    </div>
  )
}
