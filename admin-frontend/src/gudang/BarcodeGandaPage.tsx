import { useEffect, useState } from 'react'
import { Table, Tag, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors } from '../components/Errors.tsx'
import { barcodeGanda } from './api.ts'
import type { GandaGroup } from './api.ts'

interface Row {
  key: string
  barcode: string
  first: boolean
  span: number
  id: string
  nama: string
  aktif: boolean
  stock: number
  tanggal_terakhir_datang: string | null
}

/** Every barcode that more than one barang has. */
export default function BarcodeGandaPage() {
  const [groups, setGroups] = useState<GandaGroup[]>([])
  const [errors, setErrors] = useState<RowError[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    barcodeGanda()
      .then(setGroups)
      .catch((error: unknown) => setErrors(errorsOf(error)))
      .finally(() => setLoading(false))
  }, [])

  const rows: Row[] = groups.flatMap((group) =>
    group.barang.map((barang, index) => ({
      key: `${group.barcode}-${barang.id}`,
      barcode: group.barcode,
      first: index === 0,
      span: group.barang.length,
      ...barang,
    })),
  )

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Barcode Ganda</Typography.Title>
      </div>
      <Typography.Paragraph type="secondary">
        {groups.length} barcode(s) shared by more than one barang. A scan of these asks which barang is meant. Give
        all but one of them a new barcode with Cetak Barcode.
      </Typography.Paragraph>
      <Errors errors={errors} />
      <Table
        size="small"
        rowKey="key"
        loading={loading}
        dataSource={rows}
        pagination={false}
        scroll={{ x: 'max-content' }}
        columns={[
          {
            title: 'Barcode',
            dataIndex: 'barcode',
            onCell: (row: Row) => ({ rowSpan: row.first ? row.span : 0 }),
          },
          { title: 'Barang', render: (_: unknown, row: Row) => `${row.id} · ${row.nama}` },
          { title: 'Aktif', dataIndex: 'aktif', render: (value: boolean) => (value ? 'Yes' : <Tag>No</Tag>) },
          { title: 'Stock In Warehouse', dataIndex: 'stock', align: 'right' as const },
          { title: 'Terakhir Datang', dataIndex: 'tanggal_terakhir_datang', render: (value: string | null) => value ?? '-' },
          { title: '', render: (_: unknown, row: Row) => <Link to={`/cetak-barcode/${row.id}`}>Cetak Barcode</Link> },
        ]}
      />
    </div>
  )
}
