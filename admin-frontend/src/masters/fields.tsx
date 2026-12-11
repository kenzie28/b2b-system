import { useEffect, useState } from 'react'
import { DatePicker, Form, Input, Select, Switch } from 'antd'
import { listMasters } from './api.ts'
import type { Column } from './types.ts'
import { titleCase } from '../titleCase.ts'

interface Option {
  value: string | number
  label: string
}

interface RemoteSelectProps {
  id?: string
  value?: string | number | null
  onChange?: (value: string | number | null) => void
  load: (query: string) => Promise<Option[]>
  allowClear?: boolean
  disabled?: boolean
}

function RemoteSelect({ id, value, onChange, load, allowClear, disabled }: RemoteSelectProps) {
  const [options, setOptions] = useState<Option[]>([])

  useEffect(() => {
    let cancelled = false
    load('')
      .then((next) => {
        if (!cancelled) {
          setOptions(next)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setOptions([])
        }
      })
    return () => {
      cancelled = true
    }
  }, [load])

  const shown =
    value != null && value !== '' && !options.some((item) => item.value === value)
      ? [{ value, label: String(value) }, ...options]
      : options

  return (
    <Select
      id={id}
      showSearch
      filterOption={false}
      allowClear={allowClear}
      disabled={disabled}
      value={value ?? undefined}
      options={shown}
      onChange={(next) => onChange?.(next ?? null)}
      onSearch={(query) => {
        load(query)
          .then(setOptions)
          .catch(() => setOptions([]))
      }}
      style={{ width: '100%' }}
    />
  )
}

function supplierLoad(query: string) {
  return listMasters('suppliers', { q: query, pageSize: 20 }).then((data) =>
    data.results.map((row) => ({
      value: String(row.id),
      label: `${row.id} - ${String(row.nama ?? '')}`,
    })),
  )
}

function gudangLoad(query: string) {
  return listMasters('lokasi-stock', { q: query, tipe: 'GUDANG', pageSize: 20 }).then((data) =>
    data.results.map((row) => ({
      value: String(row.id),
      label: `${row.id} - ${String(row.nama ?? '')}`,
    })),
  )
}

function lokasiLoad(query: string) {
  return listMasters('customer-lokasi', { q: query, pageSize: 20 }).then((data) =>
    data.results.map((row) => ({
      value: String(row.id),
      label: `#${row.id} ${String(row.customer ?? '')} ${String(row.nama_pic ?? '')}`,
    })),
  )
}

function control(column: Column, disabled?: boolean) {
  if (column.kind === 'boolean') {
    return <Switch disabled={disabled} />
  }
  if (column.kind === 'date') {
    return <DatePicker disabled={disabled} format="YYYY-MM-DD" style={{ width: '100%' }} />
  }
  if (column.kind === 'choice') {
    return (
      <Select
        disabled={disabled}
        options={column.choices.map((value) => ({ value, label: value }))}
        style={{ width: '100%' }}
      />
    )
  }
  if (column.kind === 'supplier') {
    return <RemoteSelect disabled={disabled} load={supplierLoad} />
  }
  if (column.kind === 'gudang') {
    return <RemoteSelect disabled={disabled} load={gudangLoad} />
  }
  if (column.kind === 'lokasi_customer') {
    return <RemoteSelect disabled={disabled} allowClear load={lokasiLoad} />
  }
  if (column.long_text) {
    return <Input.TextArea disabled={disabled} rows={3} />
  }
  return (
    <Input
      disabled={disabled}
      maxLength={column.max_length ?? undefined}
      autoComplete="off"
    />
  )
}

export function MasterField({
  column,
  name,
  disabled,
  enforceRequired = true,
}: {
  column: Column
  name?: (string | number)[]
  disabled?: boolean
  enforceRequired?: boolean
}) {
  if (column.kind === 'gudang' && !disabled) {
    return <GudangField name={name} />
  }
  const required = enforceRequired && column.required
  return (
    <Form.Item
      name={name ?? column.name}
      label={titleCase(column.name)}
      required={required}
      valuePropName={column.kind === 'boolean' ? 'checked' : 'value'}
      rules={required ? [{ required: true, message: 'Wajib diisi.' }] : undefined}
    >
      {control(column, disabled)}
    </Form.Item>
  )
}

function GudangField({ name }: { name?: (string | number)[] }) {
  const tipe = Form.useWatch('tipe')
  if (tipe !== 'RAK') {
    return null
  }
  return (
    <Form.Item name={name ?? 'gudang'} label="Gudang" required rules={[{ required: true, message: 'Wajib diisi.' }]}>
      <RemoteSelect load={gudangLoad} />
    </Form.Item>
  )
}

export function EditableFields({
  columns,
  mode,
  skip = [],
}: {
  columns: Column[]
  mode: 'create' | 'edit'
  skip?: string[]
}) {
  return (
    <>
      {columns
        .filter((column) => !skip.includes(column.name))
        .map((column) => (
          <MasterField
            key={column.name}
            column={column}
            disabled={mode === 'edit' && (column.immutable || column.locked_after_create)}
          />
        ))}
    </>
  )
}
