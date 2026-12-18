import { useEffect, useState } from 'react'
import { Alert, App as AntApp, Button, Form, Modal, Popconfirm, Space, Table, Tabs, Tag, Typography } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { errorsOf, formatError } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { ErrorItems } from '../components/Errors.tsx'
import { rowClick } from '../components/rowLink.ts'
import { titleCase } from '../titleCase.ts'
import CsvImportModal from './CsvImportModal.tsx'
import { addChildren, deleteMaster, getMaster, updateMaster } from './api.ts'
import { masterCsvExample } from './csvExamples.ts'
import { MasterField } from './fields.tsx'
import { useMaster, useSchema } from './schema.tsx'
import type { ChildSpec, MasterRecord } from './types.ts'
import { defaultValues, payloadFrom, recordToForm } from './values.ts'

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
        form.setFieldsValue(recordToForm(master.columns, next))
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
      const next = await updateMaster(master.path, id, payload)
      setRecord(next)
      form.setFieldsValue(recordToForm(master.columns, next))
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

  const detail = (
    <>
      <Form form={form} layout="vertical" onFinish={(values) => void save(values as Record<string, unknown>)}>
        {master.columns.map((column) => (
          <MasterField
            key={column.name}
            column={column}
            disabled={column.immutable || column.locked_after_create}
          />
        ))}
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
    </>
  )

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
            <ErrorItems errors={errors} />
          }
        />
      )}
      {master.children.length ? (
        // Supplier: Detail, PIC. Customer: Detail, PIC, Lokasi (owner, 2026-12-13). Barang: Detail, Kemasan.
        <Tabs
          items={[
            { key: 'detail', label: 'Detail', children: detail },
            ...master.children.map((child) => ({
              key: child.key,
              label: child.tab_label,
              children: (
                <ChildTable
                  child={child}
                  parentPath={master.path}
                  parentLabel={master.label}
                  parentId={id}
                  defaultPic={child.form_key === 'pics' ? ((record?.default_pic as number | null | undefined) ?? null) : undefined}
                  today={schema.today}
                  rows={(record?.[child.form_key] as MasterRecord[] | undefined) ?? []}
                  onChanged={load}
                />
              ),
            })),
          ]}
        />
      ) : (
        detail
      )}
    </div>
  )
}

function ChildTable({
  child,
  parentPath,
  parentLabel,
  parentId,
  defaultPic,
  today,
  rows,
  onChanged,
}: {
  child: ChildSpec
  parentPath: string
  parentLabel: string
  parentId: string
  /** PIC tab only: the parent's default PIC id (shown and changed here, owner 2026-12-13). */
  defaultPic?: number | null
  today: string
  rows: MasterRecord[]
  onChanged: () => void
}) {
  const columns = child.columns.filter((column) => column.name !== child.parent_field)
  const [draft, setDraft] = useState<{ mode: 'create' | 'edit'; record?: MasterRecord } | null>(null)
  const [form] = Form.useForm()
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)
  const [uploading, setUploading] = useState(false)
  const { message } = AntApp.useApp()

  const makeDefault = async (picId: number) => {
    try {
      await updateMaster(parentPath, parentId, { default_pic: picId })
      message.success('Default PIC changed.')
      onChanged()
    } catch (error: unknown) {
      message.error(errorsOf(error).map(formatError).join(' ') || 'Could not change the default PIC.')
    }
  }
  // This child's CSV is for this parent only: the file has no parent column (Download Template is in the upload window).
  const csvPath = `${parentPath}/${encodeURIComponent(parentId)}/${child.form_key}`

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

  const remove = async () => {
    if (!draft?.record) {
      return
    }
    setBusy(true)
    setErrors([])
    try {
      await deleteMaster(child.path, String(draft.record.id))
      setDraft(null)
      onChanged()
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <Space style={{ marginBottom: 12 }}>
        <Button onClick={() => setDraft({ mode: 'create' })}>Add</Button>
        <Button onClick={() => setUploading(true)}>Upload CSV</Button>
      </Space>
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={rows}
        scroll={{ x: 'max-content' }}
        onRow={rowClick<MasterRecord>((row) => setDraft({ mode: 'edit', record: row }))}
        columns={[
          ...(defaultPic !== undefined
            ? [
                {
                  title: 'Default',
                  render: (_: unknown, row: MasterRecord) =>
                    row.id === defaultPic ? (
                      <Tag color="blue">Default</Tag>
                    ) : (
                      <Button size="small" onClick={() => void makeDefault(row.id as number)}>
                        Make Default
                      </Button>
                    ),
                },
              ]
            : []),
          ...(columns.some((column) => column.name === 'id')
            ? []
            : [{ title: 'Id', dataIndex: 'id', render: (value: unknown) => show(value) }]),
          ...columns.map((column) => ({
            title: titleCase(column.name),
            dataIndex: column.name,
            render: (value: unknown) => show(value),
          })),
          ...child.read_only.map((name) => ({
            title: titleCase(name),
            dataIndex: name,
            render: (value: unknown) => show(value),
          })),
        ]}
      />
      <Modal
        open={draft != null}
        title={draft?.mode === 'edit' ? `Edit ${child.label}` : `New ${child.label}`}
        onCancel={() => setDraft(null)}
        onOk={() => form.submit()}
        confirmLoading={busy}
        destroyOnHidden
        footer={(buttons) => (
          <>
            {child.deletable && draft?.mode === 'edit' && (
              <Popconfirm title={`Delete this ${child.label}?`} onConfirm={() => void remove()}>
                <Button danger disabled={busy} style={{ float: 'left' }}>
                  Delete
                </Button>
              </Popconfirm>
            )}
            {buttons}
          </>
        )}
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
            <MasterField
              key={column.name}
              column={column}
              disabled={draft?.mode === 'edit' && (column.immutable || column.locked_after_create)}
            />
          ))}
        </Form>
      </Modal>
      {uploading && (
        <CsvImportModal
          open
          title={`${child.label} for ${parentId}`}
          path={csvPath}
          columns={columns}
          example={masterCsvExample(columns, child.path, `${parentLabel} ${parentId}`)}
          templateName={`${child.path}-${parentId}.csv`}
          onClose={() => setUploading(false)}
          onDone={() => {
            setUploading(false)
            onChanged()
          }}
        />
      )}
    </div>
  )
}
