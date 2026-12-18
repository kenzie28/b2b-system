import { useCallback, useEffect, useMemo, useState } from 'react'
import { App as AntApp, Button, Card, Input, Pagination, Select, Space, Table, Typography } from 'antd'
import { useLocation, useSearchParams } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors, lineError } from '../components/Errors.tsx'
import { BarangPicker } from '../purchasing/pickers.tsx'
import { ALLOWED, availableFor, listLokasi, listMoves, postMoves, stockPerLokasi } from './api.ts'
import type { Lokasi, Move, StockRow } from './api.ts'

interface Line {
  key: number
  barang: string
  nama: string
  dari: string
  ke: string
  qty: string
  rows: StockRow[]
  saran: string | null
}

export interface PrefillLine {
  barang: string
  nama: string
  dari: string
  qty: number
}

let nextKey = 1

/** Move qty inside the warehouse: lantai to rak, rak to rak, back to the lantai, packing back to a shelf. */
export default function PindahPage() {
  const { message } = AntApp.useApp()
  const location = useLocation()
  const [params] = useSearchParams()
  const [lokasi, setLokasi] = useState<Lokasi[]>([])
  const [lines, setLines] = useState<Line[]>([])
  const [kosongkan, setKosongkan] = useState<string>()
  const [keSemua, setKeSemua] = useState<string>()
  const [errors, setErrors] = useState<RowError[]>([])
  const [saving, setSaving] = useState(false)
  const [moves, setMoves] = useState<Move[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [filter, setFilter] = useState({ barang: '', lokasi: '' })
  const [tick, setTick] = useState(0)

  const byId = useMemo(() => Object.fromEntries(lokasi.map((row) => [row.id, row])), [lokasi])

  useEffect(() => {
    listLokasi().then(setLokasi).catch((error: unknown) => setErrors(errorsOf(error)))
  }, [])

  useEffect(() => {
    listMoves({ page, barang: filter.barang, lokasi: filter.lokasi })
      .then((data) => {
        setMoves(data.results)
        setTotal(data.count)
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [page, filter, tick])

  const loadRows = useCallback(async (line: Line): Promise<Line> => {
    try {
      const data = await availableFor(line.barang)
      return { ...line, rows: data.rows, saran: data.saran_rak }
    } catch {
      return line
    }
  }, [])

  const addLines = useCallback(
    async (prefill: PrefillLine[], ke = '') => {
      const created = await Promise.all(
        prefill.map((item) =>
          loadRows({
            key: nextKey++,
            barang: item.barang,
            nama: item.nama,
            dari: item.dari,
            ke,
            qty: item.qty > 0 ? String(item.qty) : '',
            rows: [],
            saran: null,
          }),
        ),
      )
      setLines((current) => [
        ...current,
        ...created.map((line) => ({ ...line, ke: line.ke || (line.dari !== line.saran ? line.saran ?? '' : '') })),
      ])
    },
    [loadRows],
  )

  // Prefill from Belum di rak (router state) or a link (?barang=&dari=).
  useEffect(() => {
    const state = location.state as { lines?: PrefillLine[] } | null
    if (state?.lines?.length) {
      void addLines(state.lines)
      window.history.replaceState({}, '')
      return
    }
    const barang = params.get('barang')
    const dari = params.get('dari')
    if (barang && dari) {
      void addLines([{ barang, nama: params.get('nama') ?? '', dari, qty: 0 }])
    } else if (dari) {
      setKosongkan(dari.toUpperCase())
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const onPickBarang = async (barang: { id: string; nama: string }) => {
    const line = await loadRows({ key: nextKey++, barang: barang.id, nama: barang.nama, dari: '', ke: '', qty: '', rows: [], saran: null })
    const source = line.rows.find((row) => row.peran === 'LANTAI' && row.tersedia > 0) ?? line.rows.find((row) => row.tersedia > 0)
    setLines((current) => [
      ...current,
      { ...line, dari: source?.lokasi ?? '', qty: source ? String(source.tersedia) : '', ke: line.saran && line.saran !== source?.lokasi ? line.saran : '' },
    ])
  }

  const fillKosongkan = async () => {
    if (!kosongkan) {
      return
    }
    try {
      const rows = await stockPerLokasi({ lokasi: kosongkan })
      const prefill = rows.filter((row) => row.tersedia > 0).map((row) => ({ barang: row.barang, nama: row.nama, dari: row.lokasi, qty: row.tersedia }))
      if (!prefill.length) {
        message.info(`Nothing available to move on ${kosongkan}.`)
        return
      }
      await addLines(prefill, keSemua ?? '')
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const update = (key: number, patch: Partial<Line>) =>
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...patch } : line)))

  const targets = (dari: string) => {
    const peran = byId[dari]?.peran
    if (!peran) {
      return []
    }
    return lokasi.filter((row) => row.id !== dari && ALLOWED[peran].includes(row.peran))
  }

  const save = async () => {
    setSaving(true)
    setErrors([])
    try {
      const result = await postMoves(lines.map(({ barang, dari, ke, qty }) => ({ barang, dari, ke, qty })))
      message.success(
        `${result.moves.length} move(s) posted.${result.work_orders.length ? ` ${result.work_orders.length} waiting order(s) reserved.` : ''}`,
      )
      setLines([])
      setTick((value) => value + 1)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
      setLines(await Promise.all(lines.map(loadRows)))
    } finally {
      setSaving(false)
    }
  }

  const lokasiLabel = (row: Lokasi) => `${row.id} · ${row.nama}${row.peran === 'RAK' ? '' : ` (${row.peran_label})`}`

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Pindah Barang</Typography.Title>
      </div>
      <Card size="small" style={{ marginBottom: 16 }}>
        <Space wrap>
          <BarangPicker supplier="" onPick={(row) => void onPickBarang(row)} placeholder="Add barang: id, barcode, or name" />
          <span>or empty a lokasi:</span>
          <Select
            allowClear
            placeholder="Kosongkan rak"
            value={kosongkan}
            onChange={setKosongkan}
            style={{ minWidth: 220 }}
            options={lokasi.filter((row) => row.peran !== 'LANTAI').map((row) => ({ value: row.id, label: lokasiLabel(row) }))}
          />
          <Select
            allowClear
            placeholder="Tujuan for all"
            value={keSemua}
            onChange={setKeSemua}
            style={{ minWidth: 200 }}
            options={(kosongkan ? targets(kosongkan) : []).map((row) => ({ value: row.id, label: lokasiLabel(row) }))}
          />
          <Button onClick={() => void fillKosongkan()} disabled={!kosongkan}>
            Fill Lines
          </Button>
        </Space>
      </Card>
      <Table
        size="small"
        rowKey="key"
        pagination={false}
        dataSource={lines}
        scroll={{ x: 'max-content' }}
        locale={{ emptyText: 'Add a barang, or pick a lokasi to empty.' }}
        columns={[
          { title: '#', render: (_: unknown, __: Line, index: number) => index + 1 },
          { title: 'Barang', render: (_: unknown, line: Line) => `${line.barang} · ${line.nama}` },
          {
            title: 'Dari',
            render: (_: unknown, line: Line, index: number) => (
              <Select
                value={line.dari || undefined}
                status={lineError(errors, index, 'dari') ? 'error' : undefined}
                style={{ minWidth: 220 }}
                placeholder="From"
                onChange={(dari: string) => {
                  const row = line.rows.find((item) => item.lokasi === dari)
                  update(line.key, { dari, qty: row ? String(row.tersedia) : '', ke: line.ke === dari ? '' : line.ke })
                }}
                options={line.rows.map((row) => ({
                  value: row.lokasi,
                  label: `${row.lokasi} · ${row.peran_label} · available ${row.tersedia}${row.diklaim ? ` (${row.diklaim} claimed)` : ''}`,
                  disabled: row.tersedia <= 0,
                }))}
              />
            ),
          },
          {
            title: 'Ke',
            render: (_: unknown, line: Line, index: number) => (
              <Select
                showSearch
                value={line.ke || undefined}
                status={lineError(errors, index, 'ke') ? 'error' : undefined}
                style={{ minWidth: 220 }}
                placeholder={line.saran ? `Suggested ${line.saran}` : 'To'}
                onChange={(ke: string) => update(line.key, { ke })}
                options={targets(line.dari).map((row) => ({ value: row.id, label: lokasiLabel(row) }))}
              />
            ),
          },
          {
            title: 'Qty',
            render: (_: unknown, line: Line, index: number) => (
              <Input
                value={line.qty}
                status={lineError(errors, index, 'qty') ? 'error' : undefined}
                onChange={(event) => update(line.key, { qty: event.target.value })}
                style={{ width: 90 }}
              />
            ),
          },
          {
            title: '',
            render: (_: unknown, line: Line) => (
              <Button size="small" danger onClick={() => setLines((current) => current.filter((item) => item.key !== line.key))}>
                Remove
              </Button>
            ),
          },
        ]}
      />
      <Errors errors={errors} />
      <Space style={{ margin: '12px 0 24px' }}>
        <Button type="primary" loading={saving} disabled={!lines.length || lines.some((line) => !line.dari || !line.ke || !line.qty)} onClick={() => void save()}>
          Save Moves
        </Button>
        <Button onClick={() => setLines([])} disabled={!lines.length}>
          Clear
        </Button>
      </Space>
      <Typography.Title level={5}>Move History</Typography.Title>
      <Space wrap style={{ marginBottom: 8 }}>
        <Input.Search placeholder="Barang id" allowClear onSearch={(barang) => { setPage(1); setFilter((f) => ({ ...f, barang })) }} style={{ width: 180 }} />
        <Input.Search placeholder="Lokasi id" allowClear onSearch={(value) => { setPage(1); setFilter((f) => ({ ...f, lokasi: value })) }} style={{ width: 180 }} />
      </Space>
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
