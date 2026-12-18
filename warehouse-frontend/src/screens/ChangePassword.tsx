import { useState } from 'preact/hooks'

import { changePassword, type User } from '../api.ts'
import { Button, Notice, TopBar, messageOf } from '../ui.tsx'

/** HRD asks for a new password (first sign-in, or a reset): nothing else opens until it is set. */
export function ChangePassword(props: { user: User; onUser: (user: User) => void; onLogout: () => void }) {
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async (event: Event) => {
    event.preventDefault()
    if (busy) {
      return
    }
    if (!password) {
      setError('Isi password baru.')
      return
    }
    if (password !== repeat) {
      setError('Kedua password tidak sama.')
      return
    }
    setBusy(true)
    setError('')
    try {
      props.onUser(await changePassword(password))
    } catch (caught) {
      setError(messageOf(caught))
      setBusy(false)
    }
  }

  return (
    <main class="page">
      <TopBar title="Ganti Password" />
      <div class="pad">
        <Notice kind="warn">
          Halo {props.user.nama || props.user.karyawan_id}. Buat password baru dulu sebelum mulai bekerja.
        </Notice>
        <form onSubmit={submit} noValidate>
          <label class="field">
            <span class="field-label">Password baru</span>
            <input
              class="input"
              type="password"
              autoComplete="new-password"
              value={password}
              onInput={(event) => setPassword((event.currentTarget as HTMLInputElement).value)}
            />
          </label>
          <label class="field">
            <span class="field-label">Ulangi password baru</span>
            <input
              class="input"
              type="password"
              autoComplete="new-password"
              value={repeat}
              onInput={(event) => setRepeat((event.currentTarget as HTMLInputElement).value)}
            />
          </label>
          {error ? <Notice kind="error">{error}</Notice> : null}
          <Button kind="primary" type="submit" disabled={busy}>
            {busy ? 'Menyimpan…' : 'Simpan password'}
          </Button>
        </form>
        <div class="spacer" />
        <Button kind="plain" onClick={props.onLogout}>
          Keluar
        </Button>
      </div>
    </main>
  )
}
