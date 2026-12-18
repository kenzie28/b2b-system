// Penjualan → Retur: SR / OR / KR / TR (owner, 2026-12-18). The admin enters a retur; the
// warehouse app counts it blind (Retur); the count moves the stock. Map: map/processes/retur-customer.md.
import { useEffect, useMemo, useState } from 'react'
import {
  App as AntApp,
  Button,
  Descriptions,
  Form,
  Input,
  InputNumber,
  Pagination,
  Popconfirm,
  Segmented,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { downloadCsv } from '../api/client.ts'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { ErrorAlert, Errors } from '../components/Errors.tsx'
import { rowLink } from '../components/rowLink.ts'
import { FileButton } from '../sales/LineGrid.tsx'
import { gridCsv } from '../sales/api.ts'
import {
  ALASAN_RETUR,
  RETUR_STATE_COLORS,
  RETUR_STATE_LABELS,
  RETUR_TYPES,
  alasanLabel,
  cancelRetur,
  createRetur,
  getRetur,
  getSumber,
  listRetur,
  listSumber,
  notaReturPath,
  previewRetur,
} from './api.ts'
import type { Retur, ReturPreview, ReturType, SumberDetail, SumberOption } from './api.ts'

const typeLabel = (code: string) => RETUR_TYPES.find((row) => row.code === code)?.label ?? code

function StateTag({ state }: { state: string }) {
  return <Tag color={RETUR_STATE_COLORS[state]}>{RETUR_STATE_LABELS[state] ?? state}</Tag>
}

function today() {
  const now = new Date()
  const offset = now.getTimezoneOffset() * 60000
  return new Date(now.getTime() - offset).toISOString().slice(0, 10)
}

export function ReturListPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const type = params.get('type') ?? ''
  const state = params.get('state') ?? ''
  const q = params.get('q') ?? ''
  const page = Number(params.get('page') ?? '1')
  const [rows, setRows] = useState<Retur[]>([])
  const [total, setTotal] = useState(0)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    listRetur({ page, type, state, q })
      .then((data) => {
        setRows(data.results)
        setTotal(data.count)
        setErrors([])
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [page, type, state, q])

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) {
        next.set(key, value)
      } else {
        next.delete(key)
      }
    }
    setParams(next)
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Retur</Typography.Title>
        <div className="toolbar">
          <Button type="primary" onClick={() => navigate(`/retur/new${type ? `?type=${type}` : ''}`)}>
            New Retur
          </Button>
        </div>
      </div>
      <div className="toolbar" style={{ marginBottom: 12 }}>
        <Segmented
          value={type}
          onChange={(value) => update({ type: String(value), page: '' })}
          options={[{ value: '', label: 'All' }, ...RETUR_TYPES.map((row) => ({ value: row.code, label: row.label }))]}
        />
        <Segmented
          value={state}
          onChange={(value) => update({ state: String(value), page: '' })}
          options={[
            { value: '', label: 'All' },
            ...Object.entries(RETUR_STATE_LABELS).map(([value, label]) => ({ value, label })),
          ]}
        />
        <Input.Search
          allowClear
          defaultValue={q}
          placeholder="Id, order, lokasi, or customer"
          style={{ maxWidth: 320 }}
          onSearch={(value) => update({ q: value.trim(), page: '' })}
        />
      </div>
      <ErrorAlert errors={errors} style={{ marginBottom: 12 }} />
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        onRow={rowLink<Retur>(navigate, (row) => `/retur/${row.id}`)}
        columns={[
          { title: 'Id', dataIndex: 'id' },
          { title: 'Type', dataIndex: 'type', render: (value: string) => <Tag>{value}</Tag> },
          { title: 'Tanggal', dataIndex: 'tanggal' },
          { title: 'Sumber', dataIndex: 'sumber' },
          { title: 'Dari', dataIndex: 'tujuan' },
          { title: 'Alasan', dataIndex: 'alasan', render: alasanLabel },
          { title: 'Diajukan', dataIndex: 'qty_diajukan', align: 'right' as const },
          { title: 'Diterima', dataIndex: 'qty_diterima', align: 'right' as const, render: (value: number | null) => value ?? '—' },
          { title: 'State', dataIndex: 'state', render: (value: string) => <StateTag state={value} /> },
          { title: 'User', dataIndex: 'user' },
        ]}
      />
      <Pagination
        style={{ marginTop: 12 }}
        current={page}
        total={total}
        pageSize={20}
        showSizeChanger={false}
        onChange={(value) => update({ page: String(value) })}
      />
    </div>
  )
}

