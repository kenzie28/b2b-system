import { useState } from 'preact/hooks'

import { ApiError, login, type User } from '../api.ts'
import { Button, Notice, messageOf } from '../ui.tsx'

/** Sign in with the HRD employee id and password, as in the admin app. */
export function Login(props: { onUser: (user: User) => void; notice?: string }) {
  const [karyawanId, setKaryawanId] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ message: string; field?: string } | null>(null)

  const submit = async (event: Event) => {
    event.preventDefault()
    if (busy) {
      return
    }
    const id = karyawanId.trim()
    if (!id) {
      setError({ message: 'Isi ID karyawan.', field: 'karyawan_id' })
      return
    }
    if (!password) {
      setError({ message: 'Isi password.', field: 'password' })
      return
    }
    setBusy(true)
    setError(null)
    try {
      props.onUser(await login(id, password))
    } catch (caught) {
      setError({ message: messageOf(caught), field: caught instanceof ApiError ? caught.field : undefined })
      setBusy(false)
    }
  }

  return (
    <main class="page page-login">
      <div class="brand">
        <div class="brand-mark">G</div>
        <h1 class="brand-title">Gudang</h1>
        <p class="muted">Masuk dengan ID karyawan dan password HRD.</p>
      </div>
      {props.notice ? <Notice kind="warn">{props.notice}</Notice> : null}
      <form onSubmit={submit} noValidate>
        <label class="field">
          <span class="field-label">ID Karyawan</span>
          <input
            class={'input' + (error && error.field === 'karyawan_id' ? ' input-bad' : '')}
            type="text"
            inputMode="numeric"
            autoComplete="username"
            maxLength={7}
            placeholder="7 angka"
            value={karyawanId}
            onInput={(event) => setKaryawanId((event.currentTarget as HTMLInputElement).value)}
          />
        </label>
        <label class="field">
          <span class="field-label">Password</span>
          <input
            class={'input' + (error && error.field === 'password' ? ' input-bad' : '')}
            type={showPassword ? 'text' : 'password'}
            autoComplete="current-password"
            value={password}
            onInput={(event) => setPassword((event.currentTarget as HTMLInputElement).value)}
          />
        </label>
        <label class="check">
          <input type="checkbox" checked={showPassword} onChange={() => setShowPassword(!showPassword)} />
          <span>Tampilkan password</span>
        </label>
        {error ? <Notice kind="error">{error.message}</Notice> : null}
        <Button kind="primary" type="submit" disabled={busy}>
          {busy ? 'Masuk…' : 'Masuk'}
        </Button>
      </form>
    </main>
  )
}
