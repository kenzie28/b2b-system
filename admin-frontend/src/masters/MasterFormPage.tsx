import { useEffect, useState } from 'react'
import { Alert, Button, Card, Form, Typography } from 'antd'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { createMaster, errorsOf, getMaster } from './api.ts'
import { MasterField } from './fields.tsx'
import { useMaster, useSchema } from './schema.tsx'
import type { ChildSpec, RowError } from './types.ts'
import { defaultValues, formatError, isEmptyChild, payloadFrom, recordToForm } from './values.ts'

export default function MasterFormPage({ masterPath }: { masterPath: string }) {
  const master = useMaster(masterPath)
  const schema = useSchema()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const copyId = params.get('copy')
  const [form] = Form.useForm()
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!master) {
      return
    }
    let cancelled = false
    const initial = defaultValues(master.columns, schema.today)
    const picChild = master.children.find((child) => child.form_key === 'pics')
    if (picChild) {
      const picFields = picChild.columns.filter((column) => column.name !== picChild.parent_field)
      initial.pics = [defaultValues(picFields, schema.today)]
    }
    form.setFieldsValue(initial)
    if (!copyId) {
      return
    }
    getMaster(master.path, copyId)
      .then((record) => {
        if (cancelled) {
          return
        }
        const values = recordToForm(master.columns, record)
        values.id = undefined
        if (master.key === 'barang') {
          values.barcode = undefined
        }
        if (picChild) {
          const picFields = picChild.columns.filter((column) => column.name !== picChild.parent_field)
          values.pics = [defaultValues(picFields, schema.today)]
        }
        form.setFieldsValue(values)
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setErrors(errorsOf(error))
        }
      })
    return () => {
      cancelled = true
    }
  }, [master, schema.today, copyId, form])

  if (!master) {
    return <Alert type="error" showIcon title="Unknown master." />
  }

  const save = async (values: Record<string, unknown>) => {
    const payload = payloadFrom(master.columns, values)
    for (const child of master.children) {
      const blocks = (values[child.form_key] as Array<Record<string, unknown>> | undefined) ?? []
      payload[child.form_key] = blocks
        .filter((block) => !isEmptyChild(child, block))
        .map((block) => payloadFrom(child.columns, block, [child.parent_field]))
    }
    setBusy(true)
    setErrors([])
    try {
      const created = await createMaster(master.path, payload)
      navigate(`/${master.path}/${created.id}`)
    } catch (error: unknown) {
      const next = errorsOf(error)
      setErrors(next)
      form.setFields(
        next
          .filter((errorItem) => errorItem.field)
          .map((errorItem) => ({
            name: errorItem.child
              ? [errorItem.child, errorItem.index ?? 0, errorItem.field as string]
              : [errorItem.field as string],
            errors: [errorItem.message],
          })),
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page-card form-card">
      <div className="page-heading">
        <Typography.Title level={3}>{copyId ? `Copy ${master.label}` : `New ${master.label}`}</Typography.Title>
        <Button onClick={() => navigate(`/${master.path}`)}>Back</Button>
      </div>
      {errors.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          title="Nothing was saved"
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
          <MasterField key={column.name} column={column} />
        ))}
        {master.children.map((child) => (
          <ChildBlocks
            key={child.key}
            child={child}
            today={schema.today}
            minItems={child.form_key === 'pics' ? 1 : 0}
          />
        ))}
        <Button type="primary" htmlType="submit" loading={busy}>
          Save
        </Button>
      </Form>
    </div>
  )
}

function ChildBlocks({ child, today, minItems = 0 }: { child: ChildSpec; today: string; minItems?: number }) {
  const fields = child.columns.filter((column) => column.name !== child.parent_field)
  return (
    <Form.List name={child.form_key}>
      {(items, { add, remove }) => (
        <div className="child-section">
          <Typography.Title level={5}>{child.label}</Typography.Title>
          {items.map((item, idx) => (
            <Card
              key={item.key}
              size="small"
              className="child-block"
              extra={
                items.length > minItems ? (
                  <Button type="link" onClick={() => remove(item.name)}>
                    Remove
                  </Button>
                ) : null
              }
            >
              {fields.map((column) => (
                <MasterField
                  key={column.name}
                  column={column}
                  name={[item.name, column.name]}
                  enforceRequired={idx < minItems}
                />
              ))}
            </Card>
          ))}
          <Button onClick={() => add(defaultValues(fields, today))}>Add {child.label}</Button>
        </div>
      )}
    </Form.List>
  )
}
