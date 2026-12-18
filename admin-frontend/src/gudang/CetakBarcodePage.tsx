import { useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Card, Descriptions, Input, InputNumber, Space, Table, Tag, Typography } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors } from '../components/Errors.tsx'
import { BarangPicker } from '../purchasing/pickers.tsx'
import Barcode from './Barcode.tsx'
import { barcodeCheck, barcodeDetail, barcodeSuggest, cetakBarcode, formatWhen } from './api.ts'
import type { BarcodeDetail } from './api.ts'
import { barcodeBits } from './barcode.ts'

/** Give a barang a new barcode that no other barang has, then print labels. */
export default function CetakBarcodePage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [detail, setDetail] = useState<BarcodeDetail | null>(null)
  const [code, setCode] = useState('')
  const [otomatis, setOtomatis] = useState(false)
  const [check, setCheck] = useState<{ masalah: string | null; dipakai: { id: string; nama: string }[] } | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [saving, setSaving] = useState(false)
  const [copies, setCopies] = useState(1)

  useEffect(() => {
    setDetail(null)
    setCode('')
    setCheck(null)
    setErrors([])
    if (!id) {
      return
    }
    barcodeDetail(id)
      .then((data) => {
        setDetail(data)
        setCopies(Math.max(data.qty_gudang, 1))
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  useEffect(() => {
    if (!detail || !code) {
      setCheck(null)
      return
    }
    const timer = window.setTimeout(() => {
      barcodeCheck(code, detail.id).then(setCheck).catch(() => setCheck(null))
    }, 250)
    return () => window.clearTimeout(timer)
  }, [code, detail])

  const suggest = async () => {
    if (!detail) {
      return
    }
    try {
      const data = await barcodeSuggest(detail.id)
      setCode(data.barcode)
      setOtomatis(true)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const save = async () => {
    if (!detail) {
      return
    }
    setSaving(true)
    setErrors([])
    try {
      const data = await cetakBarcode(detail.id, otomatis ? { otomatis: true } : { barcode: code })
      setDetail(data)
      setCode('')
      setOtomatis(false)
      message.success(`Barcode ${data.barcode} saved.`)
      openPrint(data, Math.max(data.qty_gudang, 1))
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setSaving(false)
    }
  }

  const openPrint = (data: BarcodeDetail, count: number) => {
    const params = new URLSearchParams({ barcode: data.barcode, nama: data.nama, n: String(count) })
    window.open(`/barcode-label/${encodeURIComponent(data.id)}?${params.toString()}`, '_blank')
  }

  const blocked = !code || Boolean(check?.masalah) || Boolean(check?.dipakai.length) || code === detail?.barcode

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Cetak Barcode</Typography.Title>
      </div>
      <Space style={{ marginBottom: 16 }}>
        <BarangPicker supplier="" onPick={(row) => navigate(`/cetak-barcode/${row.id}`)} placeholder="Barang: id, name, or current barcode" />
      </Space>
      <Errors errors={errors} />
      {detail ? (
        <>
          <Card size="small" style={{ marginBottom: 16 }}>
            <Descriptions size="small" column={1}>
              <Descriptions.Item label="Barang">
                {detail.id} · {detail.nama} {detail.aktif ? null : <Tag>Inactive</Tag>}
              </Descriptions.Item>
              <Descriptions.Item label="Current Barcode">
                {detail.barcode ? (
                  <Space direction="vertical" size={0}>
                    <Barcode code={detail.barcode} height={40} />
                    <span>
                      {detail.barcode} ({barcodeBits(detail.barcode).kind})
                    </span>
                  </Space>
                ) : (
                  <Tag color="orange">None</Tag>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="In The Warehouse">
                {detail.stock.length ? detail.stock.map((row) => `${row.lokasi}: ${row.qty}`).join(', ') : '0'}
              </Descriptions.Item>
            </Descriptions>
            {detail.ganda.length ? (
              <Alert
                type="warning"
                showIcon
                style={{ marginTop: 8 }}
                title={`This barcode is shared with ${detail.ganda.map((row) => `${row.id} ${row.nama}`).join(', ')}. Give this barang a new one.`}
              />
            ) : null}
          </Card>
          <Card size="small" title="New Barcode" style={{ marginBottom: 16 }}>
            <Space wrap>
              <Input
                autoFocus
                placeholder="Scan or type"
                value={code}
                onChange={(event) => {
                  setCode(event.target.value.trim())
                  setOtomatis(false)
                }}
                style={{ width: 260 }}
              />
              <Button onClick={() => void suggest()}>Buat Otomatis</Button>
              <Button type="primary" loading={saving} disabled={blocked} onClick={() => void save()}>
                Save And Print
              </Button>
            </Space>
            {code && check?.masalah ? <Alert type="error" showIcon style={{ marginTop: 8 }} title={check.masalah} /> : null}
            {code && check?.dipakai.length ? (
              <Alert
                type="error"
                showIcon
                style={{ marginTop: 8 }}
                title={`Already used by ${check.dipakai.map((row) => `${row.id} ${row.nama}`).join(', ')}.`}
              />
            ) : null}
            {code && check && !check.masalah && !check.dipakai.length && code !== detail.barcode ? (
              <div style={{ marginTop: 8 }}>
                <Barcode code={code} height={40} /> <Tag color="green">Free</Tag>
              </div>
            ) : null}
          </Card>
          <Card size="small" title="Print Labels Again" style={{ marginBottom: 16 }}>
            <Space>
              <InputNumber min={1} max={1000} value={copies} onChange={(value) => setCopies(Number(value) || 1)} />
              <Button disabled={!detail.barcode} onClick={() => openPrint(detail, copies)}>
                Print Current Barcode
              </Button>
            </Space>
          </Card>
          <Typography.Title level={5}>History</Typography.Title>
          <Table
            size="small"
            rowKey="waktu"
            pagination={false}
            dataSource={detail.histori}
            columns={[
              { title: 'When', dataIndex: 'waktu', render: formatWhen },
              { title: 'Old', dataIndex: 'barcode_lama', render: (value: string) => value || '-' },
              { title: 'New', dataIndex: 'barcode_baru' },
              { title: 'Source', dataIndex: 'sumber' },
              { title: 'User', dataIndex: 'user' },
            ]}
          />
        </>
      ) : null}
    </div>
  )
}