/** Choose what the goods come back from: an order (SR / OR) or a lokasi (KR / TR) that still has something to return. */
function SumberSelect({ type, value, onChange }: { type: ReturType; value: string; onChange: (id: string) => void }) {
  const [search, setSearch] = useState('')
  const [options, setOptions] = useState<SumberOption[]>([])
  useEffect(() => {
    const timer = window.setTimeout(() => {
      listSumber(type, search)
        .then((data) => setOptions(data.results))
        .catch(() => setOptions([]))
    }, 250)
    return () => window.clearTimeout(timer)
  }, [type, search])
  const known = options.some((row) => row.id === value)
  return (
    <Select
      showSearch
      filterOption={false}
      onSearch={setSearch}
      value={value || undefined}
      placeholder={`${RETUR_TYPES.find((row) => row.code === type)?.sumber} id or name`}
      style={{ minWidth: 420 }}
      onChange={onChange}
      options={[
        ...(value && !known ? [{ value, label: value }] : []),
        ...options.map((row) => ({ value: row.id, label: `${row.id} · ${row.tujuan}${row.tanggal ? ` · ${row.tanggal}` : ''}` })),
      ]}
    />
  )
}

export function ReturFormPage() {
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [params] = useSearchParams()
  const initialType = (RETUR_TYPES.find((row) => row.code === params.get('type'))?.code ?? 'SR') as ReturType
  const [type, setType] = useState<ReturType>(initialType)
  const [sumber, setSumber] = useState(params.get('sumber') ?? '')
  const [detail, setDetail] = useState<SumberDetail | null>(null)
  const [tanggal, setTanggal] = useState(today())
  const [alasan, setAlasan] = useState<string | undefined>()
  const [keterangan, setKeterangan] = useState('')
  const [qty, setQty] = useState<Record<string, number | null>>({})
  const [errors, setErrors] = useState<RowError[]>([])
  const [preview, setPreview] = useState<ReturPreview | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setDetail(null)
    setQty({})
    setPreview(null)
    if (!sumber) {
      return
    }
    getSumber(type, sumber)
      .then((data) => {
        setDetail(data)
        setErrors([])
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [type, sumber])

  const lineRows = detail?.lines ?? []
  // Lines are sent in the order of the returnable list, so an error's index points at its row.
  const lines = useMemo(
    () => lineRows.filter((row) => qty[row.barang]).map((row) => ({ barang: row.barang, qty: String(qty[row.barang]) })),
    [lineRows, qty],
  )
  const header = () => ({ sumber, tanggal, alasan: alasan ?? '', keterangan })

  const review = async () => {
    try {
      const result = await previewRetur(type, header(), lines)
      setPreview(result)
      setErrors(result.errors)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const post = async () => {
    setBusy(true)
    try {
      const created = await createRetur(type, header(), lines)
      message.success(`${created.id} entered. The gudang counts it on the warehouse app (Retur).`)
      navigate(`/retur/${created.id}`)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  const fillCsv = async (file: File) => {
    try {
      const result = await gridCsv('retur-lines', file)
      if (result.errors.length) {
        setErrors(result.errors)
        return
      }
      const known = new Set(lineRows.map((row) => row.barang))
      const next: Record<string, number | null> = {}
      const unknown: RowError[] = []
      result.rows.forEach((row, index) => {
        if (!known.has(row.barang)) {
          unknown.push({ row: index + 1, field: 'barang', message: `${row.barang} tidak bisa diretur dari ${sumber}.`, child: null, index: null })
        } else {
          next[row.barang] = Number(row.qty) || null
        }
      })
      setErrors(unknown)
      setQty(next)
      setPreview(null)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const errorFor = (barang: string) => {
    const index = lines.findIndex((line) => line.barang === barang)
    return index < 0 ? undefined : errors.find((error) => error.index === index)?.message
  }

  return (
    <div className="page-card">
      <Typography.Title level={3}>New Retur</Typography.Title>
      <Typography.Paragraph type="secondary">
        Goods a customer sends back, undamaged. Nothing moves when you post: the gudang counts what arrives on the warehouse
        app (Retur), and only the counted units go back to the lantai.
      </Typography.Paragraph>
      <Errors errors={errors.filter((error) => error.index == null)} />
      <Form layout="vertical" style={{ maxWidth: 640 }}>
        <Form.Item label="Type">
          <Segmented
            value={type}
            onChange={(value) => {
              setType(value as ReturType)
              setSumber('')
            }}
            options={RETUR_TYPES.map((row) => ({ value: row.code, label: row.label }))}
          />
        </Form.Item>
        <Form.Item label={RETUR_TYPES.find((row) => row.code === type)?.sumber}>
          <SumberSelect type={type} value={sumber} onChange={setSumber} />
        </Form.Item>
        <Space wrap>
          <Form.Item label="Tanggal">
            <Input type="date" value={tanggal} onChange={(event) => { setTanggal(event.target.value); setPreview(null) }} />
          </Form.Item>
          <Form.Item label="Alasan">
            <Select style={{ minWidth: 180 }} value={alasan} onChange={(value) => { setAlasan(value); setPreview(null) }} options={ALASAN_RETUR} />
          </Form.Item>
        </Space>
        <Form.Item label="Keterangan">
          <Input maxLength={200} value={keterangan} onChange={(event) => { setKeterangan(event.target.value); setPreview(null) }} />
        </Form.Item>
      </Form>
      {detail && (
        <>
          <div className="toolbar" style={{ marginBottom: 8 }}>
            <Typography.Text strong>{detail.sumber.tujuan}</Typography.Text>
            <FileButton label="Fill From CSV" onFile={(file) => void fillCsv(file)} />
          </div>
          {lineRows.length === 0 ? (
            <Typography.Paragraph type="secondary">Nothing left to return from {detail.sumber.id}.</Typography.Paragraph>
          ) : (
            <Table
              size="small"
              rowKey="barang"
              pagination={false}
              dataSource={lineRows}
              scroll={{ x: 'max-content' }}
              columns={[
                { title: 'Barang', dataIndex: 'barang' },
                { title: 'Nama', dataIndex: 'nama' },
                { title: 'Bisa Diretur', dataIndex: 'bisa_diretur', align: 'right' as const },
                { title: 'Stock OUT01', dataIndex: 'stock_out01', align: 'right' as const },
                {
                  title: 'Qty Retur',
                  render: (_: unknown, row) => {
                    const message = errorFor(row.barang)
                    return (
                      <div>
                        <InputNumber
                          size="small"
                          min={0}
                          max={row.bisa_diretur}
                          precision={0}
                          value={qty[row.barang] ?? null}
                          status={message ? 'error' : undefined}
                          onChange={(value) => {
                            setQty({ ...qty, [row.barang]: value })
                            setPreview(null)
                          }}
                        />
                        {message && <div className="field-error">{message}</div>}
                      </div>
                    )
                  },
                },
                { title: 'Satuan', dataIndex: 'satuan' },
              ]}
            />
          )}
        </>
      )}
      {preview && (
        <Typography.Paragraph style={{ marginTop: 12 }}>
          {preview.can_post
            ? `${preview.lines.length} barang, ${preview.lines.reduce((total, line) => total + line.qty, 0)} units to be counted by the gudang.`
            : 'Fix the marked rows before posting.'}
        </Typography.Paragraph>
      )}
      <Space style={{ marginTop: 16 }}>
        <Button onClick={() => void review()} disabled={!sumber}>
          Review
        </Button>
        <Button type="primary" loading={busy} disabled={!preview?.can_post} onClick={() => void post()}>
          Post
        </Button>
      </Space>
    </div>
  )
}

export function ReturDetailPage() {
  const { id = '' } = useParams()
  const { message } = AntApp.useApp()
  const [retur, setRetur] = useState<Retur | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])

  useEffect(() => {
    getRetur(id)
      .then(setRetur)
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [id])

  if (!retur) {
    return (
      <div className="page-card">
        <ErrorAlert errors={errors} />
      </div>
    )
  }

  const cancel = async () => {
    try {
      setRetur(await cancelRetur(retur.id))
      message.success(`${retur.id} cancelled.`)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    }
  }

  const sumberLink =
    retur.type === 'SR' || retur.type === 'OR' ? <Link to={`/orders/${retur.sumber}`}>{retur.sumber}</Link> : retur.sumber

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>
          {retur.id} <StateTag state={retur.state} />
        </Typography.Title>
        <div className="toolbar">
          {retur.nota && (
            <Button onClick={() => void downloadCsv(notaReturPath(retur.id), `nota-retur-${retur.id}.csv`)}>Nota Retur</Button>
          )}
          {retur.can_cancel && (
            <Popconfirm title="Cancel this retur?" description="The gudang will no longer see it." onConfirm={() => void cancel()}>
              <Button danger>Cancel Retur</Button>
            </Popconfirm>
          )}
        </div>
      </div>
      <ErrorAlert errors={errors} style={{ marginBottom: 12 }} />
      <Descriptions size="small" bordered column={2}>
        <Descriptions.Item label="Type">{typeLabel(retur.type)}</Descriptions.Item>
        <Descriptions.Item label="Tanggal">{retur.tanggal}</Descriptions.Item>
        <Descriptions.Item label="Sumber">{sumberLink}</Descriptions.Item>
        <Descriptions.Item label="Dari">{retur.tujuan}</Descriptions.Item>
        <Descriptions.Item label="Alasan">{alasanLabel(retur.alasan)}</Descriptions.Item>
        <Descriptions.Item label="Keterangan">{retur.keterangan || '—'}</Descriptions.Item>
        <Descriptions.Item label="Dibuat">
          {retur.user} · {retur.dibuat.slice(0, 16).replace('T', ' ')}
        </Descriptions.Item>
        <Descriptions.Item label="Dihitung">
          {retur.penghitung
            ? `${retur.penghitung_nama || retur.penghitung}${retur.dihitung ? ` · ${retur.dihitung.slice(0, 16).replace('T', ' ')}` : ' · sedang dihitung'}`
            : '—'}
        </Descriptions.Item>
      </Descriptions>
      <Table
        style={{ marginTop: 16 }}
        size="small"
        rowKey="barang"
        pagination={false}
        dataSource={retur.lines}
        columns={[
          { title: 'Barang', dataIndex: 'barang' },
          { title: 'Nama', dataIndex: 'nama' },
          { title: 'Qty Diajukan', dataIndex: 'qty_diajukan', align: 'right' as const },
          {
            title: 'Qty Diterima',
            dataIndex: 'qty_diterima',
            align: 'right' as const,
            render: (value: number | null) => value ?? '—',
          },
          { title: 'Satuan', dataIndex: 'satuan' },
        ]}
      />
      {retur.state === 'SELESAI' && (
        <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
          The counted units went from OUT01 to the lantai (Belum di rak)
          {retur.type === 'KR' ? ' and left the konsinyasi stock' : ''}. Units that did not arrive moved nothing.
        </Typography.Paragraph>
      )}
    </div>
  )
}
