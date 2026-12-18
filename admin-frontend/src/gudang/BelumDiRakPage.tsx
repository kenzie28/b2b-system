import { useEffect, useState } from 'react'
import { Button, Space, Switch, Table, Tag, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors } from '../components/Errors.tsx'
import type { PrefillLine } from './PindahPage.tsx'
import { belumDiRak, formatUmur, formatWhen } from './api.ts'
import type { BelumDiRakRow } from './api.ts'

/** Stock on the gudang floor with no rak yet. Red after more than 24 hours. */
export default function BelumDiRakPage() {
  const navigate = useNavigate()
  const [rows, setRows] = useState<BelumDiRakRow[]>([])
  const [onlyRed, setOnlyRed] = useState(false)
  const [selected, setSelected] = useState<string[]>([])
  const [errors, setErrors] = useState<RowError[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    belumDiRak()
      .then(setRows)
      .catch((error: unknown) => setErrors(errorsOf(error)))
      .finally(() => setLoading(false))
  }, [])

  const shown = onlyRed ? rows.filter((row) => row.merah) : rows
  const red = rows.filter((row) => row.merah).length

  const moveSelected = () => {
    const lines: PrefillLine[] = rows
      .filter((row) => selected.includes(row.barang) && row.tersedia > 0)
      .map((row) => ({ barang: row.barang, nama: row.nama, dari: row.lokasi, qty: row.tersedia }))
    navigate('/pindah-barang', { state: { lines } })
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Belum Di Rak</Typography.Title>
      </div>
      <Typography.Paragraph type="secondary">
        Qty on the gudang floor that has not been put on a rak. A row turns red when the floor has held this barang for
        more than 24 hours. {red} red row(s).
      </Typography.Paragraph>
      <Space style={{ marginBottom: 12 }}>
        <Switch checked={onlyRed} onChange={setOnlyRed} /> Red only
        <Button type="primary" disabled={!selected.length} onClick={moveSelected}>
          Move selected to rak ({selected.length})
        </Button>
      </Space>
      <Errors errors={errors} />
      <Table
        size="small"
        rowKey="barang"
        loading={loading}
        dataSource={shown}
        pagination={{ pageSize: 50 }}
        scroll={{ x: 'max-content' }}
        rowClassName={(row) => (row.merah ? 'row-merah' : '')}
        rowSelection={{
          selectedRowKeys: selected,
          onChange: (keys) => setSelected(keys as string[]),
          getCheckboxProps: (row) => ({ disabled: row.tersedia <= 0 }),
        }}
        columns={[
          { title: 'Barang', render: (_: unknown, row: BelumDiRakRow) => `${row.barang} · ${row.nama}` },
          { title: 'Barcode', dataIndex: 'barcode' },
          { title: 'Qty', dataIndex: 'qty', align: 'right' as const },
          { title: 'Diklaim', dataIndex: 'diklaim', align: 'right' as const },
          { title: 'Tersedia', dataIndex: 'tersedia', align: 'right' as const },
          { title: 'Masuk Sejak', dataIndex: 'masuk_sejak', render: formatWhen },
          {
            title: 'Umur',
            dataIndex: 'umur_jam',
            render: (value: number | null, row: BelumDiRakRow) =>
              row.merah ? <Tag color="red">{formatUmur(value)}</Tag> : formatUmur(value),
          },
          { title: 'Saran Rak', dataIndex: 'saran_rak', render: (value: string | null) => value ?? '-' },
        ]}
      />
    </div>
  )
}
