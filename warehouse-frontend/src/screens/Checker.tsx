import { useEffect, useState } from 'preact/hooks'

import {
  ApiError,
  checkWorkOrder,
  checkerState,
  isSignedOut,
  selesaiCheck,
  selisihOf,
  type CheckBarang,
  type CheckerResult,
  type CheckerState,
  type Selisih,
} from '../api.ts'
import { goHome, useLayer } from '../nav.ts'
import { forget, load, save } from '../storage.ts'
import { Button, Loading, Notice, Stepper, TopBar, messageOf } from '../ui.tsx'
import { ScanView } from './ScanView.tsx'

/** The checker's own count per barang, and the barang flagged by Cari Barang; kept on the phone. */
interface Saved {
  counts: { [barang: string]: number }
  flagged: string[]
}

type View = 'list' | 'scan' | 'qty' | 'review' | 'selisih' | 'terima'

const savedKey = (workOrder: string) => 'cek:' + workOrder
const EMPTY: Saved = { counts: {}, flagged: [] }

/**
 * Checker (owner, 2026-12-17): Check Work Order gives the oldest picked one, with the picker's
 * name. The checker scans each barang and types how many: a blind count, the work order's qty
 * is never shown. Kirim compares it; a barang that differs is named (no qty), and the checker
 * chooses Cari Barang (count again) or Barang Tidak Ketemu (send the count as it is). The count
 * becomes the work order's final qty and its Surat Jalan, which the admin prints.
 */
export function Checker(props: { onSignedOut: () => void }) {
  const [state, setState] = useState<CheckerState | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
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
  const [done, setDone] = useState<CheckerResult | null>(null)

  useLayer(view !== 'list', () => setView('list'))

  const fail = (caught: unknown) => {
    if (isSignedOut(caught)) {
      props.onSignedOut()
    } else {
      setError(messageOf(caught))
    }
  }

  const show = (next: CheckerState) => {
    setState(next)
    setSaved(next.work_order ? load<Saved>(savedKey(next.work_order.id), EMPTY) : EMPTY)
    setView('list')
    setToast('')
  }

  const refresh = async () => {
    setLoading(true)
    setError('')
    try {
      show(await checkerState())
    } catch (caught) {
      fail(caught)
    }
    setLoading(false)
  }

  useEffect(() => {
    refresh()
  }, [])

  const terima = async () => {
    if (busy) {
      return
    }
    setBusy(true)
    setError('')
    setInfo('')
    try {
      show(await checkWorkOrder())
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 404) {
        setInfo(caught.message)
        setState({ work_order: null, antrian: 0 })
      } else {
        fail(caught)
      }
    }
    setBusy(false)
  }

  if (loading && !state) {
    return (
      <main class="page">
        <TopBar title="Checker" onBack={goHome} />
        <Loading />
      </main>
    )
  }

  if (!state) {
    return (
      <main class="page">
        <TopBar title="Checker" onBack={goHome} />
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
        <TopBar title="Checker" onBack={goHome} />
        <div class="pad center">
          <div class="big-check">✓</div>
          <h2>Selesai dicek</h2>
          <p class="mono">{done.work_order}</p>
          {done.surat_jalan ? (
            <>
              <p>Surat Jalan dibuat:</p>
              <p class="mono strong">{done.surat_jalan}</p>
              <p class="muted">Admin akan mencetaknya.</p>
            </>
          ) : (
            <p>Tidak ada barang yang dihitung. Work order ditutup tanpa Surat Jalan.</p>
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

  const workOrder = state.work_order
  if (!workOrder) {
    return (
      <main class="page">
        <TopBar title="Checker" onBack={goHome} />
        <div class="pad center">
          <p class="lead">Anda belum mengecek work order.</p>
          <Button kind="huge" onClick={terima} disabled={busy}>
            {busy ? 'Mengambil…' : 'Check Work Order'}
          </Button>
          <p class="muted">{state.antrian} work order menunggu dicek</p>
          {info ? <Notice>{info}</Notice> : null}
          {error ? <Notice kind="error">{error}</Notice> : null}
          <Button kind="plain" onClick={refresh} disabled={loading}>
            {loading ? 'Memuat…' : 'Muat ulang'}
          </Button>
        </div>
      </main>
    )
  }

  const list = workOrder.barang
  const counted = (row: CheckBarang) => saved.counts[row.barang]
  const isCounted = (row: CheckBarang) => counted(row) !== undefined
  const countedRows = list.filter(isCounted).length

  const keep = (next: Saved) => {
    setSaved(next)
    save(savedKey(workOrder.id), next)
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
      openScan('Barcode ' + code + ' tidak ada di work order ini. Scan barang lain.')
    }
  }

  const kirim = async (terimaSelisih: boolean) => {
    if (busy) {
      return
    }
    setBusy(true)
    setError('')
    try {
      const result = await selesaiCheck(
        workOrder.id,
        list.map((row) => ({ barang: row.barang, qty: counted(row) || 0 })),
        terimaSelisih,
      )
      forget(savedKey(workOrder.id))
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

  const cariBarang = () => {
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
            <p class="strong">Hitungan barang ini belum sesuai dengan work order:</p>
            <ul class="plain-list">
              {selisih.selisih.map((row) => (
                <li key={row.barang}>{row.nama}</li>
              ))}
            </ul>
          </Notice>
          <Button kind="huge" onClick={cariBarang}>
            Cari Barang
          </Button>
          <p class="muted">Cari lagi di area checker dan hitung ulang barang di atas.</p>
          {selisih.bisaTerima ? (
            <Button kind="danger" onClick={() => setView('terima')}>
              Barang Tidak Ketemu
            </Button>
          ) : (
            <Notice>
              Barang Tidak Ketemu tidak bisa dipilih: ada barang yang dihitung lebih dari work order. Hitung ulang; kalau
              barangnya memang lebih, sisihkan kelebihannya dan hitung yang dikirim saja.
            </Notice>
          )}
        </div>
      </main>
    )
  }

  if (view === 'terima') {
    return (
      <main class="page">
        <TopBar title="Barang tidak ketemu" onBack={() => setView('selisih')} backLabel="Kembali" />
        <div class="pad">
          <Notice kind="warn">
            Work order dikirim dengan jumlah yang Anda hitung. Barang yang kurang dicatat hilang, dan Surat Jalan dibuat
            dengan jumlah ini.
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
      <TopBar title="Checker" onBack={goHome} right={<span class="count">{countedRows}/{list.length}</span>} />
      <div class="wo-head">
        <p class="mono">{workOrder.id}</p>
        <p class="strong">{workOrder.tujuan}</p>
        <p class="picker-name">
          Dipick oleh <b>{workOrder.picker_nama || workOrder.picker}</b>
        </p>
        {workOrder.area ? <p class="muted">Area {workOrder.area}</p> : null}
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
