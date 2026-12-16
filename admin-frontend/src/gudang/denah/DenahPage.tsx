import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import {
  Alert,
  App as AntApp,
  Badge,
  Button,
  InputNumber,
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
import { MasterApiError } from '../../masters/api.ts'
import type { RowError } from '../../masters/types.ts'
import { Errors } from '../../purchasing/shared.tsx'
import { errorsOf, formatWhen, getDenah, saveDenah } from '../api.ts'
import type { DenahData, RakLokasi } from '../api.ts'
import DenahCanvas, { MAX_SCALE, MIN_SCALE, fitView } from './DenahCanvas.tsx'
import type { Mode, Tool, View } from './DenahCanvas.tsx'
import { BentukPanel, LokasiPanel, MultiPanel, PalettePanel, PeriksaPanel, RakPanel } from './DenahPanel.tsx'
import type { Actions, AlignKind, Refused } from './DenahPanel.tsx'
import type { Doc, Pt, Rak } from './geometry.ts'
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
import type { Draft } from './model.ts'
import { check, clearDraft, docKey, draftDoc, fromApi, newUid, readDraft, toApi, useHistory, writeDraft } from './model.ts'

const EMPTY: Doc = { outline: [], rak: [] }
const SNAPS = [
  { value: 0, label: 'Tanpa grid' },
  { value: 5, label: 'Grid 5 cm' },
  { value: 10, label: 'Grid 10 cm' },
  { value: 25, label: 'Grid 25 cm' },
  { value: 50, label: 'Grid 50 cm' },
  { value: 100, label: 'Grid 1 m' },
]
const PASTE_OFFSET = 50

function isTyping(target: EventTarget | null) {
  const el = target as HTMLElement | null
  return !!el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))
}

