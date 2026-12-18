// Search-as-you-type pickers for a supplier and a barang (purchasing lookups); Cetak Barcode uses BarangPicker too.
import { useEffect, useRef, useState } from 'react'
import { Select } from 'antd'
import { lookupBarang, lookupSuppliers } from './api.ts'
import type { BarangOption } from './api.ts'

function useDebounced<T>(value: T, delay = 250): T {
  const [current, setCurrent] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setCurrent(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return current
}

export function SupplierSelect({ value, onChange }: { value?: string; onChange: (id: string) => void }) {
  const [search, setSearch] = useState('')
  const query = useDebounced(search)
  const [options, setOptions] = useState<{ value: string; label: string }[]>([])
  useEffect(() => {
    lookupSuppliers(query)
      .then((rows) => setOptions(rows.map((row) => ({ value: row.id, label: `${row.id} · ${row.nama}` }))))
      .catch(() => setOptions([]))
  }, [query])
  return (
    <Select
      showSearch
      filterOption={false}
      onSearch={setSearch}
      value={value || undefined}
      placeholder="Supplier id or name"
      options={options}
      onChange={onChange}
      style={{ minWidth: 280 }}
    />
  )
}

/** Search barang by id, barcode, or name. Calls onPick and clears itself. */
export function BarangPicker({
  supplier,
  onPick,
  exclude = [],
  placeholder = 'Add barang: id, barcode, or name',
}: {
  supplier: string
  onPick: (barang: BarangOption) => void
  exclude?: string[]
  placeholder?: string
}) {
  const [search, setSearch] = useState('')
  const query = useDebounced(search)
  const [rows, setRows] = useState<BarangOption[]>([])
  const excluded = useRef(exclude)
  excluded.current = exclude
  useEffect(() => {
    if (!query) {
      setRows([])
      return
    }
    lookupBarang(query, supplier)
      .then((found) => {
        setRows(found)
        // A scanned barcode that matches exactly one barang is added straight away.
        const exact = found.filter((row) => row.barcode && row.barcode === query)
        if (exact.length === 1 && !excluded.current.includes(exact[0].id)) {
          onPick(exact[0])
          setSearch('')
        }
      })
      .catch(() => setRows([]))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, supplier])
  return (
    <Select
      showSearch
      filterOption={false}
      onSearch={setSearch}
      searchValue={search}
      value={null}
      placeholder={placeholder}
      style={{ minWidth: 360 }}
      options={rows.map((row) => ({
        value: row.id,
        label: `${row.id} · ${row.nama}${row.barcode ? ` · ${row.barcode}` : ''}`,
        disabled: exclude.includes(row.id),
      }))}
      onChange={(id: string) => {
        const row = rows.find((item) => item.id === id)
        if (row) {
          onPick(row)
          setSearch('')
        }
      }}
    />
  )
}
