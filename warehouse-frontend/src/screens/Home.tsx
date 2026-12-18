import type { User } from '../api.ts'
import { goTo } from '../nav.ts'
import { Button } from '../ui.tsx'

/** The module menu: Picker, Checker and Retur only when ticked for the user on System Controls. */
export function Home(props: { user: User; onLogout: () => void }) {
  return (
    <main class="page">
      <header class="hello">
        <p class="hello-small">Halo,</p>
        <p class="hello-name">{props.user.nama || props.user.karyawan_id}</p>
        <p class="hello-small">{props.user.karyawan_id}</p>
      </header>
      <nav class="tiles">
        {props.user.picker ? (
          <button type="button" class="tile tile-picker" onClick={() => goTo('picker')}>
            <span class="tile-title">Picker</span>
            <span class="tile-text">Ambil barang dari rak, taruh di area checker</span>
          </button>
        ) : null}
        {props.user.checker ? (
          <button type="button" class="tile tile-checker" onClick={() => goTo('checker')}>
            <span class="tile-title">Checker</span>
            <span class="tile-text">Scan dan hitung barang di area checker</span>
          </button>
        ) : null}
        {props.user.retur ? (
          <button type="button" class="tile tile-retur" onClick={() => goTo('retur')}>
            <span class="tile-title">Retur</span>
            <span class="tile-text">Hitung barang retur yang kembali dari customer</span>
          </button>
        ) : null}
        <button type="button" class="tile tile-opname" onClick={() => goTo('opname')}>
          <span class="tile-title">Opname</span>
          <span class="tile-text">Hitung barang di rak tugas Anda</span>
        </button>
      </nav>
      <div class="pad">
        <Button kind="plain" onClick={props.onLogout}>
          Keluar
        </Button>
      </div>
    </main>
  )
}
