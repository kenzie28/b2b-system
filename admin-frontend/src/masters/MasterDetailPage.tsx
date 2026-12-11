import { useEffect, useState } from 'react'
import { Alert, Button, Form, Modal, Select, Space, Table, Typography } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { addChildren, errorsOf, getMaster, updateMaster } from './api.ts'
import { MasterField } from './fields.tsx'
import { useMaster, useSchema } from './schema.tsx'
import type { ChildSpec, MasterRecord, RowError } from './types.ts'
import { defaultValues, formatError, payloadFrom, recordToForm } from './values.ts'
import { titleCase } from '../titleCase.ts'

function show(value: unknown): string {
  if (value == null || value === '') {
    return '—'
  }
  if (typeof value === 'boolean') {
    return value ? 'Yes' : 'No'
  }
  return String(value)
}

export default function MasterDetailPage({ masterPath }: { masterPath: string }) {
  const master = useMaster(masterPath)
  const schema = useSchema()
  const navigate = useNavigate()
  const params = useParams()
  const id = params.id ?? ''
  const [form] = Form.useForm()
  const [record, setRecord] = useState<MasterRecord | null>(null)
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)
  const [missing, setMissing] = useState(false)

  const load = () => {
    if (!master || !id) {
      return
    }
    setMissing(false)
    getMaster(master.path, id)
      .then((next) => {
        setRecord(next)
        const formValues = recordToForm(master.columns, next)
        if (master.key === 'supplier' || master.key === 'customer') {
          formValues.default_pic = next.default_pic ?? undefined
        }
        form.setFieldsValue(formValues)
      })
      .catch((error: unknown) => {
        const parsed = errorsOf(error)
        if (parsed.some((item) => item.message === 'Tidak ditemukan.') || parsed[0]?.message.includes('404')) {
          setMissing(true)
        }
        setErrors(parsed)
      })
  }

  useEffect(() => {
    load()
    // Reload when the route id changes. load closes over the current master.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [master, id])

  if (!master) {
    return <Alert type="error" showIcon title="Unknown master." />
  }
  if (missing) {
    return <Alert type="error" showIcon title="Tidak ditemukan." />
  }

  const save = async (values: Record<string, unknown>) => {
    setBusy(true)
    setErrors([])
    try {
      const payload = payloadFrom(
        master.columns,
        values,
        master.columns.filter((column) => column.immutable || column.locked_after_create).map((column) => column.name),
      )
      if (master.key === 'supplier' || master.key === 'customer') {
        payload.default_pic = values.default_pic ?? null
      }
      const next = await updateMaster(master.path, id, payload)
      setRecord(next)
      const formValues = recordToForm(master.columns, next)
      if (master.key === 'supplier' || master.key === 'customer') {
        formValues.default_pic = next.default_pic ?? undefined
      }
      form.setFieldsValue(formValues)
    } catch (error: unknown) {
      const next = errorsOf(error)
      setErrors(next)
      form.setFields(
        next
          .filter((item) => item.field && !item.child)
          .map((item) => ({ name: [item.field as string], errors: [item.message] })),
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>
          {master.label} {id}
        </Typography.Title>
        <Button onClick={() => navigate(`/${master.path}`)}>Back</Button>
      </div>
      {errors.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          title="Could Not Save"
          description={
            <ul className="error-list">
              {errors.map((error, index) => (
                <li key={index}>{formatError(error)}</li>
              ))}
            </ul>
          }
        />
      )}
      <Form form={form} layout="vertical" onFinish={(values) => void save(values as Record<string, unknown>)}>
        {master.columns.map((column) => (
          <MasterField
            key={column.name}
            column={column}
            disabled={column.immutable || column.locked_after_create}
          />
        ))}
        {(master.key === 'supplier' || master.key === 'customer') && (
          <Form.Item name="default_pic" label="Default PIC">
            <Select
              allowClear={((record?.pics as MasterRecord[] | undefined) ?? []).length === 0}
              placeholder="Select default PIC"
              options={((record?.pics as MasterRecord[] | undefined) ?? []).map((pic) => ({
                value: pic.id as number,
                label: pic.no_hp ? `${String(pic.nama)} (${String(pic.no_hp)})` : String(pic.nama),
              }))}
            />
          </Form.Item>
        )}
        <Button type="primary" htmlType="submit" loading={busy}>
          Save
        </Button>
      </Form>
      {master.key === 'barang' && record && (
        <div className="child-section">
          <Typography.Title level={5}>Supplier Terakhir</Typography.Title>
          <p>{show(record.supplier_terakhir)}</p>
          <Typography.Title level={5}>Supplier History</Typography.Title>
          <Table
            size="small"
            rowKey="supplier"
            pagination={false}
            dataSource={(record.supplier_history as Array<Record<string, unknown>> | undefined) ?? []}
            columns={['supplier', 'tanggal_pertama', 'tanggal_terakhir', 'hrg_beli_terakhir'].map((name) => ({
              title: titleCase(name),
              dataIndex: name,
              render: (value: unknown) => show(value),
            }))}
          />
        </div>
      )}
      {master.children.map((child) => (
        <ChildTable
          key={child.key}
          child={child}
          parentPath={master.path}
          parentId={id}
          today={schema.today}
          rows={(record?.[child.form_key] as MasterRecord[] | undefined) ?? []}
          onChanged={load}
        />
      ))}
    </div>
  )
}

function ChildTable({
  child,
  parentPath,
  parentId,
  today,
  rows,
  onChanged,
}: {
  child: ChildSpec
  parentPath: string
  parentId: string
  today: string
  rows: MasterRecord[]
  onChanged: () => void
}) {
  const columns = child.columns.filter((column) => column.name !== child.parent_field)
  const [draft, setDraft] = useState<{ mode: 'create' | 'edit' | 'copy'; record?: MasterRecord } | null>(null)
  const [form] = Form.useForm()
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!draft) {
      return
    }
    const editable = child.columns.filter((column) => column.name !== child.parent_field)
    if (draft.mode === 'create') {
      form.setFieldsValue(defaultValues(editable, today))
      return
    }
    form.setFieldsValue(recordToForm(child.columns, draft.record ?? {}))
  }, [draft, form, child, today])

  const save = async (values: Record<string, unknown>) => {
    const payload = payloadFrom(child.columns, values, [child.parent_field])
    setBusy(true)
    setErrors([])
    try {
      if (draft?.mode === 'edit' && draft.record) {
        await updateMaster(child.path, String(draft.record.id), payload)
      } else {
        await addChildren(parentPath, parentId, child.form_key, [payload])
      }
      setDraft(null)
      onChanged()
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="child-section">
      <div className="page-heading">
        <Typography.Title level={5}>{child.label}</Typography.Title>
        <Space>
          <Button onClick={() => setDraft({ mode: 'create' })}>Add</Button>
        </Space>
      </div>
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        columns={[
          { title: 'Id', dataIndex: 'id', render: (value: unknown) => show(value) },
          ...columns.map((column) => ({
            title: titleCase(column.name),
            dataIndex: column.name,
            render: (value: unknown) => show(value),
          })),
          {
            title: '',
            render: (_value: unknown, row: MasterRecord) => (
              <Space>
                <Button type="link" onClick={() => setDraft({ mode: 'edit', record: row })}>
                  Edit
                </Button>
                <Button type="link" onClick={() => setDraft({ mode: 'copy', record: row })}>
                  Copy
                </Button>
              </Space>
            ),
          },
        ]}
      />
      <Modal
        open={draft != null}
        title={draft?.mode === 'edit' ? `Edit ${child.label}` : `New ${child.label}`}
        onCancel={() => setDraft(null)}
        onOk={() => form.submit()}
        confirmLoading={busy}
        destroyOnHidden
      >
        {errors.length > 0 && (
          <Alert
            type="error"
            showIcon
            style={{ marginBottom: 12 }}
            title={errors.map(formatError).join(' ')}
          />
        )}
        <Form form={form} layout="vertical" onFinish={(values) => void save(values as Record<string, unknown>)}>
          {columns.map((column) => (
            <MasterField key={column.name} column={column} />
          ))}
        </Form>
      </Modal>
    </div>
  )
}
