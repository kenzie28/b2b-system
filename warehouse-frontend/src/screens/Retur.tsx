import { useEffect, useState } from 'preact/hooks'

import {
  ApiError,
  isSignedOut,
  returState,
  selesaiRetur,
  selisihOf,
  terimaRetur,
  type CheckBarang,
  type ReturResult,
  type ReturState,
  type Selisih,
} from '../api.ts'
import { goHome, useLayer } from '../nav.ts'
import { forget, load, save } from '../storage.ts'
import { Button, Loading, Notice, Stepper, TopBar, messageOf } from '../ui.tsx'
import { ScanView } from './ScanView.tsx'

/** The worker's own count per barang, and the barang flagged by Hitung Ulang; kept on the phone. */
interface Saved {
  counts: { [barang: string]: number }
  flagged: string[]
}

type View = 'list' | 'scan' | 'qty' | 'review' | 'selisih' | 'terima'

const savedKey = (retur: string) => 'retur:' + retur
const EMPTY: Saved = { counts: {}, flagged: [] }

/**
 * Retur (owner, 2026-12-18): goods a customer sent back. The worker picks the retur whose goods
 * are in front of them (Hitung Retur) and counts it blind: the barang are listed, never the qty
 * the admin entered. Kirim compares it; a barang that differs is named (no qty), and the worker
 * chooses Hitung Ulang or Terima Hitungan. A count above the retur is never accepted: the extra
 * units are set aside for the admin. The count is final: the units go back to the gudang floor.
 */
