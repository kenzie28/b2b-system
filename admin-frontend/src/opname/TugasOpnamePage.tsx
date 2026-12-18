import { useEffect, useMemo, useState } from 'react'
import { Alert, App as AntApp, AutoComplete, Button, DatePicker, Space, Switch, Table, Tag, Typography } from 'antd'
import dayjs, { type Dayjs } from 'dayjs'
import { downloadCsv } from '../api/client.ts'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors, lineError } from '../components/Errors.tsx'
import SalesCsvModal from '../sales/SalesCsvModal.tsx'
import { reportLocked } from './OpnameGate.tsx'
import { getTugas, listKaryawan, salinTugas, saveTugas } from './api.ts'
import type { TugasMonth, TugasRow } from './api.ts'
import { TUGAS_OPNAME_EXAMPLE } from './csvExamples.ts'

/** Tugas Opname: for one month, who counts each rak (rak only since 2026-12-17; an older month may still list the floor). The count is on the warehouse app. */
export default function TugasOpnamePage() {
  const { message } = AntApp.useApp()
  const [month, setMonth] = useState<Dayjs>(dayjs().startOf('month'))
  const [data, setData] = useState<TugasMonth | null>(null)
  const [edits, setEdits] = useState<Record<string, string>>({})
  const [selected, setSelected] = useState<string[]>([])
  const [bulk, setBulk] = useState('')
  const [onlyEmpty, setOnlyEmpty] = useState(false)
  const [karyawan, setKaryawan] = useState<{ karyawan_id: string; nama: string }[]>([])
  const [errors, setErrors] = useState<RowError[]>([])
  const [saving, setSaving] = useState(false)
  const [csvOpen, setCsvOpen] = useState(false)
  const periode = month.format('YYYY-MM')

  const fail = (error: unknown) => {
    reportLocked(error)
    setErrors(errorsOf(error))
  }

  const load = () => {
    setErrors([])
    getTugas(periode)
      .then((next) => {
        setData(next)
        setEdits({})
        setSelected([])
      })
      .catch(fail)
  }

  useEffect(load, [periode]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    listKaryawan().then(setKaryawan).catch(() => setKaryawan([]))
  }, [])

  const names = useMemo(() => Object.fromEntries(karyawan.map((row) => [row.karyawan_id, row.nama])), [karyawan])
  const options = karyawan.map((row) => ({ value: row.karyawan_id, label: `${row.karyawan_id} · ${row.nama || '?'}` }))
  const valueOf = (row: TugasRow) => edits[row.lokasi] ?? row.karyawan_id
  const changed = data ? data.rows.filter((row) => edits[row.lokasi] !== undefined && edits[row.lokasi] !== row.karyawan_id) : []
  const rows = (data?.rows ?? []).filter((row) => !onlyEmpty || !valueOf(row))
  const editable = Boolean(data?.editable)

  const save = async () => {
    setSaving(true)
    setErrors([])
    try {
      const sent = changed.map((row) => ({ lokasi: row.lokasi, karyawan_id: edits[row.lokasi] }))
      const next = await saveTugas(periode, sent)
      setData(next)
      setEdits({})
      message.success(`${sent.length} row(s) saved.`)
    } catch (error: unknown) {
      fail(error)
    } finally {
      setSaving(false)
    }
  }

  const salin = async () => {
    try {
      const next = await salinTugas(periode)
      setData(next)
      setEdits({})
      message.success(`${next.disalin ?? 0} assignment(s) copied from last month.`)
    } catch (error: unknown) {
      fail(error)
    }
  }

  const applyBulk = () => {
    setEdits((current) => ({ ...current, ...Object.fromEntries(selected.map((lokasi) => [lokasi, bulk])) }))
    setSelected([])
  }

  // Row errors come back indexed by the rows we sent.
  const errorFor = (lokasi: string) => {
    const index = changed.findIndex((row) => row.lokasi === lokasi)
    return index >= 0 ? lineError(errors, index, 'karyawan_id') ?? lineError(errors, index, 'lokasi') : undefined
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Tugas Opname</Typography.Title>
      </div>
      <Space wrap style={{ marginBottom: 12 }}>
        <span>Month</span>
        <DatePicker picker="month" allowClear={false} value={month} onChange={(value) => value && setMonth(value.startOf('month'))} />
        <Switch checked={onlyEmpty} onChange={setOnlyEmpty} /> Unassigned only
        <Button disabled={!editable} onClick={() => void salin()}>
          Salin Dari Bulan Lalu
        </Button>
        <Button disabled={!editable} onClick={() => setCsvOpen(true)}>
          Upload CSV
        </Button>
        <Button onClick={() => void downloadCsv(`/api/opname/tugas/download/?periode=${periode}`, `tugas-opname-${periode}.csv`).catch(fail)}>
          Download CSV
        </Button>
      </Space>
      {data && !editable ? (
        <Alert type="info" showIcon style={{ marginBottom: 12 }} title="This month has passed and is read only." />
      ) : null}
      {editable ? (
        <Space wrap style={{ marginBottom: 12 }}>
          <AutoComplete
            placeholder="Karyawan id for selected rows"
            value={bulk}
            options={options}
            onChange={(value: string) => setBulk(value.trim())}
            style={{ width: 260 }}
            filterOption={(input, option) => String(option?.label ?? '').toLowerCase().includes(input.toLowerCase())}
          />
          <Button disabled={!selected.length} onClick={applyBulk}>
            Assign to {selected.length} selected
          </Button>
          <Button type="primary" loading={saving} disabled={!changed.length} onClick={() => void save()}>
            Save ({changed.length})
          </Button>
        </Space>
      ) : null}
      <Errors errors={errors.filter((error) => error.index === null)} />
      <Table
        size="small"
        rowKey="lokasi"
        dataSource={rows}
        pagination={{ pageSize: 100 }}
        scroll={{ x: 'max-content' }}
        rowSelection={editable ? { selectedRowKeys: selected, onChange: (keys) => setSelected(keys as string[]), getCheckboxProps: (row) => ({ disabled: !row.aktif }) } : undefined}
        rowClassName={(row) => (row.aktif ? '' : 'row-inactive')}
        columns={[
          {
            title: 'Lokasi',
            render: (_: unknown, row: TugasRow) => (
              <span style={{ opacity: row.aktif ? 1 : 0.5 }}>
                {row.lokasi} · {row.lokasi_nama} {row.tipe === 'LANTAI' ? <Tag>Lantai</Tag> : null}
                {row.aktif ? null : <Tag>Inactive</Tag>}
              </span>
            ),
          },
          {
            title: 'Karyawan Id',
            render: (_: unknown, row: TugasRow) =>
              editable && (row.aktif || row.karyawan_id) ? (
                <AutoComplete
                  allowClear
                  value={valueOf(row)}
                  options={options}
                  status={errorFor(row.lokasi) ? 'error' : undefined}
                  onChange={(value: string) => setEdits((current) => ({ ...current, [row.lokasi]: (value ?? '').trim() }))}
                  style={{ width: 200 }}
                  filterOption={(input, option) => String(option?.label ?? '').toLowerCase().includes(input.toLowerCase())}
                />
              ) : (
                row.karyawan_id || '-'
              ),
          },
          {
            title: 'Nama',
            render: (_: unknown, row: TugasRow) => {
              const id = valueOf(row)
              return id ? names[id] || (id === row.karyawan_id ? row.karyawan_nama : '') || '?' : '-'
            },
          },
          { title: 'Diubah Oleh', dataIndex: 'diubah_oleh', render: (value: string) => value || '-' },
          { title: 'Diubah', dataIndex: 'diubah', render: (value: string | null) => (value ? value.slice(0, 16).replace('T', ' ') : '-') },
          { title: '', render: (_: unknown, row: TugasRow) => <Typography.Text type="danger">{errorFor(row.lokasi)}</Typography.Text> },
        ]}
      />
      <SalesCsvModal
        open={csvOpen}
        title={`Upload Tugas Opname for ${periode}`}
        base="/api/opname/tugas"
        query={`?periode=${periode}`}
        templateName="tugas-opname.csv"
        example={TUGAS_OPNAME_EXAMPLE}
        onClose={() => setCsvOpen(false)}
        onDone={(created) => {
          setCsvOpen(false)
          message.success(`${created.length} row(s) written.`)
          load()
        }}
      />
    </div>
  )
}
