import { useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Checkbox, Form, Input, Select, Space, Typography } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { getMaster, listMasters } from '../masters/api.ts'
import type { MasterRecord, RowError } from '../masters/types.ts'
import { formatError } from '../masters/values.ts'
import LineGrid, { emptyRows } from './LineGrid.tsx'
import type { GridRow } from './LineGrid.tsx'
import { LINE_FIELDS, ORDER_TYPES, createOrder, errorsOf, getOrder, updateOrder } from './api.ts'
import type { OrderType } from './api.ts'

const ALAMAT = ['ALAMAT_KIRIM', 'ALAMAT_TOKO', 'ALAMAT_PT']

function today() {
  const now = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

export default function OrderFormPage() {
  const params = useParams()
  const editId = params.id
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [type, setType] = useState<OrderType>((params.type as OrderType) || 'SO')
  const fields = LINE_FIELDS[type]
  const customerKind = type !== 'OO'

  const [tanggal, setTanggal] = useState(today())
  const [customer, setCustomer] = useState<string | undefined>()
  const [customerOptions, setCustomerOptions] = useState<MasterRecord[]>([])
  const [lokasiOptions, setLokasiOptions] = useState<MasterRecord[]>([])
  const [lokasi, setLokasi] = useState<string | undefined>()
  const [jenisAlamat, setJenisAlamat] = useState('ALAMAT_KIRIM')
  const [wait, setWait] = useState(false)
  const [store, setStore] = useState<string | undefined>()
  const [stores, setStores] = useState<MasterRecord[]>([])
  const [rows, setRows] = useState<GridRow[]>(emptyRows(fields))
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  const searchCustomers = (q: string) => {
    listMasters('customers', { q, aktif: '1', pageSize: 50 })
      .then((data) => setCustomerOptions(data.results))
      .catch(() => undefined)
  }

  useEffect(() => {
    searchCustomers('')
    listMasters('online-stores', { pageSize: 100 })
      .then((data) => setStores(data.results))
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    if (!customer) {
      setLokasiOptions([])
      return
    }
    getMaster('customers', customer)
      .then((record) => setLokasiOptions((record.lokasi as MasterRecord[]) ?? []))
      .catch(() => setLokasiOptions([]))
  }, [customer])

  useEffect(() => {
    if (!editId) {
      return
    }
    getOrder(editId)
      .then((order) => {
        setType(order.type)
        setTanggal(order.tanggal)
        if (order.type === 'OO') {
          setStore(order.online_store)
        } else {
          setCustomer(order.customer)
          setLokasi(String(order.customer_lokasi))
          setJenisAlamat(order.jenis_alamat ?? 'ALAMAT_KIRIM')
          setWait(Boolean(order.min_qty_ditunggu))
        }
        setRows(
          order.lines.map((line) =>
            Object.fromEntries(
              LINE_FIELDS[order.type].map((name) => [name, String((line as unknown as Record<string, unknown>)[name] ?? '')]),
            ),
          ),
        )
      })
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [editId])

  const save = async () => {
    setBusy(true)
    setErrors([])
    const header = customerKind
      ? { tanggal, customer_lokasi: lokasi ?? '', jenis_alamat: jenisAlamat, min_qty_ditunggu: wait ? '1' : '0' }
      : { tanggal, online_store: store ?? '' }
    try {
      const order = editId ? await updateOrder(editId, header, rows) : await createOrder(type, header, rows)
      message.success(editId ? 'Order saved.' : `Order ${order.id} created.`)
      navigate(`/orders/${order.id}`)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  const label = ORDER_TYPES.find((item) => item.code === type)?.label
  const headerErrors = errors.filter((error) => error.index == null)

  return (
    <div className="page-card">
      <Typography.Title level={3}>
        {editId ? `Edit ${editId}` : `New ${label}`}
      </Typography.Title>
      {headerErrors.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          title="Order tidak disimpan"
          description={
            <ul className="error-list">
              {headerErrors.map((error, index) => (
                <li key={index}>{formatError(error)}</li>
              ))}
            </ul>
          }
        />
      )}
      <Form layout="vertical" style={{ maxWidth: 720 }}>
        <Form.Item label="Tanggal">
          <Input type="date" value={tanggal} onChange={(event) => setTanggal(event.target.value)} />
        </Form.Item>
        {customerKind ? (
          <>
            <Form.Item label="Customer">
              <Select
                showSearch
                filterOption={false}
                value={customer}
                onSearch={searchCustomers}
                onChange={(value: string) => {
                  setCustomer(value)
                  setLokasi(undefined)
                }}
                options={customerOptions.map((item) => ({ value: String(item.id), label: `${item.id} · ${item.nama}` }))}
              />
            </Form.Item>
            <Form.Item label="Lokasi customer">
              <Select
                value={lokasi}
                onChange={setLokasi}
                options={lokasiOptions.map((item) => ({
                  value: String(item.id),
                  label: `${item.id} · ${item.nama_pic} · ${item.alamat_kirim}`,
                }))}
              />
            </Form.Item>
            <Form.Item label="Jenis alamat">
              <Select value={jenisAlamat} onChange={setJenisAlamat} options={ALAMAT.map((value) => ({ value, label: value }))} />
            </Form.Item>
            <Form.Item>
              <Checkbox checked={wait} onChange={(event) => setWait(event.target.checked)}>
                min_qty_ditunggu (wait for min qty instead of removing short lines)
              </Checkbox>
            </Form.Item>
          </>
        ) : (
          <Form.Item label="Online store">
            <Select
              value={store}
              onChange={setStore}
              options={stores.map((item) => ({ value: String(item.id), label: `${item.id} · ${item.name} (${item.platform})` }))}
            />
          </Form.Item>
        )}
      </Form>
      <Typography.Title level={5}>Lines</Typography.Title>
      <LineGrid
        fields={fields}
        rows={rows}
        onChange={setRows}
        grid={`order-lines-${type}`}
        errors={errors}
        onCsvErrors={setErrors}
      />
      <Space style={{ marginTop: 16 }}>
        <Button type="primary" loading={busy} onClick={() => void save()}>
          Save
        </Button>
        <Button onClick={() => navigate(editId ? `/orders/${editId}` : '/orders')}>Cancel</Button>
      </Space>
    </div>
  )
}
