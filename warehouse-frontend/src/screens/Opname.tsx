import { useEffect, useState } from 'preact/hooks'

import {
  isSignedOut,
  opnameKirim,
  opnameList,
  opnameRak,
  type OpnameBarang,
  type OpnameHasil,
  type OpnameList,
  type OpnameRak,
} from '../api.ts'
import { goHome, useLayer } from '../nav.ts'
import { Button, Loading, Notice, Stepper, TopBar, messageOf } from '../ui.tsx'
import { ScanView } from './ScanView.tsx'

type View = 'list' | 'rak' | 'barang' | 'scan' | 'qty' | 'hasil'

/**
 * Opname (owner, 2026-12-17): the worker opens one of the rak their Tugas Opname gives them
 * this month (rak code only), takes the next barang, scans it and types how many are there.
 * The qty on the computer is never shown. A count that does not match is "Tidak Sesuai", with
 * no hint, and costs one of three tries; the third is recorded as counted. The server keeps
 * the tries, so a reload gives no more.
 */
export function Opname(props: { onSignedOut: () => void }) {
  const [list, setList] = useState<OpnameList | null>(null)
  const [rak, setRak] = useState<OpnameRak | null>(null)
  const [view, setView] = useState<View>('list')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [scanMessage, setScanMessage] = useState('')
  const [scanKey, setScanKey] = useState(0)
  const [draft, setDraft] = useState(0)
  const [hasil, setHasil] = useState<OpnameHasil | null>(null)

  // Back steps out one level: the count to its barang, the barang to its rak, the rak to the list.
  useLayer(view !== 'list', () => setView('list'))
  useLayer(view === 'barang' || view === 'scan' || view === 'qty' || view === 'hasil', () => setView('rak'))
  useLayer(view === 'scan' || view === 'qty', () => setView('barang'))

  const fail = (caught: unknown) => {
    if (isSignedOut(caught)) {
      props.onSignedOut()
    } else {
      setError(messageOf(caught))
    }
  }

  const loadList = async () => {
    setLoading(true)
    setError('')
    try {
      setList(await opnameList())
    } catch (caught) {
      fail(caught)
    }
    setLoading(false)
  }

  useEffect(() => {
    loadList()
  }, [])

  const openRak = async (code: string) => {
    if (busy) {
      return
    }
    setBusy(true)
    setError('')
    try {
      setRak(await opnameRak(code))
      setView('rak')
    } catch (caught) {
      fail(caught)
    }
    setBusy(false)
  }

  const backToList = () => {
    setView('list')
    loadList()
  }

  const openScan = (message: string) => {
    setScanMessage(message)
    setScanKey(scanKey + 1)
    setView('scan')
  }

  const openQty = () => {
    setDraft(0)
    setError('')
    setView('qty')
  }

  const kirim = async (barang: OpnameBarang) => {
    if (busy || !rak) {
      return
    }
    setBusy(true)
    setError('')
    try {
      const result = await opnameKirim(rak.rak, barang.barang, draft)
      setRak(result.rak)
      setHasil(result)
      setView('hasil')
    } catch (caught) {
      fail(caught)
    }
    setBusy(false)
  }

  if (view === 'list' || !rak) {
    return (
      <main class="page">
        <TopBar title="Opname" onBack={goHome} />
        {loading && !list ? (
          <Loading />
        ) : (
          <div class="pad">
            {error ? <Notice kind="error">{error}</Notice> : null}
            {list && list.rak.length === 0 ? (
              <Notice>Anda belum punya tugas opname bulan ini. Minta admin mengisi Tugas Opname.</Notice>
            ) : null}
            {list && list.rak.length ? <p class="lead">Pilih rak yang akan dihitung</p> : null}
          </div>
        )}
        {list && list.rak.length ? (
          <ul class="cards">
            {list.rak.map((row) => {
              const done = row.total > 0 && row.dihitung >= row.total
              return (
                <li key={row.rak} class={'card' + (done ? ' card-done' : '')}>
                  <p class="card-nama mono">{row.rak}</p>
                  <p class="muted">
                    {row.dihitung}/{row.total} barang tercatat
                  </p>
                  <Button kind={done ? 'secondary' : 'primary'} onClick={() => openRak(row.rak)} disabled={busy}>
                    {done ? 'Lihat' : 'Hitung rak ini'}
                  </Button>
                </li>
              )
            })}
          </ul>
        ) : null}
        <div class="pad">
          <Button kind="plain" onClick={loadList} disabled={loading}>
            {loading ? 'Memuat…' : 'Muat ulang'}
          </Button>
        </div>
      </main>
    )
  }

  const barang = rak.barang

  if (view === 'scan' && barang) {
    return (
      <ScanView
        key={scanKey}
        title="Scan barang"
        message={scanMessage}
        onCode={(code) => {
          if (code === barang.barcode) {
            openQty()
          } else {
            openScan('Barcode ' + code + ' bukan ' + barang.nama + '. Scan barang yang benar.')
          }
        }}
        onCancel={() => setView('barang')}
      />
    )
  }

  if (view === 'qty' && barang) {
    return (
      <main class="page">
        <TopBar title={'Rak ' + rak.rak} onBack={() => setView('barang')} backLabel="Kembali" />
        <div class="pad">
          <p class="card-nama">{barang.nama}</p>
          <p class="mono muted">{barang.barang}</p>
          <p class="strong">Ada berapa {barang.satuan} di rak?</p>
          <Stepper value={draft} min={0} onChange={setDraft} label={'Jumlah ' + barang.satuan} />
          <p class="muted">Sisa kesempatan: {rak.sisa_percobaan}</p>
          {error ? <Notice kind="error">{error}</Notice> : null}
          <Button kind="primary" onClick={() => kirim(barang)} disabled={busy}>
            {busy ? 'Mengirim…' : 'Kirim'}
          </Button>
          <Button kind="plain" onClick={() => setView('barang')}>
            Batal
          </Button>
        </div>
      </main>
    )
  }

  if (view === 'hasil' && hasil) {
    const tercatat = hasil.hasil === 'TERCATAT'
    return (
      <main class="page">
        <TopBar title={'Rak ' + rak.rak} onBack={() => setView('rak')} backLabel="Rak" />
        <div class="pad center">
          {tercatat ? (
            <>
              <div class="big-check">✓</div>
              <h2>Tercatat</h2>
              <p class="muted">
                {rak.dihitung}/{rak.total} barang tercatat
              </p>
              {rak.barang ? (
                <Button kind="huge" onClick={() => setView('barang')}>
                  Ambil barang berikutnya
                </Button>
              ) : (
                <>
                  <p class="lead">Semua barang di rak ini sudah tercatat.</p>
                  <Button kind="primary" onClick={backToList}>
                    Selesai
                  </Button>
                </>
              )}
            </>
          ) : (
            <>
              <Notice kind="warn">
                <p class="strong">Tidak Sesuai</p>
                <p>Hitung ulang barang ini dengan teliti.</p>
              </Notice>
              <p class="lead">Sisa kesempatan: {hasil.sisa_percobaan}</p>
              <Button kind="huge" onClick={openQty}>
                Hitung ulang
              </Button>
            </>
          )}
        </div>
      </main>
    )
  }

  if (view === 'barang' && barang) {
    return (
      <main class="page">
        <TopBar title={'Rak ' + rak.rak} onBack={() => setView('rak')} backLabel="Rak" />
        <div class="pad">
          <div class="card card-next">
            <p class="card-nama">{barang.nama}</p>
            <p class="card-kode mono">{barang.barang}</p>
            {rak.sisa_percobaan < 3 ? <p class="warn-text strong">Sisa kesempatan: {rak.sisa_percobaan}</p> : null}
          </div>
          {barang.barcode ? (
            <Button kind="huge" onClick={() => openScan('')}>
              Scan barcode
            </Button>
          ) : (
            <>
              <Notice>Barang ini tidak punya barcode. Pastikan nama dan kodenya sama dengan label.</Notice>
              <Button kind="primary" onClick={openQty}>
                Hitung (tanpa barcode)
              </Button>
            </>
          )}
        </div>
      </main>
    )
  }

  return (
    <main class="page">
      <TopBar title={'Rak ' + rak.rak} onBack={backToList} backLabel="Opname" />
      <div class="pad center">
        <p class="mono strong">{rak.rak}</p>
        <p class="lead">
          {rak.dihitung}/{rak.total} barang tercatat
        </p>
        {error ? <Notice kind="error">{error}</Notice> : null}
        {barang ? (
          <Button kind="huge" onClick={() => setView('barang')}>
            {rak.sisa_percobaan < 3 ? 'Lanjutkan barang ini' : 'Ambil barang berikutnya'}
          </Button>
        ) : (
          <>
            <p>Semua barang di rak ini sudah tercatat.</p>
            <Button kind="primary" onClick={backToList}>
              Kembali ke daftar rak
            </Button>
          </>
        )}
      </div>
    </main>
  )
}
