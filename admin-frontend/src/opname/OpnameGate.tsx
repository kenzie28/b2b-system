import { useEffect, useState, type ReactNode } from 'react'
import { Alert, Button, Card, Input, Space, Spin, Typography } from 'antd'
import { RequestError } from '../api/client.ts'
import { errorsOf } from '../api/errors.ts'
import type { RowError } from '../api/errors.ts'
import { Errors } from '../components/Errors.tsx'
import { akses, lock, unlock } from './api.ts'

/**
 * Asks for the Opname password before showing its children. The server enforces it too:
 * every /api/opname/ call fails while the module is locked, and it locks itself after 30 idle minutes.
 */
export default function OpnameGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<{ unlocked: boolean; password_set: boolean } | null>(null)
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<RowError[]>([])
  const [busy, setBusy] = useState(false)

  const refresh = () => akses().then(setState).catch((error: unknown) => setErrors(errorsOf(error)))

  useEffect(() => {
    void refresh()
  }, [])

  // A call that fails because the module locked itself sends the user back to the prompt.
  useEffect(() => {
    const onLocked = () => setState((current) => (current ? { ...current, unlocked: false } : current))
    window.addEventListener('opname-locked', onLocked)
    return () => window.removeEventListener('opname-locked', onLocked)
  }, [])

  const submit = async () => {
    setBusy(true)
    setErrors([])
    try {
      await unlock(password)
      setPassword('')
      await refresh()
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  if (!state) {
    return errors.length ? <Errors errors={errors} /> : <Spin />
  }
  if (!state.unlocked) {
    return (
      <div className="page-card">
        <Card style={{ maxWidth: 420 }} title="Opname">
          {state.password_set ? (
            <Space direction="vertical" style={{ width: '100%' }}>
              <Typography.Text>This module is password protected.</Typography.Text>
              <Input.Password
                autoFocus
                placeholder="Opname password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                onPressEnter={() => void submit()}
              />
              <Button type="primary" loading={busy} disabled={!password} onClick={() => void submit()}>
                Unlock
              </Button>
              <Errors errors={errors} />
            </Space>
          ) : (
            <Alert
              type="warning"
              showIcon
              title="The Opname password has not been set. Run: python manage.py set_opname_password"
            />
          )}
        </Card>
      </div>
    )
  }
  return (
    <>
      <div className="no-print" style={{ display: 'flex', justifyContent: 'flex-end', padding: '0 0 8px' }}>
        <Button
          size="small"
          onClick={() => {
            void lock().then(refresh)
          }}
        >
          Kunci Opname
        </Button>
      </div>
      {children}
    </>
  )
}

/** Call from a page when an opname request fails with 403, so the gate shows the prompt again. */
export function reportLocked(error: unknown) {
  if (error instanceof RequestError && error.status === 403) {
    window.dispatchEvent(new Event('opname-locked'))
  }
}
