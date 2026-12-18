import { useEffect, useState } from 'react'
import { Button, Select, Space, Table, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors } from '../components/Errors.tsx'
import { BarangPicker } from '../purchasing/pickers.tsx'
import { formatWhen, listLokasi, stockPerLokasi } from './api.ts'
import type { Lokasi, StockRow } from './api.ts'

/** Where a barang sits inside the warehouse, or what sits on one lokasi. */
export default function StockLokasiPage() {
  const [lokasi, setLokasi] = useState<Lokasi[]>([])
  const [barang, setBarang] = useState<{ id: string; nama: string } | null>(null)
  const [lokasiId, setLokasiId] = useState<string>()
  const [rows, setRows] = useState<StockRow[]>([])
  const [errors, setErrors] = useState<RowError[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    listLokasi().then(setLokasi).catch((error: unknown) => setErrors(errorsOf(error)))
  }, [])

  useEffect(() => {
    setLoading(true)
    stockPerLokasi({ barang: barang?.id, lokasi: lokasiId })
      .then(setRows)
      .catch((error: unknown) => setErrors(errorsOf(error)))
      .finally(() => setLoading(false))
  }, [barang, lokasiId])

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Stock Per Lokasi</Typography.Title>
      </div>
      <Space wrap style={{ marginBottom: 12 }}>
        <BarangPicker supplier="" onPick={setBarang} placeholder="Filter barang: id, barcode, or name" />
        {barang ? (
          <Button onClick={() => setBarang(null)}>
            {barang.id} · {barang.nama} ✕
          </Button>
        ) : null}
        <Select
          allowClear
          showSearch
          placeholder="Lokasi"
          value={lokasiId}
          onChange={setLokasiId}
          style={{ minWidth: 240 }}
          options={lokasi.map((row) => ({ value: row.id, label: `${row.id} · ${row.nama} (${row.peran_label})` }))}
        />
      </Space>
      <Errors errors={errors} />
      <Table
        size="small"
        rowKey={(row) => `${row.barang}-${row.lokasi}`}
        loading={loading}
        dataSource={rows}
        pagination={{ pageSize: 100 }}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: 'Lokasi', render: (_: unknown, row: StockRow) => `${row.lokasi} · ${row.lokasi_nama}` },
          { title: 'Jenis', dataIndex: 'peran_label' },
          { title: 'Barang', render: (_: unknown, row: StockRow) => `${row.barang} · ${row.nama}` },
          { title: 'Qty', dataIndex: 'qty', align: 'right' as const },
          { title: 'Diklaim', dataIndex: 'diklaim', align: 'right' as const },
          {
            title: 'Tersedia',
            dataIndex: 'tersedia',
            align: 'right' as const,
            render: (value: number, row: StockRow) => (row.peran === 'PACKING' ? `${value} left over` : value),
          },
          { title: 'Masuk Sejak', dataIndex: 'masuk_sejak', render: formatWhen },
          {
            title: '',
            render: (_: unknown, row: StockRow) =>
              row.tersedia > 0 ? (
                <Link to={`/pindah-barang?barang=${row.barang}&dari=${row.lokasi}&nama=${encodeURIComponent(row.nama)}`}>Pindah</Link>
              ) : null,
          },
        ]}
      />
    </div>
  )
}
