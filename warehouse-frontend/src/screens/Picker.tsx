import { useEffect, useState } from 'preact/hooks'

import {
  ApiError,
  isSignedOut,
  pickerState,
  selesaiWorkOrder,
  terimaWorkOrder,
  type Item,
  type PickerState,
  type SelesaiResult,
} from '../api.ts'
import { goHome, useLayer } from '../nav.ts'
import { forget, load, save } from '../storage.ts'
import { Button, Loading, Notice, Stepper, TopBar, messageOf, shortTime } from '../ui.tsx'

/** {reservasi id: qty found}, kept on the phone per work order. */
type Progress = { [claimId: string]: number }

type Step = 'list' | 'area' | 'confirm'

const progressKey = (workOrder: string) => 'pick:' + workOrder
const areaKey = 'pick:area'

/**
 * Picker (owner, 2026-12-17): Terima Work Order gives the oldest waiting one. The picker walks
 * the list (rak first, in order), marks each item taken or short, puts everything on a checker
 * area and presses Selesai; that closes every reservasi. A short item is written off as hilang.
 */
export function Picker(props: { onSignedOut: () => void }) {
  const [state, setState] = useState<PickerState | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState<Progress>({})
  const [editing, setEditing] = useState<number | null>(null)
  const [draft, setDraft] = useState(0)
  const [step, setStep] = useState<Step>('list')
  const [area, setArea] = useState('')
  const [done, setDone] = useState<SelesaiResult | null>(null)

  useLayer(step !== 'list', () => setStep('list'))

  const fail = (caught: unknown) => {
    if (isSignedOut(caught)) {
      props.onSignedOut()
    } else {
      setError(messageOf(caught))
    }
  }

  const show = (next: PickerState) => {
    setState(next)
    setProgress(next.work_order ? load<Progress>(progressKey(next.work_order.id), {}) : {})
    const saved = load<string>(areaKey, '')
    const areas = next.packing
    if (areas.some((each) => each.id === saved)) {
      setArea(saved)
    } else {
      setArea(areas.length === 1 ? areas[0].id : '')
    }
    setEditing(null)
    setStep('list')
  }

  const refresh = async () => {
    setLoading(true)
    setError('')
    try {
      show(await pickerState())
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
      show(await terimaWorkOrder())
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 404) {
        setInfo(caught.message)
        if (state) {
          setState({ work_order: null, antrian: 0, packing: state.packing })
        }
      } else {
        fail(caught)
      }
    }
    setBusy(false)
  }

  if (loading && !state) {
    return (
      <main class="page">
        <TopBar title="Picker" onBack={goHome} />
        <Loading />
      </main>
    )
  }

  if (!state) {
    return (
      <main class="page">
        <TopBar title="Picker" onBack={goHome} />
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
        <TopBar title="Picker" onBack={goHome} />
        <div class="pad center">
          <div class="big-check">✓</div>
          <h2>Work order selesai</h2>
          <p class="mono">{done.work_order}</p>
          <p>
            {done.packing
              ? 'Barang ada di area ' + done.packing + '. Checker akan menghitungnya.'
              : 'Tidak ada barang yang ketemu. Work order ditutup.'}
          </p>
          {done.kurang > 0 ? <Notice kind="warn">{done.kurang} barang tidak ketemu, dicatat hilang.</Notice> : null}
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
        <TopBar title="Picker" onBack={goHome} />
        <div class="pad center">
          <p class="lead">Anda belum punya work order.</p>
          <Button kind="huge" onClick={terima} disabled={busy}>
            {busy ? 'Mengambil…' : 'Terima Work Order'}
          </Button>
          <p class="muted">{state.antrian} work order menunggu</p>
          {info ? <Notice>{info}</Notice> : null}
          {error ? <Notice kind="error">{error}</Notice> : null}
          <Button kind="plain" onClick={refresh} disabled={loading}>
            {loading ? 'Memuat…' : 'Muat ulang'}
          </Button>
        </div>
      </main>
    )
  }

  const items = workOrder.items
  const isDone = (item: Item) => progress[String(item.id)] !== undefined
  const found = (item: Item) => progress[String(item.id)] || 0
  const doneCount = items.filter(isDone).length
  const allDone = doneCount === items.length
  const foundTotal = items.reduce((sum, item) => sum + found(item), 0)
  const short = items.filter((item) => found(item) < item.qty)
  const nextItem = items.filter((item) => !isDone(item))[0]
  const areaName = (state.packing.filter((each) => each.id === area)[0] || { nama: area }).nama

  const mark = (item: Item, qty: number) => {
    const next: Progress = {}
    for (const key in progress) {
      next[key] = progress[key]
    }
    next[String(item.id)] = qty
    setProgress(next)
    save(progressKey(workOrder.id), next)
    setEditing(null)
  }

  const unmark = (item: Item) => {
    const next: Progress = {}
    for (const key in progress) {
      if (key !== String(item.id)) {
        next[key] = progress[key]
      }
    }
    setProgress(next)
    save(progressKey(workOrder.id), next)
  }

  const selesai = async () => {
    if (busy) {
      return
    }
    setBusy(true)
    setError('')
    try {
      const result = await selesaiWorkOrder(
        workOrder.id,
        foundTotal > 0 ? area : '',
        items.map((item) => ({ id: item.id, qty: found(item) })),
      )
      forget(progressKey(workOrder.id))
      if (area) {
        save(areaKey, area)
      }
      setStep('list')
      setDone(result)
    } catch (caught) {
      fail(caught)
    }
    setBusy(false)
  }

  if (step === 'area') {
    return (
      <main class="page">
        <TopBar title="Area checker" onBack={() => setStep('list')} backLabel="Kembali" />
        <div class="pad">
          <p class="lead">Taruh semua barang di area checker, lalu pilih area itu:</p>
          {state.packing.length === 0 ? (
            <Notice kind="error">Belum ada area checker (lokasi PACKING yang aktif). Hubungi admin.</Notice>
          ) : null}
          <div class="choices">
            {state.packing.map((each) => (
              <button
                type="button"
                key={each.id}
                class={'choice' + (area === each.id ? ' choice-on' : '')}
                onClick={() => setArea(each.id)}
              >
                <span class="choice-title">{each.nama}</span>
                <span class="choice-sub">{each.id}</span>
              </button>
            ))}
          </div>
          <Button kind="primary" disabled={!area} onClick={() => setStep('confirm')}>
            Lanjut
          </Button>
        </div>
      </main>
    )
  }

  if (step === 'confirm') {
    return (
      <main class="page">
        <TopBar title="Selesai?" onBack={() => setStep('list')} backLabel="Kembali" />
        <div class="pad">
          <dl class="facts">
            <dt>Work order</dt>
            <dd class="mono">{workOrder.id}</dd>
            <dt>Barang diambil</dt>
            <dd>{foundTotal}</dd>
            {foundTotal > 0 ? (
              <>
                <dt>Ditaruh di</dt>
                <dd>{areaName}</dd>
              </>
            ) : null}
          </dl>
          {short.length ? (
            <Notice kind="warn">
              <p class="strong">Tidak ketemu (dicatat hilang):</p>
              <ul class="plain-list">
                {short.map((item) => (
                  <li key={item.id}>
                    {item.nama} di {item.lokasi}: ketemu {found(item)} dari {item.qty} {item.satuan}
                  </li>
                ))}
              </ul>
            </Notice>
          ) : (
            <Notice kind="ok">Semua barang ketemu.</Notice>
          )}
          {error ? <Notice kind="error">{error}</Notice> : null}
          <Button kind="primary" onClick={selesai} disabled={busy}>
            {busy ? 'Mengirim…' : 'Ya, selesai'}
          </Button>
          <Button kind="plain" onClick={() => setStep('list')}>
            Periksa lagi
          </Button>
        </div>
      </main>
    )
  }

  return (
    <main class="page">
      <TopBar title="Picker" onBack={goHome} right={<span class="count">{doneCount}/{items.length}</span>} />
      <div class="wo-head">
        <p class="mono">{workOrder.id}</p>
        <p class="strong">{workOrder.tujuan}</p>
        <p class="muted">Diterima {shortTime(workOrder.diterima)}</p>
      </div>
      {error ? (
        <div class="pad">
          <Notice kind="error">{error}</Notice>
          <Button kind="plain" onClick={refresh}>
            Muat ulang
          </Button>
        </div>
      ) : null}
      <ol class="cards">
        {items.map((item) => {
          const itemDone = isDone(item)
          return (
            <li key={item.id} class={'card' + (itemDone ? ' card-done' : '') + (item === nextItem ? ' card-next' : '')}>
              <p class="card-lokasi">
                {item.lokasi_nama || item.lokasi}
                {item.lokasi_nama && item.lokasi_nama !== item.lokasi ? <span class="card-lokasi-id"> {item.lokasi}</span> : null}
              </p>
              <p class="card-nama">{item.nama}</p>
              <p class="card-kode mono">{item.barang}</p>
              <p class="card-qty">
                Ambil <b>{item.qty}</b> {item.satuan}
              </p>
              {itemDone ? (
                <div class="card-result">
                  <span class={found(item) < item.qty ? 'warn-text' : 'ok-text'}>
                    {found(item) < item.qty ? 'Ketemu ' + found(item) + ' dari ' + item.qty : '✓ Sudah diambil'}
                  </span>
                  <button type="button" class="link" onClick={() => unmark(item)}>
                    Ubah
                  </button>
                </div>
              ) : editing === item.id ? (
                <div class="card-edit">
                  <p class="strong">Berapa yang ketemu?</p>
                  <Stepper value={draft} min={0} max={item.qty} onChange={setDraft} />
                  <Button kind="primary" onClick={() => mark(item, draft)}>
                    Simpan
                  </Button>
                  <Button kind="plain" onClick={() => setEditing(null)}>
                    Batal
                  </Button>
                </div>
              ) : (
                <div class="card-actions">
                  <Button kind="primary" onClick={() => mark(item, item.qty)}>
                    ✓ Sudah diambil
                  </Button>
                  <Button
                    onClick={() => {
                      setDraft(Math.max(0, item.qty - 1))
                      setEditing(item.id)
                    }}
                  >
                    Kurang
                  </Button>
                </div>
              )}
            </li>
          )
        })}
      </ol>
      <div class="pad sticky-bottom">
        <Button kind="primary" disabled={!allDone} onClick={() => setStep(foundTotal > 0 ? 'area' : 'confirm')}>
          {allDone
            ? foundTotal > 0
              ? 'Taruh di area checker'
              : 'Selesai'
            : 'Tandai semua barang dulu (' + doneCount + '/' + items.length + ')'}
        </Button>
      </div>
    </main>
  )
}
