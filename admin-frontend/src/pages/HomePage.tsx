import { useEffect, useState } from 'react'
import { Alert, Typography } from 'antd'

type HealthState =
  | { kind: 'loading' }
  | { kind: 'ok'; detail: string }
  | { kind: 'error'; detail: string }

export default function HomePage() {
  const [health, setHealth] = useState<HealthState>({ kind: 'loading' })

  useEffect(() => {
    let cancelled = false

    fetch('/api/health/')
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`)
        }
        const body = (await response.json()) as { status?: string }
        if (!cancelled) {
          setHealth({ kind: 'ok', detail: body.status ?? 'ok' })
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          const detail = error instanceof Error ? error.message : 'Request failed'
          setHealth({ kind: 'error', detail })
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  return (
    <>
      {health.kind === 'loading' && <Typography.Text>Checking API…</Typography.Text>}
      {health.kind === 'ok' && (
        <Alert type="success" title="API Health" description={health.detail} />
      )}
      {health.kind === 'error' && (
        <Alert type="error" title="API Health" description={health.detail} />
      )}
    </>
  )
}
