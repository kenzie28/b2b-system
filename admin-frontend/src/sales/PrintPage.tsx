import { useEffect, useState } from 'react'
import { Alert, Button } from 'antd'
import { useParams } from 'react-router-dom'
import { errorsOf } from '../api/errors.ts'
import { woGet } from './api.ts'

interface PrintLine {
  barang: string
  nama: string
  satuan: string
  qty: number
}

interface PrintData {
  surat_jalan: string
  tanggal_surat_jalan: string
  order: string
  type: string
  work_order: string
  tanggal_order: string
  tanggal_cetak: string
  lines: PrintLine[]
  lines_tidak_ditemukan: PrintLine[]
  customer?: string
  customer_nama?: string
  jenis_alamat?: string
  alamat?: string
  nama_pic?: string
  no_hp?: string
  online_store?: string
  online_store_name?: string
  platform?: string
}

function Lines({ lines }: { lines: PrintLine[] }) {
  return (
    <table className="print-table">
      <thead>
        <tr>
          <th>Barang</th>
          <th>Nama</th>
          <th>Satuan</th>
          <th>Qty</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((line) => (
          <tr key={line.barang}>
            <td>{line.barang}</td>
            <td>{line.nama}</td>
            <td>{line.satuan}</td>
            <td style={{ textAlign: 'right' }}>{line.qty}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function PrintPage() {
  const { id = '' } = useParams()
  const [data, setData] = useState<PrintData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    woGet<PrintData>(id, 'print')
      .then(setData)
      .catch((err: unknown) => setError(errorsOf(err)[0].message))
  }, [id])

  if (error) {
    return <Alert type="error" showIcon title={error} style={{ margin: 24 }} />
  }
  if (!data) {
    return null
  }
  return (
    <div className="print-page">
      <div className="no-print" style={{ marginBottom: 16 }}>
        <Button type="primary" onClick={() => window.print()}>
          Print
        </Button>
      </div>
      <h2>Surat Jalan</h2>
      <table className="print-meta">
        <tbody>
          <tr><td>No. Surat Jalan</td><td>{data.surat_jalan}</td></tr>
          <tr><td>Tanggal Surat Jalan</td><td>{data.tanggal_surat_jalan}</td></tr>
          <tr><td>Order</td><td>{data.order} ({data.type})</td></tr>
          <tr><td>Work Order</td><td>{data.work_order}</td></tr>
          <tr><td>Tanggal Order</td><td>{data.tanggal_order}</td></tr>
          <tr><td>Tanggal Cetak</td><td>{data.tanggal_cetak}</td></tr>
          {data.type === 'OO' ? (
            <tr><td>Online Store</td><td>{data.online_store} · {data.online_store_name} ({data.platform})</td></tr>
          ) : (
            <>
              <tr><td>Customer</td><td>{data.customer} · {data.customer_nama}</td></tr>
              <tr><td>Alamat ({data.jenis_alamat})</td><td style={{ whiteSpace: 'pre-wrap' }}>{data.alamat}</td></tr>
              <tr><td>PIC</td><td>{data.nama_pic} {data.no_hp}</td></tr>
            </>
          )}
        </tbody>
      </table>
      <Lines lines={data.lines} />
      {data.lines_tidak_ditemukan.length > 0 && (
        <>
          <h4>Tidak Ditemukan</h4>
          <Lines lines={data.lines_tidak_ditemukan} />
        </>
      )}
      <div className="print-signatures">
        <div>Pengirim</div>
        <div>Penerima</div>
      </div>
    </div>
  )
}
