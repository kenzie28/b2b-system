import { Button, InputNumber, Space } from 'antd'
import { useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import Barcode from './Barcode.tsx'

/** Browser print of barcode labels: one per copy. */
export default function LabelPrintPage() {
  const { id = '' } = useParams()
  const [params] = useSearchParams()
  const barcode = params.get('barcode') ?? ''
  const nama = params.get('nama') ?? ''
  const [count, setCount] = useState(Math.min(Math.max(Number(params.get('n')) || 1, 1), 1000))
  return (
    <div style={{ padding: 16 }}>
      <Space className="no-print" style={{ marginBottom: 16 }}>
        Labels <InputNumber min={1} max={1000} value={count} onChange={(value) => setCount(Number(value) || 1)} />
        <Button type="primary" onClick={() => window.print()}>
          Print
        </Button>
      </Space>
      <div className="label-sheet">
        {Array.from({ length: count }, (_, index) => (
          <div className="label-item" key={index}>
            <Barcode code={barcode} height={40} module={1.5} />
            <div>{barcode}</div>
            <div>
              <strong>{id}</strong> {nama}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
