import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { Alert, App as AntApp, Button, Card, Checkbox, Form, Input, Space, Table, Tag, Typography } from 'antd'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { useAuth } from '../auth/AuthContext.tsx'
import { ErrorAlert } from '../components/Errors.tsx'
import ListCsvModal from './ListCsvModal.tsx'
import type { ListCsv } from './ListCsvModal.tsx'
import {
  AKSES_GUDANG_TEMPLATE,
  getAkses,
  getAksesGudang,
  getOpnamePassword,
  getSaranDismiss,
  lookupKaryawan,
  readAksesGudangCsv,
  saveAkses,
  saveAksesGudang,
  saveSaranDismiss,
  setOpnamePassword,
} from './api.ts'
import type { Akses, AksesGudang, AksesRow, AksesRowInput, CsvPerson, Person, SaranDismiss } from './api.ts'
import { AKSES_GUDANG_EXAMPLE } from './csvExamples.ts'

type Draft = {
  key: string
  karyawan_id: string
  keterangan: string
  nama: string
  aktif?: boolean | null
  di_hrd?: boolean | null
  picker?: boolean
  checker?: boolean
  retur?: boolean
}

/** A tick per row, saved with the list (the warehouse app list: Picker, Checker, Retur). */
type Flag = { key: 'picker' | 'checker' | 'retur'; title: string }

/** Name plus what HRD says about the id. */
function PersonName({ person }: { person: Pick<Draft, 'nama' | 'aktif' | 'di_hrd'> }) {
  if (person.di_hrd === false) {
    return <Tag color="red">Not Found In HRD</Tag>
  }
  return (
    <Space size={4}>
      {person.nama || <Typography.Text type="secondary">Unknown</Typography.Text>}
      {person.aktif === false && <Tag color="orange">Left</Tag>}
    </Space>
  )
}

let nextKey = 0
const newKey = () => `row-${nextKey++}`

function Errors({ errors }: { errors: RowError[] }) {
  return <ErrorAlert errors={errors} style={{ marginBottom: 12 }} />
}

function OpnamePasswordCard() {
  const { message } = AntApp.useApp()
  const [status, setStatus] = useState<{ password_set: boolean; diubah: string | null } | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)
  const [form] = Form.useForm<{ password: string; ulangi: string }>()

  useEffect(() => {
    getOpnamePassword()
      .then(setStatus)
      .catch((error: unknown) => setErrors(errorsOf(error)))
  }, [])

  const save = async (values: { password: string; ulangi: string }) => {
    setBusy(true)
    setErrors([])
    try {
      setStatus(await setOpnamePassword(values.password ?? '', values.ulangi ?? ''))
      form.resetFields()
      message.success('Opname password saved.')
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card size="small" title="Tugas Opname Password" style={{ marginBottom: 16 }}>
      <Typography.Paragraph type="secondary">
        {status?.password_set
          ? `A password is set (last changed ${status.diubah?.slice(0, 16).replace('T', ' ')}). Saving a new one replaces it.`
          : 'No password is set yet, so nobody can open the Opname module.'}
      </Typography.Paragraph>
      <Errors errors={errors} />
      <Form form={form} layout="inline" onFinish={(values) => void save(values)}>
        <Form.Item name="password" label="New Password">
          <Input.Password autoComplete="new-password" style={{ width: 200 }} />
        </Form.Item>
        <Form.Item name="ulangi" label="Repeat Password">
          <Input.Password autoComplete="new-password" style={{ width: 200 }} />
        </Form.Item>
        <Form.Item>
          <Button type="primary" htmlType="submit" loading={busy}>
            Save Password
          </Button>
        </Form.Item>
      </Form>
    </Card>
  )
}

/** An editable list of karyawan ids with keterangan (and ``flags`` ticks), saved as a whole
 * (AksesB2B, AksesGudang, SaranDismissAkses). ``csv``: people can also be read from a CSV file. */