/** Draw the gudang from above: its walls and every rak, each rak tied to its LokasiStock. */
export default function DenahPage() {
  const { message } = AntApp.useApp()
  const editor = useHistory(EMPTY)
  const { doc, commit } = editor
  const [data, setData] = useState<DenahData | null>(null)
  const [savedKey, setSavedKey] = useState(() => docKey(EMPTY))
  const [loadErrors, setLoadErrors] = useState<RowError[]>([])
  const [errors, setErrors] = useState<Refused[]>([])
  // Rak the server refused at the last save, as they were sent: one stays red until it is edited.
  const [refusedRak, setRefusedRak] = useState<Map<string, Rak>>(() => new Map())
  const [saving, setSaving] = useState(false)
  const [conflict, setConflict] = useState(false)
  const [draft, setDraft] = useState<Draft | null>(null)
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
  const bodyRef = useRef<HTMLDivElement>(null)

  const checks = useMemo(() => check(doc), [doc])
  const key = useMemo(() => docKey(doc), [doc])
  const dirty = data !== null && key !== savedKey
  const lokasi = useMemo(() => data?.lokasi ?? [], [data])
  const byId = useMemo(() => new Map(lokasi.map((row) => [row.id, row])), [lokasi])
  const placed = useMemo(
    () => new Map(doc.rak.flatMap((r, i) => (r.lokasi ? [[r.lokasi, i] as [string, number]] : []))),
    [doc.rak],
  )
  const selectedSet = useMemo(() => new Set(selected), [selected])
  const flagged = useMemo(
    () => new Set(doc.rak.filter((r) => refusedRak.get(r.uid) === r).map((r) => r.uid)),
    [doc.rak, refusedRak],
  )
  const openErrors = useMemo(() => errors.filter((item) => !item.uid || flagged.has(item.uid)), [errors, flagged])
  const selectedRak = useMemo(() => doc.rak.filter((r) => selectedSet.has(r.uid)), [doc.rak, selectedSet])

  // Loading, saving, drafts ------------------------------------------------------------------

  const load = useCallback(async () => {
    try {
      const next = await getDenah()
      const loaded = fromApi(next)
      setData(next)
      editor.reset(loaded)
      setSavedKey(docKey(loaded))
      setSelected([])
      setVertex(null)
      setDrawing(null)
      setErrors([])
      setRefusedRak(new Map())
      setConflict(false)
      setLoadErrors([])
      fitPending.current = true
      const stored = readDraft()
      if (stored && stored.versi === next.versi && docKey(draftDoc(stored)) !== docKey(loaded)) {
        setDraft(stored)
      } else {
        clearDraft()
        setDraft(null)
      }
    } catch (error: unknown) {
      setLoadErrors(errorsOf(error))
    }
  }, []) // editor.reset is stable

  useEffect(() => {
    void load()
  }, [load])

  const fit = useCallback(
    (target: Doc = doc) => {
      const points = [...target.outline, ...target.rak.flatMap(corners)]
      const box = points.length ? boxOf(points) : { minX: 0, minY: 0, maxX: 3000, maxY: 2000 }
      setView(fitView(box, size.w, size.h))
    },
    [doc, size],
  )

  useEffect(() => {
    if (fitPending.current && data) {
      fitPending.current = false
      fit()
    }
  }, [data, fit])

  // Keep unsaved work in the browser, so leaving the page does not lose it.
  useEffect(() => {
    if (!data || draft) {
      return
    }
    const timer = window.setTimeout(() => (dirty ? writeDraft(doc, data.versi) : clearDraft()), 400)
    return () => window.clearTimeout(timer)
  }, [doc, dirty, data, draft])

  useEffect(() => {
    if (!dirty) {
      return
    }
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  async function save() {
    if (!data || saving) {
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
    setSaving(true)
    setErrors([])
    setRefusedRak(new Map())
    const sent = doc
    try {
      const next = await saveDenah(toApi(sent, data.versi))
      setData(next)
      setSavedKey(docKey(sent))
      clearDraft()
      message.success(`Denah tersimpan (versi ${next.versi}).`)
    } catch (error: unknown) {
      if (error instanceof MasterApiError && error.status === 409) {
        setConflict(true)
        return
      }
      // Name each refused rak by its uid: list positions mean nothing to the user.
      const found = errorsOf(error).map((item) => ({
        uid: item.index != null ? (sent.rak[item.index]?.uid ?? null) : null,
        field: item.field,
        message: item.message,
      }))
      setErrors(found)
      setRefusedRak(new Map(sent.rak.filter((r) => found.some((item) => item.uid === r.uid)).map((r) => [r.uid, r])))
      setTab('periksa')
      message.error('Denah belum tersimpan. Lihat tab Periksa.')
    } finally {
      setSaving(false)
    }
  }

  function revert() {
    if (!data) {
      return
    }
    const loaded = fromApi(data)
    editor.reset(loaded)
    setSavedKey(docKey(loaded))
    setSelected([])
    setVertex(null)
    setDrawing(null)
    setErrors([])
    setRefusedRak(new Map())
    clearDraft()
  }

  function restoreDraft() {
    if (!draft) {
      return
    }
    const restored = draftDoc(draft)
    commit(restored)
    setDraft(null)
    fit(restored)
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

  function addRak(at?: Pt, lokasiId?: string) {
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
    setData((current) =>
      current && {
        ...current,
        lokasi: [...current.lokasi.filter((item) => item.id !== row.id), row].sort((a, b) => a.id.localeCompare(b.id)),
      },
    )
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
  }, [data !== null, draft, conflict])

  // Render ------------------------------------------------------------------------------------

  if (!data) {
    return (
      <div className="page-card">
        <Typography.Title level={3}>Denah Gudang</Typography.Title>
        {loadErrors.length ? <Errors errors={loadErrors} /> : <Spin />}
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
            {data.versi
              ? `Versi ${data.versi} · disimpan ${formatWhen(data.diubah)}${data.diubah_oleh ? ` oleh ${data.diubah_oleh.nama || data.diubah_oleh.id}` : ''}`
              : 'Belum pernah disimpan'}
          </Typography.Text>
        </div>
        <div className="toolbar">
          {dirty ? <Tag color="orange">Belum disimpan</Tag> : <Tag color="green">Tersimpan</Tag>}
          <Popconfirm title="Buang semua perubahan sejak simpan terakhir?" disabled={!dirty} onConfirm={revert}>
            <Button disabled={!dirty}>Buang perubahan</Button>
          </Popconfirm>
          <Tooltip title="Ctrl+S">
            <Button type="primary" loading={saving} disabled={!dirty} onClick={() => void save()}>
              Simpan
            </Button>
          </Tooltip>
        </div>
      </div>

      {draft ? (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          title={`Ada perubahan denah yang belum disimpan dari ${formatWhen(draft.at)}.`}
          action={
            <span className="denah-row">
              <Button size="small" type="primary" onClick={restoreDraft}>
                Pulihkan
              </Button>
              <Button
                size="small"
                onClick={() => {
                  clearDraft()
                  setDraft(null)
                }}
              >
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
          title="Denah sudah diubah orang lain sejak halaman ini dibuka, jadi perubahan Anda tidak disimpan."
          description="Muat versi terbaru lalu ulangi perubahan Anda. Perubahan di halaman ini akan hilang."
          action={
            <Button size="small" danger onClick={() => void load()}>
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
              <Typography.Title level={5}>Mulai denah gudang</Typography.Title>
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
                label: `Lokasi (${lokasi.length - placed.size})`,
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
