import { useEffect, useState } from 'preact/hooks'

import { currentUser, logout, type User } from './api.ts'
import { currentScreen, goHome, onScreenChange, type Screen } from './nav.ts'
import { ChangePassword } from './screens/ChangePassword.tsx'
import { Checker } from './screens/Checker.tsx'
import { Home } from './screens/Home.tsx'
import { Login } from './screens/Login.tsx'
import { Opname } from './screens/Opname.tsx'
import { Picker } from './screens/Picker.tsx'
import { Retur } from './screens/Retur.tsx'
import { Button, Loading, Notice, messageOf } from './ui.tsx'

const SIGNED_OUT = 'Sesi berakhir atau akses gudang dicabut. Silakan masuk lagi.'

export function App() {
  // undefined: still asking the server; null: signed out.
  const [user, setUser] = useState<User | null | undefined>(undefined)
  const [screen, setScreen] = useState<Screen>(currentScreen())
  const [bootError, setBootError] = useState('')
  const [notice, setNotice] = useState('')

  const boot = async () => {
    setBootError('')
    try {
      setUser(await currentUser())
    } catch (error) {
      setBootError(messageOf(error))
    }
  }

  useEffect(() => {
    onScreenChange(setScreen)
    boot()
  }, [])

  const signedOut = () => {
    setNotice(SIGNED_OUT)
    setUser(null)
  }

  const doLogout = async () => {
    try {
      await logout()
    } catch {
      // Signed out on this phone either way.
    }
    setNotice('')
    setUser(null)
    goHome()
  }

  if (user === undefined) {
    return bootError ? (
      <main class="page">
        <div class="pad">
          <Notice kind="error">{bootError}</Notice>
          <Button kind="primary" onClick={boot}>
            Coba lagi
          </Button>
        </div>
      </main>
    ) : (
      <Loading />
    )
  }

  if (user === null) {
    return (
      <Login
        notice={notice}
        onUser={(next) => {
          setNotice('')
          setUser(next)
        }}
      />
    )
  }

  if (user.must_change_password) {
    return <ChangePassword user={user} onUser={setUser} onLogout={doLogout} />
  }

  // A module that is not ticked for the user shows the menu instead (an old link or reload).
  if (screen === 'picker' && user.picker) {
    return <Picker onSignedOut={signedOut} />
  }
  if (screen === 'checker' && user.checker) {
    return <Checker onSignedOut={signedOut} />
  }
  if (screen === 'retur' && user.retur) {
    return <Retur onSignedOut={signedOut} />
  }
  if (screen === 'opname') {
    return <Opname onSignedOut={signedOut} />
  }
  return <Home user={user} onLogout={doLogout} />
}
