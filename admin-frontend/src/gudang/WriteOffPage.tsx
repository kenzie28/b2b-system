import { useEffect, useState } from 'react'
import { App as AntApp, Button, Card, Input, InputNumber, Pagination, Select, Space, Table, Typography } from 'antd'
import type { RowError } from '../masters/types.ts'
import { BarangPicker, Errors } from '../purchasing/shared.tsx'
import { availableFor, errorsOf, formatWhen, listLokasi, listWriteOffs, postKembali, postWriteOffs } from './api.ts'
import type { Jenis, Lokasi, StockRow, WriteOff } from './api.ts'

const TITLE: Record<Jenis, string> = { rusak: 'Barang Rusak', lost: 'Barang Lost' }

interface Saldo {
  barang: string
  nama: string
  qty: number
}

/**
 * Rusak (BR) or lost (BL) stock is not on any lokasi. Mark takes qty off the lantai, a rak or
 * packing; Kembali puts open qty back on the lantai or an active rak. Map: barang-rusak-lost.md.
 */
export default function WriteOffPage({ jenis }: { jenis: Jenis }) {
  const { message } = AntApp.useApp()
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)
  const [tick, setTick] = useState(0)
  const [lokasi, setLokasi] = useState<Lokasi[]>([])

  // Mark
  const [barang, setBarang] = useState<{ id: string; nama: string }>()
  const [rows, setRows] = useState<StockRow[]>([])
  const [dari, setDari] = useState<string>()
  const [qty, setQty] = useState<number | null>(null)
  const [keterangan, setKeterangan] = useState('')

  // Kembali, per open barang
  const [back, setBack] = useState<Record<string, { lokasi?: string; qty?: number | null }>>({})

  const [history, setHistory] = useState<WriteOff[]>([])
  const [saldo, setSaldo] = useState<Saldo[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)

  useEffect(() => {
    listLokasi().then(setLokasi).catch((error: unknown) => setErrors(errorsOf(error)))
  }, [])

  useEffect(() => {
    listWriteOffs(jenis, { page })
      .then((data) => {
        setHistory(data.results)
        setSaldo(data.saldo)
        setTotal(data.count)
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [jenis, page, tick])

  const pick = async (row: { id: string; nama: string }) => {
    setBarang(row)
    setDari(undefined)
    setQty(null)
    try {
      setRows((await availableFor(row.id)).rows)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const run = async (fn: () => Promise<string>) => {
    setBusy(true)
    setErrors([])
    try {
      message.success(await fn())
      setTick((value) => value + 1)
      return true
    } catch (error: unknown) {
      setErrors(errorsOf(error))
      return false
    } finally {
      setBusy(false)
    }
  }

  const mark = async () => {
    if (!barang) {
      return
    }
    const ok = await run(async () => {
      const result = await postWriteOffs(jenis, [{ barang: barang.id, lokasi: dari ?? '', qty: String(qty ?? ''), keterangan }])
      return `${result.rows[0]?.id ?? ''} posted.`
    })
    if (ok) {
      setBarang(undefined)
      setRows([])
      setKeterangan('')
    }
  }

  const kembali = async (row: { barang: string }) => {
    const entry = back[row.barang] ?? {}
    const ok = await run(async () => {
      const result = await postKembali(jenis, [{ barang: row.barang, lokasi: entry.lokasi ?? '', qty: String(entry.qty ?? ''), keterangan: '' }])
      return `Back on ${entry.lokasi}.${result.work_orders.length ? ` ${result.work_orders.length} waiting order(s) reserved.` : ''}`
    })
    if (ok) {
      setBack((current) => ({ ...current, [row.barang]: {} }))
    }
  }

  const backTargets = lokasi.filter((row) => row.peran === 'LANTAI' || row.peran === 'RAK')

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>{TITLE[jenis]}</Typography.Title>
      </div>
      <Errors errors={errors} />
      <Card size="small" title={`Mark ${jenis}`} style={{ marginBottom: 16 }}>
        <Space wrap>
          <BarangPicker supplier="" onPick={(row) => void pick(row)} placeholder={barang ? `${barang.id} · ${barang.nama}` : undefined} />
          <Select
            value={dari}
            placeholder="From"
            style={{ minWidth: 260 }}
            disabled={!barang}
            onChange={(value: string) => {
              setDari(value)
              setQty(rows.find((row) => row.lokasi === value)?.tersedia ?? null)
            }}
            options={rows.map((row) => ({
              value: row.lokasi,
              label: `${row.lokasi} · ${row.peran_label} · available ${row.tersedia}`,
              disabled: row.tersedia <= 0,
            }))}
          />
          <InputNumber min={1} value={qty} onChange={setQty} placeholder="Qty" />
          <Input value={keterangan} onChange={(event) => setKeterangan(event.target.value)} maxLength={200} placeholder="Keterangan" style={{ width: 240 }} />
          <Button type="primary" loading={busy} disabled={!barang || !dari || !qty} onClick={() => void mark()}>
            Post
          </Button>
        </Space>
      </Card>
      <Card size="small" title="Open" style={{ marginBottom: 16 }}>
        <Table
          size="small"
          rowKey="barang"
          pagination={false}
          dataSource={saldo}
          locale={{ emptyText: `Nothing is ${jenis}.` }}
          columns={[
            { title: 'Barang', render: (_: unknown, row: Saldo) => `${row.barang} · ${row.nama}` },
            { title: 'Qty', dataIndex: 'qty' },
            {
              title: 'Kembali',
              render: (_: unknown, row: Saldo) => (
                <Space>
                  <Select
                    value={back[row.barang]?.lokasi}
                    placeholder="To"
                    style={{ minWidth: 200 }}
                    onChange={(value: string) => setBack((current) => ({ ...current, [row.barang]: { ...current[row.barang], lokasi: value } }))}
                    options={backTargets.map((item) => ({ value: item.id, label: `${item.id} · ${item.nama}` }))}
                  />
                  <InputNumber
                    min={1}
                    max={row.qty}
                    value={back[row.barang]?.qty ?? null}
                    placeholder="Qty"
                    onChange={(value) => setBack((current) => ({ ...current, [row.barang]: { ...current[row.barang], qty: value } }))}
                  />
                  <Button loading={busy} disabled={!back[row.barang]?.lokasi || !back[row.barang]?.qty} onClick={() => void kembali(row)}>
                    Kembali
                  </Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={history}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: 'Id', dataIndex: 'id' },
          { title: 'Tanggal', render: (_: unknown, row: WriteOff) => formatWhen(row.tanggal) },
          { title: 'User', dataIndex: 'user' },
          { title: 'Barang', render: (_: unknown, row: WriteOff) => `${row.barang} · ${row.nama}` },
          { title: 'Lokasi', dataIndex: 'lokasi' },
          { title: 'Qty', render: (_: unknown, row: WriteOff) => (row.qty > 0 ? row.qty : `${-row.qty} back`) },
          { title: 'Sumber', render: (_: unknown, row: WriteOff) => row.sumber ?? '-' },
          { title: 'Keterangan', dataIndex: 'keterangan' },
        ]}
      />
      <Pagination style={{ marginTop: 12 }} current={page} total={total} pageSize={20} onChange={setPage} showSizeChanger={false} />
    </div>
  )
}
