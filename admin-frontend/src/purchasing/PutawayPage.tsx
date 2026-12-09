import { useEffect, useState } from 'react'
import { App as AntApp, Button, Card, Input, Pagination, Select, Space, Table, Typography } from 'antd'
import type { RowError } from '../masters/types.ts'
import { errorsOf, listGudang, listMoves, postPutaway, stockAt } from './api.ts'
import type { BarangOption, Gudang, Move } from './api.ts'
import { BarangPicker, Errors } from './shared.tsx'

/** Move quantity from a gudang onto one of its rak. */
export default function PutawayPage() {
  const { message } = AntApp.useApp()
  const [gudang, setGudang] = useState<Gudang[]>([])
  const [gudangId, setGudangId] = useState<string>()
  const [rak, setRak] = useState<string>()
  const [barang, setBarang] = useState<BarangOption | null>(null)
  const [qty, setQty] = useState('')
  const [stock, setStock] = useState<{ lokasi: string; qty: number; available: number }[]>([])
  const [errors, setErrors] = useState<RowError[]>([])
  const [saving, setSaving] = useState(false)
  const [moves, setMoves] = useState<Move[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    listGudang()
      .then((data) => {
        setGudang(data)
        if (data.length === 1) {
          setGudangId(data[0].id)
        }
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [])

  useEffect(() => {
    listMoves(page)
      .then((data) => {
        setMoves(data.results)
        setTotal(data.count)
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [page, tick])

  useEffect(() => {
    if (!barang || !gudangId) {
      setStock([])
      return
    }
    stockAt(barang.id, gudangId)
      .then(setStock)
      .catch(() => setStock([]))
  }, [barang, gudangId, tick])

  const racks = gudang.find((row) => row.id === gudangId)?.rak ?? []
  const available = stock.find((row) => row.lokasi === gudangId)?.available ?? 0

  const save = async () => {
    setSaving(true)
    setErrors([])
    try {
      const move = await postPutaway({ gudang: gudangId, rak, barang: barang?.id, qty })
      message.success(`Moved ${move.qty} to ${move.ke}.`)
      setQty('')
      setTick((value) => value + 1)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Putaway</Typography.Title>
      </div>
      <Card size="small" style={{ marginBottom: 24 }}>
        <Space wrap>
          <Select
            placeholder="Gudang"
            value={gudangId}
            style={{ minWidth: 200 }}
            options={gudang.map((row) => ({ value: row.id, label: `${row.id} · ${row.nama}` }))}
            onChange={(value: string) => {
              setGudangId(value)
              setRak(undefined)
            }}
          />
          <Select
            placeholder="Rak"
            value={rak}
            style={{ minWidth: 200 }}
            options={racks.map((row) => ({ value: row.id, label: `${row.id} · ${row.nama}` }))}
            onChange={setRak}
            notFoundContent="This gudang has no active rak"
          />
          <BarangPicker supplier="" onPick={setBarang} placeholder="Barang: id, barcode, or name" />
        </Space>
        {barang && (
          <div style={{ margin: '12px 0' }}>
            <strong>
              {barang.id} · {barang.nama}
            </strong>
            <Table
              size="small"
              style={{ maxWidth: 480, marginTop: 8 }}
              rowKey="lokasi"
              pagination={false}
              dataSource={stock}
              columns={[
                { title: 'Lokasi', dataIndex: 'lokasi' },
                { title: 'Qty', dataIndex: 'qty', align: 'right' as const },
                { title: 'Free of claims', dataIndex: 'available', align: 'right' as const },
              ]}
            />
          </div>
        )}
        <Space wrap style={{ marginTop: 12 }}>
          <Input placeholder="Qty" value={qty} onChange={(event) => setQty(event.target.value)} style={{ width: 100 }} />
          <Button onClick={() => setQty(String(Math.max(available, 0)))} disabled={!barang}>
            All available ({Math.max(available, 0)})
          </Button>
          <Button type="primary" loading={saving} disabled={!gudangId || !rak || !barang || !qty} onClick={() => void save()}>
            Move to rak
          </Button>
        </Space>
        <Errors errors={errors} />
      </Card>
      <Typography.Title level={5}>Recent moves</Typography.Title>
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={moves}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: 'Id', dataIndex: 'id' },
          { title: 'When', dataIndex: 'tanggal', render: (value: string) => value.slice(0, 16).replace('T', ' ') },
          { title: 'Barang', render: (_: unknown, row: Move) => `${row.barang} · ${row.nama}` },
          { title: 'From', dataIndex: 'dari' },
          { title: 'To', dataIndex: 'ke' },
          { title: 'Qty', dataIndex: 'qty', align: 'right' as const },
          { title: 'User', dataIndex: 'user' },
        ]}
      />
      <Pagination style={{ marginTop: 12 }} current={page} total={total} pageSize={20} showSizeChanger={false} onChange={setPage} />
    </div>
  )
}
