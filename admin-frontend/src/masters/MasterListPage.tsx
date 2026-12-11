import { useEffect, useState } from 'react'
import { Alert, Button, Pagination, Select, Space, Table, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import CsvImportModal from './CsvImportModal.tsx'
import { downloadCsv, errorsOf, listMasters } from './api.ts'
import { useMaster } from './schema.tsx'
import type { MasterRecord, RowError } from './types.ts'
import { formatError } from './values.ts'
import { titleCase } from '../titleCase.ts'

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

  const csvTarget = [master, ...master.children].find((item) => item.path === csvPath)
  const tipeColumn = master.columns.find((column) => column.name === 'tipe')

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>{master.label}</Typography.Title>
        <div className="toolbar">
          <Button type="primary" onClick={() => navigate(`/${master.path}/new`)}>
            Create
          </Button>
          <Button onClick={() => void downloadCsv(`/api/masters/${master.path}/template/`, `${master.path}.csv`)}>
            Template
          </Button>
          <Button onClick={() => setCsvPath(master.path)}>Upload</Button>
          {master.children.map((child) => (
            <span key={child.key} className="toolbar">
              <Button
                onClick={() =>
                  void downloadCsv(`/api/masters/${child.path}/template/`, `${child.path}.csv`)
                }
              >
                {child.label} Template
              </Button>
              <Button onClick={() => setCsvPath(child.path)}>{child.label} Upload</Button>
            </span>
          ))}
          {(master.path === 'customers' || master.path === 'lokasi-stock') && (
            <Button
              onClick={() =>
                void downloadCsv('/api/masters/customer-lokasi/reference/', 'customer-lokasi-reference.csv')
              }
            >
              Lokasi Reference
            </Button>
          )}
        </div>
      </div>
      <Space wrap style={{ marginBottom: 16 }}>
        <input
          className="search-input"
          placeholder="Search id or name"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              setPage(1)
              setQuery(draft.trim())
            }
          }}
        />
        <Button
          onClick={() => {
            setPage(1)
            setQuery(draft.trim())
          }}
        >
          Search
        </Button>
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
        columns={[
          ...master.list_columns.map((name) => ({
            title: titleCase(name),
            dataIndex: name,
            render: (value: unknown) => cell(value),
          })),
          {
            title: '',
            render: (_value: unknown, record: MasterRecord) => (
              <Space>
                <Button type="link" onClick={() => navigate(`/${master.path}/${record.id}`)}>
                  Open
                </Button>
                <Button
                  type="link"
                  onClick={() => navigate(`/${master.path}/new?copy=${encodeURIComponent(String(record.id))}`)}
                >
                  Copy
                </Button>
              </Space>
            ),
          },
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
