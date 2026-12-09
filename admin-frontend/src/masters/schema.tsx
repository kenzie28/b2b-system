import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { Alert, Spin } from 'antd'
import { fetchSchema } from './api.ts'
import type { MasterSpec, Schema } from './types.ts'

const SchemaContext = createContext<Schema | null>(null)

export function SchemaProvider({ children }: { children: ReactNode }) {
  const [schema, setSchema] = useState<Schema | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchSchema()
      .then((next) => {
        if (!cancelled) {
          setSchema(next)
        }
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : 'Could not load masters.')
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (error) {
    return <Alert type="error" showIcon title={error} />
  }
  if (!schema) {
    return <Spin />
  }
  return <SchemaContext.Provider value={schema}>{children}</SchemaContext.Provider>
}

export function useSchema(): Schema {
  const schema = useContext(SchemaContext)
  if (!schema) {
    throw new Error('Schema is not loaded.')
  }
  return schema
}

export function useMaster(path: string): MasterSpec | null {
  const schema = useSchema()
  return schema.masters.find((master) => master.path === path) ?? null
}