function KaryawanListCard<T extends { rows: AksesRow[] }>({
  title,
  intro,
  load,
  store,
  always,
  savedMessage,
  flags = [],
  csv,
}: {
  title: string
  intro: ReactNode
  load: () => Promise<T>
  store: (rows: AksesRowInput[]) => Promise<T>
  always: (data: T) => ReactNode
  savedMessage: string
  flags?: Flag[]
  csv?: ListCsv
}) {
  const { message } = AntApp.useApp()
  const [csvOpen, setCsvOpen] = useState(false)
  const [akses, setAkses] = useState<T | null>(null)
  const [rows, setRows] = useState<Draft[]>([])
  const [paste, setPaste] = useState('')
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  const apply = (data: T) => {
    setAkses(data)
    setRows(data.rows.map((row) => ({ ...row, key: newKey() })))
  }

  useEffect(() => {
    load()
      .then(apply)
      .catch((error: unknown) => setErrors(errorsOf(error)))
    // load is fixed per card
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const update = (key: string, changes: Partial<Draft>) =>
    setRows((current) => current.map((row) => (row.key === key ? { ...row, ...changes } : row)))

  const addPasted = () => {
    const known = new Set(rows.map((row) => row.karyawan_id))
    const ids = paste
      .split(/[\s,;]+/)
      .map((value) => value.trim())
      .filter((value) => value && !known.has(value))
    const added = [...new Set(ids)]
    setRows((current) => [...current, ...added.map((id) => ({ key: newKey(), karyawan_id: id, keterangan: '', nama: '' }))])
    setPaste('')
    void fillNames(added)
  }

  /** People from a CSV: a new id is added, one already listed takes the file's ticks. Nobody is removed. */
  const addFromCsv = (people: CsvPerson[]) => {
    const ticks = (person: CsvPerson) => Object.fromEntries(flags.map((flag) => [flag.key, person[flag.key] === true]))
    const byId = new Map(people.map((person) => [person.karyawan_id, person]))
    const known = new Set(rows.map((row) => row.karyawan_id.trim()))
    const added = people.filter((person) => !known.has(person.karyawan_id))
    setRows([
      ...rows.map((row) => {
        const person = byId.get(row.karyawan_id.trim())
        return person ? { ...row, ...ticks(person) } : row
      }),
      ...added.map((person) => ({ key: newKey(), karyawan_id: person.karyawan_id, keterangan: '', nama: '', ...ticks(person) })),
    ])
    setCsvOpen(false)
    void fillNames(added.map((person) => person.karyawan_id))
    message.info(`${added.length} added, ${people.length - added.length} already listed. Check the list, then press Save List.`)
  }

  const fillNames = async (ids: string[]) => {
    const wanted = ids.filter((id) => /^\d{7}$/.test(id))
    if (!wanted.length) {
      return
    }
    try {
      const found = new Map((await lookupKaryawan(wanted)).karyawan.map((person: Person) => [person.karyawan_id, person]))
      setRows((current) =>
        current.map((row) => {
          const person = found.get(row.karyawan_id)
          return person ? { ...row, nama: person.nama, aktif: person.aktif, di_hrd: person.di_hrd } : row
        }),
      )
    } catch {
      // Names are a convenience; saving still works without them.
    }
  }

  const save = async () => {
    setBusy(true)
    setErrors([])
    try {
      apply(
        await store(
          rows.map((row) => ({
            karyawan_id: row.karyawan_id.trim(),
            keterangan: row.keterangan.trim(),
            ...Object.fromEntries(flags.map((flag) => [flag.key, row[flag.key] === true])),
          })),
        ),
      )
      message.success(savedMessage)
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card size="small" title={title} style={{ marginBottom: 16 }}>
      <Typography.Paragraph type="secondary">{intro}</Typography.Paragraph>
      {akses && (
        <Space wrap style={{ marginBottom: 12 }}>
          <span>Always allowed:</span>
          {always(akses)}
        </Space>
      )}
      <Errors errors={errors} />
      <Space.Compact style={{ width: '100%', maxWidth: 560, marginBottom: 12 }}>
        <Input
          value={paste}
          placeholder="Paste or type karyawan ids, separated by spaces, commas or new lines"
          onChange={(event) => setPaste(event.target.value)}
          onPressEnter={addPasted}
        />
        <Button onClick={addPasted}>Add To List</Button>
      </Space.Compact>
      {csv && (
        <>
          <Button style={{ marginLeft: 8, marginBottom: 12 }} onClick={() => setCsvOpen(true)}>
            Upload CSV
          </Button>
          <ListCsvModal csv={csv} open={csvOpen} onClose={() => setCsvOpen(false)} onRows={addFromCsv} />
        </>
      )}
      <Table
        size="small"
        rowKey="key"
        pagination={false}
        dataSource={rows}
        locale={{ emptyText: 'Nobody added here yet.' }}
        columns={[
          { title: '#', width: 40, render: (_: unknown, __: Draft, index: number) => index + 1 },
          {
            title: 'Karyawan Id',
            render: (_: unknown, row: Draft) => (
              <Input
                size="small"
                style={{ width: 120 }}
                maxLength={7}
                value={row.karyawan_id}
                onChange={(event) => update(row.key, { karyawan_id: event.target.value, nama: '', aktif: undefined, di_hrd: undefined })}
                onBlur={() => void fillNames([row.karyawan_id])}
              />
            ),
          },
          { title: 'Nama (From HRD)', render: (_: unknown, row: Draft) => <PersonName person={row} /> },
          ...flags.map((flag) => ({
            title: flag.title,
            width: 80,
            align: 'center' as const,
            render: (_: unknown, row: Draft) => (
              <Checkbox
                aria-label={`${flag.title} ${row.karyawan_id}`}
                checked={row[flag.key] === true}
                onChange={(event) => update(row.key, { [flag.key]: event.target.checked })}
              />
            ),
          })),
          {
            title: 'Keterangan',
            render: (_: unknown, row: Draft) => (
              <Input
                size="small"
                style={{ width: 240 }}
                value={row.keterangan}
                onChange={(event) => update(row.key, { keterangan: event.target.value })}
              />
            ),
          },
          {
            title: '',
            width: 90,
            render: (_: unknown, row: Draft) => (
              <Button size="small" danger onClick={() => setRows((current) => current.filter((item) => item.key !== row.key))}>
                Remove
              </Button>
            ),
          },
        ]}
      />
      <Space style={{ marginTop: 12 }}>
        <Button onClick={() => setRows((current) => [...current, { key: newKey(), karyawan_id: '', keterangan: '', nama: '' }])}>
          Add Row
        </Button>
        <Button type="primary" loading={busy} onClick={() => void save()}>
          Save List
        </Button>
      </Space>
    </Card>
  )
}

export default function SystemControlsPage() {
  const { user } = useAuth()
  if (!user?.is_system_admin) {
    return (
      <div className="page-card">
        <Alert type="error" showIcon title="Only the system admin can open System Controls." />
      </div>
    )
  }
  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>System Controls</Typography.Title>
      </div>
      <OpnamePasswordCard />
      <KaryawanListCard<Akses>
        title="Employees Allowed To Use The B2B System"
        intro="Only these karyawan ids can sign in. Names come from HRD. Removing someone signs them out the next time their page loads."
        load={getAkses}
        store={saveAkses}
        savedMessage="Allowed employees saved."
        always={(akses) => (
          <>
            <Tag color="blue">
              {akses.system_admin.karyawan_id} {akses.system_admin.nama || ''} (System Admin)
            </Tag>
            {akses.env.map((person) => (
              <Tag key={person.karyawan_id}>
                {person.karyawan_id} {person.nama} (docker/.env)
              </Tag>
            ))}
          </>
        )}
      />
      <KaryawanListCard<AksesGudang>
        title="Employees Allowed To Use The Warehouse App"
        intro="Only these karyawan ids can sign in to the warehouse app on their phone. Tick Picker, Checker and Retur for the modules each person may use; a new row starts with none of them. Anyone on the list can do Opname on the rak given to them in Tugas Opname. It is a separate list: being here does not open the B2B System, and being allowed in the B2B System does not open the warehouse app. Removing someone signs them out of the warehouse app the next time it loads; a change of ticks applies at their next tap. Upload CSV (id_karyawan, picker, checker, retur; retur may be left out) adds people from a file; press Save List to keep them."
        load={getAksesGudang}
        store={saveAksesGudang}
        savedMessage="Warehouse app list saved."
        flags={[
          { key: 'picker', title: 'Picker' },
          { key: 'checker', title: 'Checker' },
          { key: 'retur', title: 'Retur' },
        ]}
        csv={{
          title: 'Upload The Warehouse App List',
          read: readAksesGudangCsv,
          template: AKSES_GUDANG_TEMPLATE,
          templateName: 'akses-gudang.csv',
          example: AKSES_GUDANG_EXAMPLE,
        }}
        always={(data) => (
          <Tag color="blue">
            {data.system_admin.karyawan_id} {data.system_admin.nama || ''} (System Admin, every module)
          </Tag>
        )}
      />
      <KaryawanListCard<SaranDismiss>
        title="Employees Allowed To Dismiss Saran Purchase Order"
        intro="Only these karyawan ids can dismiss a Saran Purchase Order (Pembelian → Saran Purchase Order). A dismissed saran is never deleted: it stays under Dismissed with who, when and why. They must also be allowed to sign in."
        load={getSaranDismiss}
        store={saveSaranDismiss}
        savedMessage="Dismiss list saved."
        always={(data) => (
          <Tag color="blue">
            {data.system_admin.karyawan_id} {data.system_admin.nama || ''} (System Admin)
          </Tag>
        )}
      />
    </div>
  )
}
