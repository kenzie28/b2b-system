import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import {
  Alert,
  App as AntApp,
  Badge,
  Button,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Segmented,
  Select,
  Spin,
  Switch,
  Tabs,
  Tag,
  Tooltip,
  Typography,
} from 'antd'
import { RequestError } from '../../api/client.ts'
import { errorsOf } from '../../api/errors.ts'
import type { RowError } from '../../api/errors.ts'
import { Errors } from '../../components/Errors.tsx'
import { createBlok, deleteBlok, formatWhen, getBlok, getDenah, renameBlok, saveBlok } from '../api.ts'
import type { DenahBlokData, RakLokasi } from '../api.ts'
import DenahCanvas, { MAX_SCALE, MIN_SCALE, fitView } from './DenahCanvas.tsx'
import type { Mode, Tool, View } from './DenahCanvas.tsx'
import { BentukPanel, LokasiPanel, MultiPanel, PalettePanel, PeriksaPanel, RakPanel } from './DenahPanel.tsx'
import type { Actions, AlignKind, PlacedMap, Refused } from './DenahPanel.tsx'
import {
  BATAS,
  boxOf,
  clamp,
  corners,
  norm360,
  rakBox,
  raksOverlap,
  rectangle,
  rot,
  selfIntersects,
  snap,
  unionBox,
} from './geometry.ts'
import type { Doc, Pt, Rak } from './geometry.ts'
import {
  check,
  clearDraft,
  docKey,
  draftDoc,
  fromApi,
  makeEditor,
  newHistory,
  newUid,
  readDraft,
  toApi,
  writeDraft,
} from './model.ts'
import type { Draft, History } from './model.ts'

const EMPTY: Doc = { outline: [], rak: [] }
const EMPTY_HISTORY = newHistory(EMPTY)
const NO_ERRORS: Refused[] = []
const NO_REFUSED = new Map<string, Rak>()
const SNAPS = [
  { value: 0, label: 'Tanpa grid' },
  { value: 5, label: 'Grid 5 cm' },
  { value: 10, label: 'Grid 10 cm' },
  { value: 25, label: 'Grid 25 cm' },
  { value: 50, label: 'Grid 50 cm' },
  { value: 100, label: 'Grid 1 m' },
]
const PASTE_OFFSET = 50

/** Keys typed into a field or a dialog are not plan shortcuts. */
function isTyping(target: EventTarget | null) {
  const el = target as HTMLElement | null
  return (
    !!el &&
    (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName) || !!el.closest?.('.ant-modal, .ant-popover'))
  )
}

/**
 * One blok as the page holds it. Each blok keeps its own undo history, saved copy and refused rows,
 * so switching blok loses nothing; each is saved on its own.
 */
interface BlokState {
  id: number
  /** The blok as last loaded or saved: its versi is the one the next save is made from. */
  server: DenahBlokData
  history: History
  savedKey: string
  errors: Refused[]
  /** Rak the server refused at the last save, as they were sent: one stays red until it is edited. */
  refusedRak: Map<string, Rak>
  conflict: boolean
  draft: Draft | null
}

function blokState(server: DenahBlokData): BlokState {
  const loaded = fromApi(server)
  const stored = readDraft(server.id)
  let draft: Draft | null = null
  if (stored && stored.versi === server.versi && docKey(draftDoc(stored)) !== docKey(loaded)) {
    draft = stored
  } else {
    clearDraft(server.id)
  }
  return {
    id: server.id,
    server,
    history: newHistory(loaded),
    savedKey: docKey(loaded),
    errors: NO_ERRORS,
    refusedRak: NO_REFUSED,
    conflict: false,
    draft,
  }
}

const isDirty = (b: BlokState) => docKey(b.history.present) !== b.savedKey

