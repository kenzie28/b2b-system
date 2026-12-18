import { useEffect, useState } from 'react'
import { Alert, Button, Pagination, Select, Space, Table, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { downloadCsv } from '../api/client.ts'
import { errorsOf, formatError } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { rowLink } from '../components/rowLink.ts'
import { titleCase } from '../titleCase.ts'
import CsvImportModal from './CsvImportModal.tsx'
import { listMasters } from './api.ts'
import { masterCsvExample } from './csvExamples.ts'
import { useMaster } from './schema.tsx'
import type { MasterRecord } from './types.ts'

function cell(value: unknown): string {
  if (value == null || value === '') {
    return '—'
  }
  if (typeof value === 'boolean') {
    return value ? 'Yes' : 'No'
  }
  return String(value)
}

export default function MasterListPage({ masterPath }: { masterPath: string }) {
  const master = useMaster(masterPath)
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [draft, setDraft] = useState('')
  const [aktif, setAktif] = useState<string | undefined>()
  const [tipe, setTipe] = useState<string | undefined>()
  const [rows, setRows] = useState<MasterRecord[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [errors, setErrors] = useState<RowError[]>([])
  const [tick, setTick] = useState(0)
  const [csvPath, setCsvPath] = useState<string | null>(null)

  useEffect(() => {
    if (!master) {
      return
    }
    let cancelled = false
    setLoading(true)
    listMasters(master.path, { page, q: query, aktif, tipe })
      .then((data) => {
        if (!cancelled) {
          setRows(data.results)
          setTotal(data.count)
          setErrors([])
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setErrors(errorsOf(error))
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [master, page, query, aktif, tipe, tick])

  if (!master) {
    return <Alert type="error" showIcon title="Unknown master." />
  }

  // PIC and Lokasi CSV are uploaded only from one supplier's / customer's page (owner, 2026-12-13).
  const csvTarget = csvPath === master.path ? { ...master, columns: master.csv_columns } : undefined
  const tipeColumn = master.columns.find((column) => column.name === 'tipe')

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>{master.label}</Typography.Title>
        <div className="toolbar">
          {/* No button is highlighted: they are equal choices (owner, 2026-12-13). */}
          <Button onClick={() => navigate(`/${master.path}/new`)}>Create</Button>
          <Button onClick={() => void downloadCsv(`/api/masters/${master.path}/template/`, `${master.path}.csv`)}>
            Download Template
          </Button>
          <Button onClick={() => setCsvPath(master.path)}>Upload CSV</Button>
        </div>
      </div>
      <Space wrap style={{ marginBottom: 16 }}>
        <input
          className="search-input"
          placeholder="Search id or name"
          value={draft}
          // Searches on every keystroke; the list effect drops answers to older keystrokes.
          onChange={(event) => {
            setDraft(event.target.value)
            setPage(1)
            setQuery(event.target.value.trim())
          }}
        />
        {master.filters.includes('aktif') && (
          <Select
            allowClear
            placeholder="Aktif"
            style={{ width: 120 }}
            value={aktif}
            onChange={(value) => {
              setPage(1)
              setAktif(value)
            }}
            options={[
              { value: '1', label: 'Yes' },
              { value: '0', label: 'No' },
            ]}
          />
        )}
        {master.filters.includes('tipe') && tipeColumn && (
          <Select
            allowClear
            placeholder="Tipe"
            style={{ width: 160 }}
            value={tipe}
            onChange={(value) => {
              setPage(1)
              setTipe(value)
            }}
            options={tipeColumn.choices.map((value) => ({ value, label: value }))}
          />
        )}
      </Space>
      {errors.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          title={errors.map(formatError).join(' ')}
        />
      )}
      <Table
        rowKey="id"
        loading={loading}
        dataSource={rows}
        pagination={false}
        scroll={{ x: 'max-content' }}
        onRow={rowLink<MasterRecord>(navigate, (record) => `/${master.path}/${record.id}`)}
        columns={[
          ...master.list_columns.map((name) => ({
            title: titleCase(name),
            dataIndex: name,
            render: (value: unknown) => cell(value),
          })),
        ]}
      />
      {total > 20 && (
        <Pagination
          style={{ marginTop: 16 }}
          current={page}
          pageSize={20}
          total={total}
          showSizeChanger={false}
          onChange={setPage}
        />
      )}
      {csvTarget && (
        <CsvImportModal
          open
          title={csvTarget.label}
          path={csvTarget.path}
          columns={csvTarget.columns}
          example={masterCsvExample(csvTarget.columns, master.path)}
          templateName={`${master.path}.csv`}
          onClose={() => setCsvPath(null)}
          onDone={() => {
            setCsvPath(null)
            setTick((value) => value + 1)
          }}
        />
      )}
    </div>
  )
}