export function Retur(props: { onSignedOut: () => void }) {
  const [state, setState] = useState<ReturState | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState<Saved>(EMPTY)
  const [view, setView] = useState<View>('list')
  const [scanMessage, setScanMessage] = useState('')
  const [scanKey, setScanKey] = useState(0)
  const [barang, setBarang] = useState<CheckBarang | null>(null)
  const [fromScan, setFromScan] = useState(false)
  const [draft, setDraft] = useState(1)
  const [toast, setToast] = useState('')
  const [selisih, setSelisih] = useState<{ selisih: Selisih[]; bisaTerima: boolean } | null>(null)
  const [done, setDone] = useState<ReturResult | null>(null)

  useLayer(view !== 'list', () => setView('list'))

  const fail = (caught: unknown) => {
    if (isSignedOut(caught)) {
      props.onSignedOut()
    } else {
      setError(messageOf(caught))
    }
  }

  const show = (next: ReturState) => {
    setState(next)
    setSaved(next.retur ? load<Saved>(savedKey(next.retur.id), EMPTY) : EMPTY)
    setView('list')
    setToast('')
  }

  const refresh = async () => {
    setLoading(true)
    setError('')
    try {
      show(await returState())
    } catch (caught) {
      fail(caught)
    }
    setLoading(false)
  }

  useEffect(() => {
    refresh()
  }, [])

  const terima = async (id: string) => {
    if (busy) {
      return
    }
    setBusy(true)
    setError('')
    try {
      show(await terimaRetur(id))
    } catch (caught) {
      fail(caught)
      if (caught instanceof ApiError && caught.status === 409) {
        // Taken by someone else meanwhile, or cancelled: show the list as it is now.
        try {
          setState(await returState())
        } catch {
          // The message above is enough.
        }
      }
    }
    setBusy(false)
  }

  if (loading && !state) {
    return (
      <main class="page">
        <TopBar title="Retur" onBack={goHome} />
        <Loading />
      </main>
    )
  }

  if (!state) {
    return (
      <main class="page">
        <TopBar title="Retur" onBack={goHome} />
        <div class="pad">
          <Notice kind="error">{error || 'Data tidak termuat.'}</Notice>
          <Button kind="primary" onClick={refresh}>
            Coba lagi
          </Button>
        </div>
      </main>
    )
  }

  if (done) {
    return (
      <main class="page">
        <TopBar title="Retur" onBack={goHome} />
        <div class="pad center">
          <div class="big-check">✓</div>
          <h2>Retur selesai dihitung</h2>
          <p class="mono">{done.retur}</p>
          {done.dihitung > 0 ? (
            <p>
              <b>{done.dihitung}</b> barang masuk ke lantai gudang (Belum di rak).
            </p>
          ) : (
            <p>Tidak ada barang yang dihitung. Retur ditutup tanpa barang masuk.</p>
          )}
          <Button
            kind="huge"
            onClick={() => {
              setDone(null)
              refresh()
            }}
          >
            Lanjut
          </Button>
        </div>
      </main>
    )
  }

  const retur = state.retur
  if (!retur) {
    return (
      <main class="page">
        <TopBar title="Retur" onBack={goHome} />
        <div class="pad">
          <p class="lead">Pilih retur yang barangnya ada di depan Anda.</p>
          {error ? <Notice kind="error">{error}</Notice> : null}
          {state.antrian.length === 0 ? <Notice>Belum ada retur yang menunggu dihitung.</Notice> : null}
        </div>
        <ul class="cards">
          {state.antrian.map((row) => (
            <li key={row.id} class="card">
              <p class="card-nama">{row.tujuan}</p>
              <p class="card-kode mono">{row.id}</p>
              <p class="muted">
                {row.type_label} · {row.tanggal} · {row.barang} barang
              </p>
              <Button kind="primary" onClick={() => terima(row.id)} disabled={busy}>
                {busy ? 'Mengambil…' : 'Hitung retur ini'}
              </Button>
            </li>
          ))}
        </ul>
        <div class="pad center">
          <Button kind="plain" onClick={refresh} disabled={loading}>
            {loading ? 'Memuat…' : 'Muat ulang'}
          </Button>
        </div>
      </main>
    )
  }

  const list = retur.barang
  const counted = (row: CheckBarang) => saved.counts[row.barang]
  const isCounted = (row: CheckBarang) => counted(row) !== undefined
  const countedRows = list.filter(isCounted).length

  const keep = (next: Saved) => {
    setSaved(next)
    save(savedKey(retur.id), next)
  }

  const setCount = (row: CheckBarang, qty: number) => {
    const counts: { [barang: string]: number } = {}
    for (const key in saved.counts) {
      counts[key] = saved.counts[key]
    }
    counts[row.barang] = qty
    keep({ counts: counts, flagged: saved.flagged.filter((each) => each !== row.barang) })
    setToast('✓ ' + row.nama + ': ' + qty + ' ' + row.satuan)
    setView('list')
  }

  const openQty = (row: CheckBarang, scanned: boolean) => {
    setBarang(row)
    setFromScan(scanned)
    setDraft(scanned ? 1 : counted(row) || 0)
    setView('qty')
  }

  const openScan = (message: string) => {
    setScanMessage(message)
    setScanKey(scanKey + 1)
    setView('scan')
  }

  const onCode = (code: string) => {
    const match = list.filter((row) => row.barcode && row.barcode === code)[0]
    if (match) {
      openQty(match, true)
    } else {
      openScan('Barcode ' + code + ' tidak ada di retur ini. Sisihkan untuk admin, lalu scan barang lain.')
    }
  }

  const kirim = async (terimaSelisih: boolean) => {
    if (busy) {
      return
    }
    setBusy(true)
    setError('')
    try {
      const result = await selesaiRetur(
        retur.id,
        list.map((row) => ({ barang: row.barang, qty: counted(row) || 0 })),
        terimaSelisih,
      )
      forget(savedKey(retur.id))
      setView('list')
      setDone(result)
    } catch (caught) {
      const found = selisihOf(caught)
      if (found) {
        setSelisih(found)
        setView('selisih')
      } else {
        fail(caught)
      }
    }
    setBusy(false)
  }

  const hitungUlang = () => {
    keep({ counts: saved.counts, flagged: selisih ? selisih.selisih.map((row) => row.barang) : [] })
    setToast('Hitung ulang barang yang ditandai.')
    setView('list')
  }

  if (view === 'scan') {
    return <ScanView key={scanKey} title="Scan barang" message={scanMessage} onCode={onCode} onCancel={() => setView('list')} />
  }

  if (view === 'qty' && barang) {
    const existing = counted(barang) || 0
    const adding = fromScan && existing > 0
    return (
      <main class="page">
        <TopBar title="Hitung" onBack={() => setView('list')} backLabel="Kembali" />
        <div class="pad">
          <p class="card-nama">{barang.nama}</p>
          <p class="mono muted">{barang.barang}</p>
          {existing > 0 ? (
            <Notice>
              Sudah dihitung: <b>{existing}</b> {barang.satuan}
            </Notice>
          ) : null}
          <p class="strong">{adding ? 'Tambah berapa ' + barang.satuan + '?' : 'Berapa ' + barang.satuan + '?'}</p>
          <Stepper value={draft} min={0} onChange={setDraft} label={'Jumlah ' + barang.satuan} />
          {adding ? (
            <>
              <Button kind="primary" onClick={() => setCount(barang, existing + draft)}>
                Tambahkan (jadi {existing + draft})
              </Button>
              <Button onClick={() => setCount(barang, draft)}>Ganti jadi {draft}</Button>
            </>
          ) : (
            <Button kind="primary" onClick={() => setCount(barang, draft)}>
              Simpan
            </Button>
          )}
          <Button kind="plain" onClick={() => setView('list')}>
            Batal
          </Button>
        </div>
      </main>
    )
  }

  if (view === 'review') {
    const notCounted = list.filter((row) => !isCounted(row))
    return (
      <main class="page">
        <TopBar title="Periksa hitungan" onBack={() => setView('list')} backLabel="Kembali" />
        <div class="pad">
          <ul class="rows">
            {list.map((row) => (
              <li key={row.barang} class="row">
                <span class="row-name">{row.nama}</span>
                <span class={'row-qty' + (isCounted(row) ? '' : ' warn-text')}>
                  {counted(row) || 0} {row.satuan}
                </span>
              </li>
            ))}
          </ul>
          {notCounted.length ? <Notice kind="warn">{notCounted.length} barang belum dihitung, dikirim sebagai 0.</Notice> : null}
          {error ? <Notice kind="error">{error}</Notice> : null}
          <Button kind="primary" onClick={() => kirim(false)} disabled={busy}>
            {busy ? 'Mengirim…' : 'Kirim hitungan'}
          </Button>
          <Button kind="plain" onClick={() => setView('list')}>
            Kembali hitung
          </Button>
        </div>
      </main>
    )
  }

  if (view === 'selisih' && selisih) {
    return (
      <main class="page">
        <TopBar title="Belum sesuai" onBack={() => setView('list')} backLabel="Kembali" />
        <div class="pad">
          <Notice kind="warn">
            <p class="strong">Hitungan barang ini belum sesuai dengan retur:</p>
            <ul class="plain-list">
              {selisih.selisih.map((row) => (
                <li key={row.barang}>{row.nama}</li>
              ))}
            </ul>
          </Notice>
          <Button kind="huge" onClick={hitungUlang}>
            Hitung Ulang
          </Button>
          <p class="muted">Hitung lagi barang di atas.</p>
          {selisih.bisaTerima ? (
            <Button kind="danger" onClick={() => setView('terima')}>
              Terima Hitungan
            </Button>
          ) : (
            <Notice>
              Terima Hitungan tidak bisa dipilih: ada barang yang dihitung lebih dari retur. Hitung ulang; kalau barangnya
              memang lebih, sisihkan kelebihannya untuk admin dan hitung sesuai retur saja.
            </Notice>
          )}
        </div>
      </main>
    )
  }

  if (view === 'terima') {
    return (
      <main class="page">
        <TopBar title="Terima hitungan" onBack={() => setView('selisih')} backLabel="Kembali" />
        <div class="pad">
          <Notice kind="warn">
            Retur ditutup dengan jumlah yang Anda hitung. Hanya barang yang dihitung yang masuk ke gudang; sisanya
            dianggap tidak dikirim customer.
          </Notice>
          {error ? <Notice kind="error">{error}</Notice> : null}
          <Button kind="danger" onClick={() => kirim(true)} disabled={busy}>
            {busy ? 'Mengirim…' : 'Ya, kirim hitungan saya'}
          </Button>
          <Button kind="plain" onClick={() => setView('selisih')}>
            Kembali
          </Button>
        </div>
      </main>
    )
  }

  return (
    <main class="page">
      <TopBar title="Retur" onBack={goHome} right={<span class="count">{countedRows}/{list.length}</span>} />
      <div class="wo-head">
        <p class="mono">{retur.id}</p>
        <p class="strong">{retur.tujuan}</p>
        <p class="muted">
          {retur.type_label} · {retur.tanggal}
        </p>
      </div>
      <div class="pad">
        {toast ? <Notice kind="ok">{toast}</Notice> : null}
        {error ? <Notice kind="error">{error}</Notice> : null}
        <Button kind="huge" onClick={() => openScan('')}>
          Scan barcode
        </Button>
      </div>
      <ul class="cards">
        {list.map((row) => {
          const flagged = saved.flagged.indexOf(row.barang) >= 0
          return (
            <li key={row.barang} class={'card' + (isCounted(row) && !flagged ? ' card-done' : '') + (flagged ? ' card-flag' : '')}>
              <p class="card-nama">{row.nama}</p>
              <p class="card-kode mono">{row.barang}</p>
              {flagged ? <p class="warn-text strong">Cek lagi: hitungan belum sesuai</p> : null}
              {isCounted(row) ? (
                <div class="card-result">
                  <span>
                    Dihitung <b>{counted(row)}</b> {row.satuan}
                  </span>
                  <button type="button" class="link" onClick={() => openQty(row, false)}>
                    Ubah
                  </button>
                </div>
              ) : row.barcode ? (
                <p class="muted">Belum dihitung. Scan barcode-nya.</p>
              ) : (
                <Button onClick={() => openQty(row, false)}>Hitung (tanpa barcode)</Button>
              )}
            </li>
          )
        })}
      </ul>
      <div class="pad sticky-bottom">
        <Button kind="primary" onClick={() => setView('review')}>
          Selesai hitung
        </Button>
      </div>
    </main>
  )
}