/** Draw the gudang from above, one blok (floor) at a time: its walls and every rak, each tied to its LokasiStock. */
export default function DenahPage() {
  const { message, modal } = AntApp.useApp()
  const [bloks, setBloks] = useState<BlokState[] | null>(null)
  const [activeId, setActiveId] = useState<number | null>(null)
  const [lokasi, setLokasi] = useState<RakLokasi[]>([])
  const [loadErrors, setLoadErrors] = useState<RowError[]>([])
  const [saving, setSaving] = useState<number | null>(null)
  const [namaDialog, setNamaDialog] = useState<{ blok: number | null; nama: string } | null>(null)
  const [namaErrors, setNamaErrors] = useState<RowError[]>([])
  const [namaBusy, setNamaBusy] = useState(false)
  const [mode, setMode] = useState<Mode>('rak')
  const [tool, setTool] = useState<Tool>('pilih')
  const [selected, setSelected] = useState<string[]>([])
  const [vertex, setVertex] = useState<number | null>(null)
  const [drawing, setDrawing] = useState<Pt[] | null>(null)
  const [snapStep, setSnapStep] = useState(10)
  const [view, setView] = useState<View>({ tx: 40, ty: 40, scale: 0.25 })
  const [size, setSize] = useState({ w: 800, h: 600 })
  const [showIsi, setShowIsi] = useState(false)
  const [tab, setTab] = useState('properti')
  const [newSize, setNewSize] = useState({ panjang: 200, lebar: 60 })
  const [emptySize, setEmptySize] = useState({ panjang: 30, lebar: 20 })
  const clipboard = useRef<Rak[]>([])
  const pasteCount = useRef(0)
  const fitPending = useRef(false)
  const focusPending = useRef<string | null>(null)
  const views = useRef(new Map<number, View>())
  const bodyRef = useRef<HTMLDivElement>(null)

  /** Change one blok; the list stays the same object when nothing changed. */
  const patchBlok = useCallback((id: number, fn: (b: BlokState) => BlokState) => {
    setBloks((list) => {
      if (!list) {
        return list
      }
      let changed = false
      const next = list.map((b) => {
        if (b.id !== id) {
          return b
        }
        const updated = fn(b)
        changed ||= updated !== b
        return updated
      })
      return changed ? next : list
    })
  }, [])

  const active = bloks?.find((b) => b.id === activeId) ?? null
  const activeRef = useRef(activeId)
  activeRef.current = activeId
  const editor = useMemo(
    () =>
      makeEditor(active?.history ?? EMPTY_HISTORY, (fn) => {
        if (activeId !== null) {
          patchBlok(activeId, (b) => {
            const history = fn(b.history)
            return history === b.history ? b : { ...b, history }
          })
        }
      }),
    [active?.history, activeId, patchBlok],
  )
  const { doc, commit } = editor
  const data = active?.server ?? null
  const errors = active?.errors ?? NO_ERRORS
  const refusedRak = active?.refusedRak ?? NO_REFUSED
  const conflict = active?.conflict ?? false
  const draft = active?.draft ?? null

  const checks = useMemo(() => check(doc), [doc])
  const dirty = active !== null && isDirty(active)
  const dirtyIds = useMemo(() => new Set((bloks ?? []).filter(isDirty).map((b) => b.id)), [bloks])
  const byId = useMemo(() => new Map(lokasi.map((row) => [row.id, row])), [lokasi])
  // Every lokasi on the plan. Another blok counts what it has now and what it last saved: either
  // way the lokasi is not free until that blok lets it go and is saved.
  const placed: PlacedMap = useMemo(() => {
    const map: PlacedMap = new Map()
    for (const b of bloks ?? []) {
      if (b.id !== activeId) {
        for (const r of [...b.server.rak, ...b.history.present.rak]) {
          if (r.lokasi) {
            map.set(r.lokasi, { here: false, blok: b.server.nama })
          }
        }
      }
    }
    for (const r of doc.rak) {
      if (r.lokasi) {
        map.set(r.lokasi, { here: true, blok: data?.nama ?? '' })
      }
    }
    return map
  }, [bloks, activeId, doc.rak, data?.nama])
  const selectedSet = useMemo(() => new Set(selected), [selected])
  const flagged = useMemo(
    () => new Set(doc.rak.filter((r) => refusedRak.get(r.uid) === r).map((r) => r.uid)),
    [doc.rak, refusedRak],
  )
  const openErrors = useMemo(() => errors.filter((item) => !item.uid || flagged.has(item.uid)), [errors, flagged])
  const selectedRak = useMemo(() => doc.rak.filter((r) => selectedSet.has(r.uid)), [doc.rak, selectedSet])

  // Loading, saving, drafts ------------------------------------------------------------------

  useEffect(() => {
    let live = true
    getDenah()
      .then((next) => {
        if (!live) {
          return
        }
        setLokasi(next.lokasi)
        setBloks(next.blok.map(blokState))
        setActiveId(next.blok[0]?.id ?? null)
        fitPending.current = true
      })
      .catch((error: unknown) => live && setLoadErrors(errorsOf(error)))
    return () => {
      live = false
    }
  }, [])

  const fit = useCallback(
    (target: Doc = doc) => {
      const points = [...target.outline, ...target.rak.flatMap(corners)]
      const box = points.length ? boxOf(points) : { minX: 0, minY: 0, maxX: 3000, maxY: 2000 }
      setView(fitView(box, size.w, size.h))
    },
    [doc, size],
  )

  useEffect(() => {
    if (fitPending.current && active) {
      fitPending.current = false
      fit()
    }
  }, [active, fit])

  // Keep unsaved work in the browser, one draft per blok, so leaving the page does not lose it.
  const activeVersi = data?.versi ?? 0
  useEffect(() => {
    if (activeId === null || draft) {
      return
    }
    const timer = window.setTimeout(() => (dirty ? writeDraft(activeId, doc, activeVersi) : clearDraft(activeId)), 400)
    return () => window.clearTimeout(timer)
  }, [doc, dirty, activeId, activeVersi, draft])

  const anyDirty = dirtyIds.size > 0
  useEffect(() => {
    if (!anyDirty) {
      return
    }
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [anyDirty])

  function showBlok(id: number | null) {
    setActiveId(id)
    setSelected([])
    setVertex(null)
    setDrawing(null)
    const kept = id === null ? undefined : views.current.get(id)
    if (kept) {
      setView(kept)
    } else {
      fitPending.current = true
    }
  }

  /** Show another blok. Its history, view and unsaved changes are as it was left. */
  function switchBlok(id: number, lokasiId?: string) {
    if (id !== activeId) {
      if (active) {
        views.current.set(active.id, view)
        if (dirty && !draft) {
          writeDraft(active.id, doc, active.server.versi)
        }
      }
      showBlok(id)
    }
    focusPending.current = lokasiId ?? null
  }

  async function save() {
    if (!active || saving === active.id) {
      return
    }
    if (drawing) {
      message.warning('Selesaikan dulu gambar bentuk gudang.')
      return
    }
    if (doc.outline.length < 3) {
      message.error('Buat bentuk gudang dulu.')
      setTab('periksa')
      return
    }
    if (checks.crossing) {
      message.error('Dinding gudang saling berpotongan. Perbaiki di mode Bentuk gudang.')
      setTab('periksa')
      return
    }
    const { id, server } = active
    setSaving(id)
    patchBlok(id, (b) => ({ ...b, errors: NO_ERRORS, refusedRak: NO_REFUSED }))
    const sent = doc
    try {
      const next = await saveBlok(id, toApi(sent, server.versi))
      setLokasi(next.lokasi)
      patchBlok(id, (b) => ({ ...b, server: next.blok, savedKey: docKey(sent), draft: null }))
      clearDraft(id)
      message.success(`${next.blok.nama} tersimpan (versi ${next.blok.versi}).`)
    } catch (error: unknown) {
      if (error instanceof RequestError && error.status === 409) {
        patchBlok(id, (b) => ({ ...b, conflict: true }))
        return
      }
      // Name each refused rak by its uid: list positions mean nothing to the user.
      const found = errorsOf(error).map((item) => ({
        uid: item.index != null ? (sent.rak[item.index]?.uid ?? null) : null,
        field: item.field,
        message: item.message,
      }))
      const refused = new Map(sent.rak.filter((r) => found.some((item) => item.uid === r.uid)).map((r) => [r.uid, r]))
      patchBlok(id, (b) => ({ ...b, errors: found, refusedRak: refused }))
      if (activeRef.current === id) {
        setTab('periksa')
      }
      message.error(`${server.nama} belum tersimpan. Lihat tab Periksa di blok itu.`)
    } finally {
      setSaving((current) => (current === id ? null : current))
    }
  }

  function revert() {
    if (!active) {
      return
    }
    const loaded = fromApi(active.server)
    patchBlok(active.id, (b) => ({
      ...b,
      history: newHistory(loaded),
      savedKey: docKey(loaded),
      errors: NO_ERRORS,
      refusedRak: NO_REFUSED,
    }))
    setSelected([])
    setVertex(null)
    setDrawing(null)
    clearDraft(active.id)
  }

  /** Load one blok again as it is saved now; its unsaved changes are dropped. */
  async function reloadBlok(id: number) {
    try {
      const next = await getBlok(id)
      clearDraft(id)
      const fresh = blokState(next.blok)
      setLokasi(next.lokasi)
      patchBlok(id, () => fresh)
      if (id === activeId) {
        setSelected([])
        setVertex(null)
        setDrawing(null)
      }
    } catch (error: unknown) {
      if (error instanceof RequestError && error.status === 404) {
        dropBlok(id)
        message.warning('Blok ini sudah dihapus orang lain.')
        return
      }
      message.error(errorsOf(error)[0]?.message ?? 'Blok tidak bisa dimuat.')
    }
  }

  function restoreDraft() {
    if (!active?.draft) {
      return
    }
    const restored = draftDoc(active.draft)
    commit(restored)
    patchBlok(active.id, (b) => ({ ...b, draft: null }))
    fit(restored)
  }

  function dismissDraft() {
    if (active) {
      clearDraft(active.id)
      patchBlok(active.id, (b) => ({ ...b, draft: null }))
    }
  }

  // Blok --------------------------------------------------------------------------------------

  function dropBlok(id: number) {
    clearDraft(id)
    views.current.delete(id)
    const list = bloks ?? []
    const index = list.findIndex((b) => b.id === id)
    const rest = list.filter((b) => b.id !== id)
    setBloks(rest)
    if (id === activeId) {
      showBlok(rest[Math.min(index, rest.length - 1)]?.id ?? null)
    }
  }

  async function submitNama() {
    if (!namaDialog || namaBusy) {
      return
    }
    setNamaBusy(true)
    setNamaErrors([])
    try {
      if (namaDialog.blok === null) {
        const next = await createBlok(namaDialog.nama)
        const state = blokState(next.blok)
        setLokasi(next.lokasi)
        setBloks((list) => [...(list ?? []), state])
        switchBlok(next.blok.id)
        message.success(`Blok ${next.blok.nama} dibuat.`)
      } else {
        const next = await renameBlok(namaDialog.blok, namaDialog.nama)
        // Only the name: the plan this page holds stays at the versi it was loaded from.
        patchBlok(namaDialog.blok, (b) => ({ ...b, server: { ...b.server, nama: next.blok.nama } }))
      }
      setNamaDialog(null)
    } catch (error: unknown) {
      setNamaErrors(errorsOf(error))
    } finally {
      setNamaBusy(false)
    }
  }

  function confirmDelete(id: number) {
    const b = bloks?.find((item) => item.id === id)
    if (!b) {
      return
    }
    const count = b.server.rak.length
    modal.confirm({
      title: `Hapus blok ${b.server.nama}?`,
      content:
        `Bentuk dan ${count} rak di blok ini ikut terhapus; lokasi yang tertaut jadi bebas.` +
        (isDirty(b) ? ' Perubahan yang belum disimpan juga hilang.' : '') +
        ' Ini tidak bisa dibatalkan.',
      okText: 'Hapus',
      okButtonProps: { danger: true },
      cancelText: 'Batal',
      onOk: async () => {
        try {
          await deleteBlok(id)
        } catch (error: unknown) {
          if (!(error instanceof RequestError && error.status === 404)) {
            message.error(errorsOf(error)[0]?.message ?? 'Blok tidak bisa dihapus.')
            return
          }
        }
        dropBlok(id)
        message.success(`Blok ${b.server.nama} dihapus.`)
      },
    })
  }

  // View --------------------------------------------------------------------------------------

  function viewCenter(): Pt {
    return { x: (size.w / 2 - view.tx) / view.scale, y: (size.h / 2 - view.ty) / view.scale }
  }

  function zoomBy(factor: number) {
    setView((current) => {
      const scale = clamp(current.scale * factor, MIN_SCALE, MAX_SCALE)
      const k = scale / current.scale
      const cx = size.w / 2
      const cy = size.h / 2
      return { scale, tx: cx - (cx - current.tx) * k, ty: cy - (cy - current.ty) * k }
    })
  }

  function focus(uid: string) {
    const r = doc.rak.find((item) => item.uid === uid)
    if (!r) {
      return
    }
    setMode('rak')
    setDrawing(null)
    setSelected([uid])
    setView((current) => {
      const scale = clamp(Math.max(current.scale, 90 / Math.max(r.panjang, r.lebar)), MIN_SCALE, MAX_SCALE)
      return { scale, tx: size.w / 2 - r.x * scale, ty: size.h / 2 - r.y * scale }
    })
  }

  // Rak edits ---------------------------------------------------------------------------------

  const updateRak = (fn: (list: Rak[]) => Rak[], mergeKey?: string) => commit((d) => ({ ...d, rak: fn(d.rak) }), mergeKey)

  /** A spot near `at` where a new rak does not stand on another one. */
  function freeSpot(at: Pt, panjang: number, lebar: number): Pt {
    const step = snapStep || 1
    for (let i = 0; i < 40; i++) {
      const spot = {
        x: snap(at.x - panjang / 2, step) + panjang / 2,
        y: snap(at.y - lebar / 2 + i * (lebar + 40), step) + lebar / 2,
      }
      const probe: Rak = { uid: '', label: '', ...spot, panjang, lebar, rotasi: 0, lokasi: null }
      if (!doc.rak.some((r) => raksOverlap(r, probe))) {
        return spot
      }
    }
    return at
  }

  /** False, with a message, when `lokasiId` stands on another blok: it must be freed there first. */
  function freeHere(lokasiId: string | null | undefined) {
    const at = lokasiId ? placed.get(lokasiId) : undefined
    if (at && !at.here) {
      message.warning(`${lokasiId} ada di blok ${at.blok}. Lepas dari sana dan simpan blok itu dulu.`)
      return false
    }
    return true
  }

  function addRak(at?: Pt, lokasiId?: string) {
    if (!freeHere(lokasiId)) {
      return
    }
    const { panjang, lebar } = newSize
    const step = snapStep || 1
    const spot = at
      ? { x: snap(at.x - panjang / 2, step) + panjang / 2, y: snap(at.y - lebar / 2, step) + lebar / 2 }
      : freeSpot(viewCenter(), panjang, lebar)
    const rak: Rak = {
      uid: newUid(),
      label: '',
      x: clamp(spot.x, -BATAS, BATAS),
      y: clamp(spot.y, -BATAS, BATAS),
      panjang,
      lebar,
      rotasi: 0,
      lokasi: lokasiId ?? null,
    }
    updateRak((list) => [...list.map((r) => (lokasiId && r.lokasi === lokasiId ? { ...r, lokasi: null } : r)), rak])
    setMode('rak')
    setDrawing(null)
    setVertex(null)
    setSelected([rak.uid])
  }

  function link(uid: string, lokasiId: string | null) {
    if (!freeHere(lokasiId)) {
      return
    }
    const other = lokasiId ? doc.rak.find((r) => r.lokasi === lokasiId && r.uid !== uid) : undefined
    updateRak((list) =>
      list.map((r) => (r.uid === uid ? { ...r, lokasi: lokasiId } : lokasiId && r.lokasi === lokasiId ? { ...r, lokasi: null } : r)),
    )
    if (other) {
      message.info(`${lokasiId} dipindah dari rak lain ke rak ini.`)
    }
  }

  function removeSelected() {
    if (!selected.length) {
      return
    }
    updateRak((list) => list.filter((r) => !selectedSet.has(r.uid)))
    setSelected([])
  }

  function addCopies(copies: Rak[]) {
    updateRak((list) => [...list, ...copies])
    setSelected(copies.map((r) => r.uid))
  }

  function duplicate() {
    if (!selectedRak.length) {
      return
    }
    // One rak: the next bay along its length. Many: the whole group again to the right.
    const offset =
      selectedRak.length === 1
        ? rot({ x: selectedRak[0].panjang, y: 0 }, selectedRak[0].rotasi)
        : (() => {
            const box = unionBox(selectedRak.map(rakBox))!
            return { x: box.maxX - box.minX, y: 0 }
          })()
    addCopies(selectedRak.map((r) => ({ ...r, uid: newUid(), x: r.x + offset.x, y: r.y + offset.y, lokasi: null })))
  }

  function copy() {
    clipboard.current = selectedRak.map((r) => ({ ...r }))
    pasteCount.current = 0
    if (selectedRak.length) {
      message.info(`${selectedRak.length} rak disalin.`)
    }
  }

  function paste() {
    if (!clipboard.current.length) {
      return
    }
    pasteCount.current += 1
    const offset = PASTE_OFFSET * pasteCount.current
    addCopies(clipboard.current.map((r) => ({ ...r, uid: newUid(), x: r.x + offset, y: r.y + offset, lokasi: null })))
  }

  function nudge(dx: number, dy: number) {
    if (mode === 'bentuk') {
      if (vertex === null) {
        return
      }
      commit((d) => ({ ...d, outline: d.outline.map((p, i) => (i === vertex ? { x: p.x + dx, y: p.y + dy } : p)) }), 'nudge')
      return
    }
    updateRak((list) => list.map((r) => (selectedSet.has(r.uid) ? { ...r, x: r.x + dx, y: r.y + dy } : r)), 'nudge')
  }

  /** Turn the selection as one group around its centre. */
  function rotateSelected(delta: number) {
    if (!selectedRak.length) {
      return
    }
    const box = unionBox(selectedRak.map(rakBox))!
    const c = { x: (box.minX + box.maxX) / 2, y: (box.minY + box.maxY) / 2 }
    updateRak((list) =>
      list.map((r) => {
        if (!selectedSet.has(r.uid)) {
          return r
        }
        const v = rot({ x: r.x - c.x, y: r.y - c.y }, delta)
        return { ...r, x: c.x + v.x, y: c.y + v.y, rotasi: norm360(r.rotasi + delta) }
      }),
    )
  }

  function align(kind: AlignKind) {
    const boxes = new Map(selectedRak.map((r) => [r.uid, rakBox(r)]))
    const u = unionBox([...boxes.values()])
    if (!u) {
      return
    }
    updateRak((list) =>
      list.map((r) => {
        const b = boxes.get(r.uid)
        if (!b) {
          return r
        }
        const shift = {
          kiri: { x: u.minX - b.minX, y: 0 },
          kanan: { x: u.maxX - b.maxX, y: 0 },
          tengahX: { x: (u.minX + u.maxX) / 2 - (b.minX + b.maxX) / 2, y: 0 },
          atas: { x: 0, y: u.minY - b.minY },
          bawah: { x: 0, y: u.maxY - b.maxY },
          tengahY: { x: 0, y: (u.minY + u.maxY) / 2 - (b.minY + b.maxY) / 2 },
        }[kind]
        return { ...r, x: r.x + shift.x, y: r.y + shift.y }
      }),
    )
  }

  /** Equal gaps between the selected rak along one axis; the two ends stay. */
  function distribute(axis: 'x' | 'y') {
    const lo = axis === 'x' ? 'minX' : 'minY'
    const hi = axis === 'x' ? 'maxX' : 'maxY'
    const items = selectedRak.map((r) => ({ r, b: rakBox(r) })).sort((a, b) => a.b[lo] - b.b[lo])
    if (items.length < 3) {
      return
    }
    const start = items[0].b[lo]
    const end = Math.max(...items.map((item) => item.b[hi]))
    const gap = (end - start - items.reduce((sum, item) => sum + item.b[hi] - item.b[lo], 0)) / (items.length - 1)
    const shift = new Map<string, number>()
    let cursor = start
    for (const item of items) {
      shift.set(item.r.uid, cursor - item.b[lo])
      cursor += item.b[hi] - item.b[lo] + gap
    }
    updateRak((list) =>
      list.map((r) => (shift.has(r.uid) ? { ...r, [axis]: r[axis] + shift.get(r.uid)! } : r)),
    )
  }

  function array(uid: string, count: number, gap: number, axis: 'x' | 'y') {
    const r = doc.rak.find((item) => item.uid === uid)
    if (!r) {
      return
    }
    // Beside: along its length. Behind: away from its front.
    const step = rot(axis === 'x' ? { x: r.panjang + gap, y: 0 } : { x: 0, y: -(r.lebar + gap) }, r.rotasi)
    const copies = Array.from({ length: count }, (_, i) => ({
      ...r,
      uid: newUid(),
      x: r.x + step.x * (i + 1),
      y: r.y + step.y * (i + 1),
      lokasi: null,
    }))
    updateRak((list) => [...list, ...copies])
    setSelected([uid, ...copies.map((c) => c.uid)])
  }

  function linkSequential(startId: string) {
    const targets = selectedRak.filter((r) => !r.lokasi)
    const pool = lokasi.filter((row) => !placed.has(row.id) && row.id >= startId)
    if (!targets.length || !pool.length) {
      return
    }
    const xs = targets.map((r) => r.x)
    const ys = targets.map((r) => r.y)
    const across = Math.max(...xs) - Math.min(...xs) >= Math.max(...ys) - Math.min(...ys)
    const order = [...targets].sort((a, b) => (across ? a.x - b.x || a.y - b.y : a.y - b.y || a.x - b.x))
    const assign = new Map(order.slice(0, pool.length).map((r, i) => [r.uid, pool[i].id]))
    updateRak((list) => list.map((r) => (assign.has(r.uid) ? { ...r, lokasi: assign.get(r.uid)! } : r)))
    const ids = [...assign.values()]
    const left = order.length - assign.size
    message.success(
      `${assign.size} rak ditautkan: ${ids[0]}${ids.length > 1 ? ` sampai ${ids[ids.length - 1]}` : ''}.` +
        (left ? ` ${left} rak belum kebagian lokasi.` : ''),
    )
  }

  function lokasiCreated(row: RakLokasi, linkTo?: string) {
    setLokasi((current) => [...current.filter((item) => item.id !== row.id), row].sort((a, b) => a.id.localeCompare(b.id)))
    if (linkTo) {
      link(linkTo, row.id)
    }
    message.success(`Lokasi ${row.id} dibuat.`)
  }

  // Outline -----------------------------------------------------------------------------------

  function setRectangle(panjang: number, lebar: number) {
    const outline = rectangle(panjang, lebar)
    const next = { ...doc, outline }
    commit(next)
    setVertex(null)
    setDrawing(null)
    if (!doc.outline.length) {
      fit(next)
    }
  }

  function startDrawing() {
    setMode('bentuk')
    setSelected([])
    setVertex(null)
    setDrawing([])
  }

  function finishDrawing(points: Pt[]) {
    if (points.length < 3) {
      return
    }
    if (selfIntersects(points)) {
      message.error('Dinding saling berpotongan. Hapus titik terakhir (Backspace) dan ulangi.')
      return
    }
    const next = { ...doc, outline: points }
    commit(next)
    setDrawing(null)
    if (!doc.outline.length) {
      fit(next)
    }
  }

  function moveVertex(index: number, point: Pt) {
    commit(
      (d) => ({
        ...d,
        outline: d.outline.map((p, i) => (i === index ? { x: clamp(point.x, -BATAS, BATAS), y: clamp(point.y, -BATAS, BATAS) } : p)),
      }),
      `v${index}`,
    )
  }

  function deleteVertex(index: number) {
    if (doc.outline.length <= 3) {
      return
    }
    commit((d) => ({ ...d, outline: d.outline.filter((_, i) => i !== index) }))
    setVertex(null)
  }

  function switchMode(next: Mode) {
    setMode(next)
    setDrawing(null)
    setVertex(null)
    if (next === 'bentuk') {
      setSelected([])
      setTab('properti')
    }
  }

  const actions: Actions = {
    updateRak: (uid, patch, field) => updateRak((list) => list.map((r) => (r.uid === uid ? { ...r, ...patch } : r)), `${uid}:${field}`),
    updateMany: (uids, patch, field) => {
      const set = new Set(uids)
      updateRak((list) => list.map((r) => (set.has(r.uid) ? { ...r, ...patch } : r)), `many:${field}`)
    },
    link,
    remove: removeSelected,
    duplicate,
    rotate: rotateSelected,
    align,
    distribute,
    array,
    linkSequential,
    focus,
    focusLokasi: (id) => {
      const r = doc.rak.find((item) => item.lokasi === id)
      if (r) {
        focus(r.uid)
        return
      }
      const other = bloks?.find((b) => b.history.present.rak.some((item) => item.lokasi === id))
      if (other) {
        switchBlok(other.id, id)
      }
    },
    place: (id) => addRak(undefined, id),
    addRak: () => addRak(),
    lokasiCreated,
    rectangle: setRectangle,
    startDrawing,
    moveVertex,
    deleteVertex,
  }

  // Keyboard ----------------------------------------------------------------------------------

  const onKey = (event: KeyboardEvent) => {
    if (isTyping(event.target) || !data) {
      return
    }
    const ctrl = event.ctrlKey || event.metaKey
    const k = event.key.toLowerCase()
    if (ctrl && k === 's') {
      event.preventDefault()
      void save()
      return
    }
    if (drawing) {
      if (event.key === 'Enter') {
        finishDrawing(drawing)
      } else if (event.key === 'Escape') {
        setDrawing(null)
      } else if (event.key === 'Backspace') {
        event.preventDefault()
        setDrawing(drawing.slice(0, -1))
      }
      return
    }
    if (ctrl && k === 'z') {
      event.preventDefault()
      if (event.shiftKey) {
        editor.redo()
      } else {
        editor.undo()
      }
      return
    }
    if (ctrl && k === 'y') {
      event.preventDefault()
      editor.redo()
      return
    }
    const arrows: Record<string, [number, number]> = {
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
    }
    if (arrows[event.key]) {
      event.preventDefault()
      const step = (snapStep || 1) * (event.shiftKey ? 10 : 1)
      nudge(arrows[event.key][0] * step, arrows[event.key][1] * step)
      return
    }
    if (mode === 'bentuk') {
      if ((event.key === 'Delete' || event.key === 'Backspace') && vertex !== null) {
        event.preventDefault()
        deleteVertex(vertex)
      } else if (event.key === 'Escape') {
        setVertex(null)
      }
      return
    }
    if (ctrl && k === 'a') {
      event.preventDefault()
      setSelected(doc.rak.map((r) => r.uid))
    } else if (ctrl && k === 'd') {
      event.preventDefault()
      duplicate()
    } else if (ctrl && k === 'c') {
      copy()
    } else if (ctrl && k === 'v') {
      paste()
    } else if (event.key === 'Delete' || event.key === 'Backspace') {
      event.preventDefault()
      removeSelected()
    } else if (event.key === 'Escape') {
      setSelected([])
    } else if (k === 'r' && !ctrl) {
      rotateSelected(event.shiftKey ? -90 : 90)
    }
  }
  // After switching blok to show a lokasi: select its rak once that blok is on screen.
  useEffect(() => {
    const id = focusPending.current
    if (id === null || fitPending.current) {
      return
    }
    focusPending.current = null
    const r = doc.rak.find((item) => item.lokasi === id)
    if (r) {
      focus(r.uid)
    }
  })

  const keyRef = useRef(onKey)
  keyRef.current = onKey
  useEffect(() => {
    const listener = (event: KeyboardEvent) => keyRef.current(event)
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [])

  // The plan fills the window below the toolbar (which wraps on narrow screens).
  useLayoutEffect(() => {
    const body = bodyRef.current
    if (!body) {
      return
    }
    const place = () => {
      const top = body.getBoundingClientRect().top + window.scrollY
      body.style.setProperty('--denah-h', `${Math.max(480, window.innerHeight - top - 40)}px`)
    }
    place()
    window.addEventListener('resize', place)
    return () => window.removeEventListener('resize', place)
  }, [data !== null, draft !== null, conflict])

  // Render ------------------------------------------------------------------------------------

  const namaModal = namaDialog ? (
    <Modal
      open
      title={namaDialog.blok === null ? 'Blok baru' : 'Ubah nama blok'}
      okText={namaDialog.blok === null ? 'Buat' : 'Simpan'}
      cancelText="Batal"
      confirmLoading={namaBusy}
      onOk={() => void submitNama()}
      onCancel={() => setNamaDialog(null)}
    >
      <Typography.Paragraph type="secondary">
        Satu blok untuk tiap lantai atau ruang yang bentuknya berbeda. Tiap blok disimpan sendiri.
      </Typography.Paragraph>
      <Input
        autoFocus
        maxLength={40}
        value={namaDialog.nama}
        placeholder="Contoh: Lantai 2"
        onChange={(event) => setNamaDialog({ ...namaDialog, nama: event.target.value })}
        onPressEnter={() => void submitNama()}
      />
      {namaErrors.length ? <Errors errors={namaErrors} /> : null}
    </Modal>
  ) : null
  const openNama = (blok: number | null, nama: string) => {
    setNamaErrors([])
    setNamaDialog({ blok, nama })
  }

  if (!bloks || !data) {
    return (
      <div className="page-card">
        <Typography.Title level={3}>Denah Gudang</Typography.Title>
        {loadErrors.length ? (
          <Errors errors={loadErrors} />
        ) : !bloks ? (
          <Spin />
        ) : (
          <div className="denah-first">
            <Typography.Paragraph>
              Denah dibuat per blok: satu untuk tiap lantai atau ruang yang bentuknya berbeda.
            </Typography.Paragraph>
            <Button type="primary" onClick={() => openNama(null, 'Lantai 1')}>
              Buat blok pertama
            </Button>
          </div>
        )}
        {namaModal}
      </div>
    )
  }

  const problems = checks.overlap.size + checks.outside.size + (checks.crossing ? 1 : 0) + openErrors.length
  const single = selectedRak.length === 1 ? selectedRak[0] : undefined
  const singleIndex = single ? doc.rak.indexOf(single) : -1

  let properti
  if (mode === 'bentuk') {
    properti = (
      <BentukPanel
        doc={doc}
        vertex={vertex}
        drawing={drawing}
        actions={actions}
        onFinishDrawing={() => drawing && finishDrawing(drawing)}
        onCancelDrawing={() => setDrawing(null)}
      />
    )
  } else if (single) {
    properti = <RakPanel rak={single} index={singleIndex} lokasi={lokasi} byId={byId} placed={placed} actions={actions} />
  } else if (selectedRak.length > 1) {
    properti = <MultiPanel raks={selectedRak} lokasi={lokasi} placed={placed} actions={actions} />
  } else {
    properti = <PalettePanel doc={doc} newSize={newSize} onNewSize={setNewSize} actions={actions} />
  }

  return (
    <div className="page-card denah-page">
      <div className="page-heading">
        <div>
          <Typography.Title level={3}>Denah Gudang</Typography.Title>
          <Typography.Text type="secondary">
            {data.nama} ·{' '}
            {data.versi
              ? `versi ${data.versi} · disimpan ${formatWhen(data.diubah)}${data.diubah_oleh ? ` oleh ${data.diubah_oleh.nama || data.diubah_oleh.id}` : ''}`
              : 'belum pernah disimpan'}
          </Typography.Text>
        </div>
        <div className="toolbar">
          {dirty ? <Tag color="orange">Belum disimpan</Tag> : <Tag color="green">Tersimpan</Tag>}
          <Popconfirm title={`Buang semua perubahan ${data.nama} sejak simpan terakhir?`} disabled={!dirty} onConfirm={revert}>
            <Button disabled={!dirty}>Buang perubahan</Button>
          </Popconfirm>
          <Tooltip title={`Simpan ${data.nama} saja (Ctrl+S)`}>
            <Button type="primary" loading={saving === data.id} disabled={!dirty} onClick={() => void save()}>
              Simpan
            </Button>
          </Tooltip>
        </div>
      </div>

      <Tabs
        type="editable-card"
        size="small"
        className="denah-blok-tabs"
        activeKey={String(activeId)}
        onChange={(key) => switchBlok(Number(key))}
        onEdit={(target, action) => {
          if (action === 'add') {
            openNama(null, `Lantai ${bloks.length + 1}`)
          } else if (typeof target === 'string') {
            confirmDelete(Number(target))
          }
        }}
        addIcon={<Tooltip title="Tambah blok">+ Blok</Tooltip>}
        items={bloks.map((b) => ({
          key: String(b.id),
          label: (
            <span
              className="denah-blok-tab"
              onDoubleClick={() => openNama(b.id, b.server.nama)}
              title="Klik dua kali untuk mengganti nama"
            >
              {b.server.nama}
              {dirtyIds.has(b.id) ? (
                <Tooltip title="Belum disimpan">
                  <i className="denah-dirty-dot" />
                </Tooltip>
              ) : null}
            </span>
          ),
          closable: true,
        }))}
        tabBarExtraContent={
          <Button size="small" type="text" onClick={() => openNama(data.id, data.nama)}>
            Ubah nama
          </Button>
        }
      />
      {namaModal}

      {draft ? (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          title={`Ada perubahan ${data.nama} yang belum disimpan dari ${formatWhen(draft.at)}.`}
          action={
            <span className="denah-row">
              <Button size="small" type="primary" onClick={restoreDraft}>
                Pulihkan
              </Button>
              <Button size="small" onClick={dismissDraft}>
                Buang
              </Button>
            </span>
          }
        />
      ) : null}
      {conflict ? (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          title={`${data.nama} sudah diubah orang lain sejak halaman ini dibuka, jadi perubahan Anda tidak disimpan.`}
          description={`Muat versi terbaru ${data.nama} lalu ulangi perubahan Anda. Perubahan di blok ini akan hilang; blok lain tidak tersentuh.`}
          action={
            <Button size="small" danger onClick={() => void reloadBlok(data.id)}>
              Muat versi terbaru
            </Button>
          }
        />
      ) : null}

      <div className="denah-toolbar">
        <Segmented
          value={mode}
          onChange={(value) => switchMode(value as Mode)}
          options={[
            { value: 'rak', label: 'Rak' },
            { value: 'bentuk', label: 'Bentuk gudang' },
          ]}
        />
        <Segmented
          value={tool}
          onChange={(value) => setTool(value as Tool)}
          options={[
            { value: 'pilih', label: 'Pilih' },
            { value: 'geser', label: 'Geser' },
          ]}
        />
        <span className="denah-row">
          <Tooltip title="Batal (Ctrl+Z)">
            <Button disabled={!editor.canUndo} onClick={editor.undo}>
              ↶
            </Button>
          </Tooltip>
          <Tooltip title="Ulangi (Ctrl+Y)">
            <Button disabled={!editor.canRedo} onClick={editor.redo}>
              ↷
            </Button>
          </Tooltip>
        </span>
        {mode === 'rak' ? (
          <Button onClick={() => addRak()}>+ Rak</Button>
        ) : (
          <Button onClick={startDrawing} disabled={!!drawing}>
            ✎ Gambar ulang
          </Button>
        )}
        <Select value={snapStep} onChange={setSnapStep} options={SNAPS} style={{ width: 130 }} />
        <span className="denah-row">
          <Tooltip title="Perkecil (scroll)">
            <Button onClick={() => zoomBy(1 / 1.25)}>−</Button>
          </Tooltip>
          <Tooltip title="Perbesar (scroll)">
            <Button onClick={() => zoomBy(1.25)}>+</Button>
          </Tooltip>
          <Tooltip title="Tampilkan seluruh gudang">
            <Button onClick={() => fit()}>Pas</Button>
          </Tooltip>
        </span>
        <span className="denah-row">
          <Switch size="small" checked={showIsi} onChange={setShowIsi} />
          <span>Isi stock</span>
        </span>
        <span className="denah-legend">
          <i className="tertaut" /> tertaut
          <i className="belum" /> belum ditautkan
          <i className="nonaktif" /> nonaktif
          <i className="masalah" /> bertumpuk / di luar
        </span>
      </div>

      <div className="denah-body" ref={bodyRef}>
        <DenahCanvas
          editor={editor}
          mode={mode}
          tool={tool}
          selected={selected}
          onSelect={(uids) => {
            setSelected(uids)
            if (uids.length && tab === 'periksa') {
              setTab('properti')
            }
          }}
          vertex={vertex}
          onVertex={setVertex}
          drawing={drawing}
          onDrawing={setDrawing}
          onDrawn={finishDrawing}
          snapStep={snapStep}
          view={view}
          onView={setView}
          onSize={setSize}
          checks={checks}
          flagged={flagged}
          lokasi={byId}
          showIsi={showIsi}
          onDrop={(payload, at, target) => {
            if (payload.kind === 'lokasi' && target) {
              link(target, payload.id)
              setSelected([target])
              return
            }
            addRak(at, payload.kind === 'lokasi' ? payload.id : undefined)
          }}
        >
          {!doc.outline.length && !doc.rak.length && !drawing ? (
            <div className="denah-empty">
              <Typography.Title level={5}>Mulai denah {data.nama}</Typography.Title>
              <Typography.Paragraph type="secondary">Buat bentuk lantai gudang dulu, lalu taruh raknya.</Typography.Paragraph>
              <div className="denah-row">
                <InputNumber
                  value={emptySize.panjang}
                  min={1}
                  max={1000}
                  suffix="m"
                  style={{ width: 100 }}
                  onChange={(v) => setEmptySize({ ...emptySize, panjang: v ?? emptySize.panjang })}
                />
                <span>×</span>
                <InputNumber
                  value={emptySize.lebar}
                  min={1}
                  max={1000}
                  suffix="m"
                  style={{ width: 100 }}
                  onChange={(v) => setEmptySize({ ...emptySize, lebar: v ?? emptySize.lebar })}
                />
                <Button type="primary" onClick={() => setRectangle(emptySize.panjang * 100, emptySize.lebar * 100)}>
                  Buat persegi panjang
                </Button>
              </div>
              <Button type="link" onClick={startDrawing}>
                atau gambar bentuknya sendiri (bentuk L, dll.)
              </Button>
            </div>
          ) : null}
        </DenahCanvas>

        <aside className="denah-side">
          <Tabs
            size="small"
            activeKey={tab}
            onChange={setTab}
            items={[
              { key: 'properti', label: mode === 'bentuk' ? 'Bentuk' : 'Properti', children: properti },
              {
                key: 'lokasi',
                label: `Lokasi (${lokasi.filter((row) => !placed.has(row.id)).length})`,
                children: <LokasiPanel lokasi={lokasi} placed={placed} actions={actions} />,
              },
              {
                key: 'periksa',
                label: (
                  <Badge count={problems} size="small" offset={[8, -2]}>
                    <span>Periksa</span>
                  </Badge>
                ),
                children: (
                  <PeriksaPanel doc={doc} checks={checks} lokasi={lokasi} placed={placed} errors={openErrors} actions={actions} />
                ),
              },
            ]}
          />
        </aside>
      </div>
    </div>
  )
}
