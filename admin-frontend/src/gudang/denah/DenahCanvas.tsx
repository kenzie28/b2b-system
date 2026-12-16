import { useEffect, useMemo, useRef, useState } from 'react'
import type { DragEvent as ReactDragEvent, MouseEvent as ReactMouseEvent, PointerEvent as ReactPointerEvent, ReactNode } from 'react'
import type { RakLokasi } from '../api.ts'
import type { Box, Doc, Pt, Rak } from './geometry.ts'
import {
  BATAS,
  MAX_UKURAN,
  MIN_UKURAN,
  clamp,
  fmtM,
  norm360,
  rakBox,
  rakContains,
  snap,
  toLocal,
  toWorld,
  unionBox,
} from './geometry.ts'
import type { Checks, DndPayload, Editor } from './model.ts'
import { DND_TYPE, dndPayload, endDnd } from './model.ts'

export type Mode = 'rak' | 'bentuk'
export type Tool = 'pilih' | 'geser'

/** screen = world * scale + (tx, ty); scale is pixels per centimetre. */
export interface View {
  tx: number
  ty: number
  scale: number
}

export const MIN_SCALE = 0.01
export const MAX_SCALE = 6

export function fitView(box: Box, width: number, height: number, pad = 56): View {
  const w = Math.max(box.maxX - box.minX, 100)
  const h = Math.max(box.maxY - box.minY, 100)
  const scale = clamp(Math.min((width - pad * 2) / w, (height - pad * 2) / h), MIN_SCALE, MAX_SCALE)
  return {
    scale,
    tx: width / 2 - ((box.minX + box.maxX) / 2) * scale,
    ty: height / 2 - ((box.minY + box.maxY) / 2) * scale,
  }
}

type Drag =
  | { kind: 'pan'; startX: number; startY: number; view: View }
  | {
      kind: 'move'
      base: Doc
      start: Pt
      startX: number
      startY: number
      uids: Set<string>
      anchor: Box
      union: Box
      candX: number[]
      candY: number[]
      moved: boolean
      clickSelect: string | null
    }
  | { kind: 'resize'; base: Doc; uid: string; hx: number; hy: number }
  | { kind: 'rotate'; base: Doc; uid: string }
  | { kind: 'marquee'; start: Pt; additive: string[] }
  | { kind: 'vertex'; base: Doc; outline: Pt[]; index: number }

interface Props {
  editor: Editor
  mode: Mode
  tool: Tool
  selected: string[]
  onSelect: (uids: string[]) => void
  vertex: number | null
  onVertex: (index: number | null) => void
  drawing: Pt[] | null
  onDrawing: (points: Pt[]) => void
  onDrawn: (points: Pt[]) => void
  snapStep: number
  view: View
  onView: (next: View | ((view: View) => View)) => void
  onSize: (size: { w: number; h: number }) => void
  checks: Checks
  /** rak the server refused at the last save */
  flagged: Set<string>
  lokasi: Map<string, RakLokasi>
  showIsi: boolean
  onDrop: (payload: DndPayload, at: Pt, target: string | null) => void
  children?: ReactNode
}

const HANDLES: [number, number][] = [
  [-1, -1], [0, -1], [1, -1], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0],
]
const RESIZE_CURSORS = ['ew-resize', 'nwse-resize', 'ns-resize', 'nesw-resize']
const NICE = [5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000]
const MAJOR: Record<number, number> = {
  5: 50, 10: 100, 25: 100, 50: 500, 100: 500, 250: 1000, 500: 5000, 1000: 5000,
  2500: 10000, 5000: 50000, 10000: 50000, 25000: 100000, 50000: 100000,
}
const GUIDE_PX = 8

function resizeCursor(hx: number, hy: number, rotasi: number) {
  const angle = (Math.atan2(hy, hx) * 180) / Math.PI + rotasi
  return RESIZE_CURSORS[((Math.round(angle / 45) % 4) + 4) % 4]
}

function isTyping(target: EventTarget | null) {
  const el = target as HTMLElement | null
  return !!el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))
}

function nearestLine(values: number[], candidates: number[], threshold: number) {
  let best: { delta: number; line: number } | null = null
  for (const value of values) {
    for (const line of candidates) {
      const delta = line - value
      if (Math.abs(delta) < threshold && (!best || Math.abs(delta) < Math.abs(best.delta))) {
        best = { delta, line }
      }
    }
  }
  return best
}

const pointsAttr = (points: Pt[]) => points.map((p) => `${p.x},${p.y}`).join(' ')

/** The plan: an SVG in centimetres, panned and zoomed by `view`. */
export default function DenahCanvas(props: Props) {
  const {
    editor, mode, tool, selected, onSelect, vertex, onVertex, drawing, onDrawing, onDrawn,
    view, onView, checks, flagged, lokasi, showIsi, onDrop, children,
  } = props
  const doc = editor.doc
  const wrapRef = useRef<HTMLDivElement>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const readoutRef = useRef<HTMLDivElement>(null)
  const drag = useRef<Drag | null>(null)
  const [size, setSize] = useState({ w: 800, h: 600 })
  const [marquee, setMarquee] = useState<Box | null>(null)
  const marqueeRef = useRef<Box | null>(null)
  const [guides, setGuides] = useState<{ x: number[]; y: number[] }>({ x: [], y: [] })
  const [tip, setTip] = useState<{ x: number; y: number; text: string } | null>(null)
  const [hover, setHover] = useState<Pt | null>(null)
  const [dropTarget, setDropTarget] = useState<string | null>(null)
  const [space, setSpace] = useState(false)
  const [dragging, setDragging] = useState<Drag['kind'] | null>(null)

  // Handlers read the latest values through refs: a drag outlives many renders.
  const latest = useRef(props)
  latest.current = props
  const viewRef = useRef(view)
  viewRef.current = view

  useEffect(() => {
    const wrap = wrapRef.current
    if (!wrap) {
      return
    }
    const observer = new ResizeObserver(([entry]) => {
      const next = { w: Math.max(200, entry.contentRect.width), h: Math.max(200, entry.contentRect.height) }
      setSize(next)
      latest.current.onSize(next)
    })
    observer.observe(wrap)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    const svg = svgRef.current
    if (!svg) {
      return
    }
    const onWheel = (event: WheelEvent) => {
      event.preventDefault()
      const rect = svg.getBoundingClientRect()
      const cx = event.clientX - rect.left
      const cy = event.clientY - rect.top
      const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 400 : 1
      const factor = Math.exp(-event.deltaY * unit * (event.ctrlKey ? 0.01 : 0.0015))
      latest.current.onView((current) => {
        const scale = clamp(current.scale * factor, MIN_SCALE, MAX_SCALE)
        const k = scale / current.scale
        return { scale, tx: cx - (cx - current.tx) * k, ty: cy - (cy - current.ty) * k }
      })
    }
    svg.addEventListener('wheel', onWheel, { passive: false })
    return () => svg.removeEventListener('wheel', onWheel)
  }, [])

  useEffect(() => {
    const down = (event: KeyboardEvent) => {
      if (event.key === ' ' && !isTyping(event.target)) {
        event.preventDefault()
        setSpace(true)
      }
    }
    const up = (event: KeyboardEvent) => {
      if (event.key === ' ') {
        setSpace(false)
      }
    }
    const blur = () => setSpace(false)
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    window.addEventListener('blur', blur)
    return () => {
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
      window.removeEventListener('blur', blur)
    }
  }, [])

  function pointOf(event: { clientX: number; clientY: number }): Pt {
    const rect = svgRef.current!.getBoundingClientRect()
    const v = viewRef.current
    return { x: (event.clientX - rect.left - v.tx) / v.scale, y: (event.clientY - rect.top - v.ty) / v.scale }
  }

  function tipAt(event: { clientX: number; clientY: number }, text: string) {
    const rect = svgRef.current!.getBoundingClientRect()
    setTip({ x: event.clientX - rect.left + 14, y: event.clientY - rect.top + 14, text })
  }

  function rakAt(p: Pt) {
    const list = latest.current.editor.doc.rak
    for (let i = list.length - 1; i >= 0; i--) {
      if (rakContains(list[i], p)) {
        return list[i].uid
      }
    }
    return null
  }

  /** A clicked or dragged outline point: on the grid, and lined up with its neighbours when close. */
  function placePoint(p: Pt, neighbours: Pt[], free: boolean, straight: Pt | null): { point: Pt; gx: number[]; gy: number[] } {
    const step = latest.current.snapStep
    let point = free ? { x: Math.round(p.x), y: Math.round(p.y) } : { x: snap(p.x, step), y: snap(p.y, step) }
    const gx: number[] = []
    const gy: number[] = []
    if (straight) {
      // Shift: a straight wall from the last point.
      if (Math.abs(p.x - straight.x) < Math.abs(p.y - straight.y)) {
        point = { ...point, x: straight.x }
        gx.push(straight.x)
      } else {
        point = { ...point, y: straight.y }
        gy.push(straight.y)
      }
    }
    if (!free) {
      const threshold = GUIDE_PX / viewRef.current.scale
      const bx = nearestLine([p.x], neighbours.map((n) => n.x), threshold)
      const by = nearestLine([p.y], neighbours.map((n) => n.y), threshold)
      if (bx && !gx.length) {
        point = { ...point, x: bx.line }
        gx.push(bx.line)
      }
      if (by && !gy.length) {
        point = { ...point, y: by.line }
        gy.push(by.line)
      }
    }
    return {
      point: { x: clamp(point.x, -BATAS, BATAS), y: clamp(point.y, -BATAS, BATAS) },
      gx,
      gy,
    }
  }

  function drawPoint(p: Pt, event: { altKey: boolean; shiftKey: boolean }) {
    const points = latest.current.drawing ?? []
    const last = points[points.length - 1] ?? null
    const neighbours = [last, points[0]].filter(Boolean) as Pt[]
    return placePoint(p, neighbours, event.altKey, event.shiftKey ? last : null)
  }

  function startDrag(next: Drag) {
    drag.current = next
    setDragging(next.kind)
  }

  function onPointerDown(event: ReactPointerEvent<SVGSVGElement>) {
    if (event.button === 2) {
      return
    }
    const svg = svgRef.current!
    const p = pointOf(event)
    const el = (event.target as Element).closest('[data-role]') as SVGElement | null
    const role = el?.dataset.role
    const { editor: ed, selected: sel } = latest.current

    if (event.button === 1 || tool === 'geser' || space) {
      event.preventDefault()
      svg.setPointerCapture(event.pointerId)
      startDrag({ kind: 'pan', startX: event.clientX, startY: event.clientY, view: viewRef.current })
      return
    }
    if (drawing) {
      const points = drawing
      const { point } = drawPoint(p, event)
      const first = points[0]
      const last = points[points.length - 1]
      const nearFirst = first && Math.hypot(point.x - first.x, point.y - first.y) * view.scale < 10
      if (points.length >= 3 && (nearFirst || (last && last.x === point.x && last.y === point.y))) {
        onDrawn(points)
      } else if (!last || last.x !== point.x || last.y !== point.y) {
        onDrawing([...points, point])
      }
      return
    }
    svg.setPointerCapture(event.pointerId)

    if (mode === 'bentuk') {
      if (role === 'vertex') {
        const index = Number(el!.dataset.i)
        onVertex(index)
        startDrag({ kind: 'vertex', base: ed.doc, outline: ed.doc.outline, index })
      } else if (role === 'mid') {
        // Pull a new corner out of the middle of a wall.
        const index = Number(el!.dataset.i) + 1
        const outline = [...ed.doc.outline]
        const a = outline[index - 1]
        const b = outline[index % outline.length]
        outline.splice(index, 0, { x: Math.round((a.x + b.x) / 2), y: Math.round((a.y + b.y) / 2) })
        const base = ed.doc
        ed.preview({ ...base, outline })
        onVertex(index)
        startDrag({ kind: 'vertex', base, outline, index })
      } else {
        onVertex(null)
        startDrag({ kind: 'pan', startX: event.clientX, startY: event.clientY, view: viewRef.current })
      }
      return
    }

    if (role === 'handle' && sel.length === 1) {
      const [hx, hy] = (el!.dataset.h ?? '0,0').split(',').map(Number)
      startDrag({ kind: 'resize', base: ed.doc, uid: sel[0], hx, hy })
      return
    }
    if (role === 'rotate' && sel.length === 1) {
      startDrag({ kind: 'rotate', base: ed.doc, uid: sel[0] })
      return
    }
    if (role === 'rak') {
      const uid = el!.dataset.uid!
      let next = sel
      let clickSelect: string | null = null
      if (event.shiftKey || event.ctrlKey || event.metaKey) {
        next = sel.includes(uid) ? sel.filter((u) => u !== uid) : [...sel, uid]
        onSelect(next)
        if (!next.includes(uid)) {
          return
        }
      } else if (!sel.includes(uid)) {
        next = [uid]
        onSelect(next)
      } else if (sel.length > 1) {
        clickSelect = uid
      }
      const uids = new Set(next)
      const boxes = new Map(ed.doc.rak.map((r) => [r.uid, rakBox(r)]))
      const others = ed.doc.rak.filter((r) => !uids.has(r.uid)).map((r) => boxes.get(r.uid)!)
      startDrag({
        kind: 'move',
        base: ed.doc,
        start: p,
        startX: event.clientX,
        startY: event.clientY,
        uids,
        anchor: boxes.get(uid)!,
        union: unionBox([...uids].map((u) => boxes.get(u)!).filter(Boolean))!,
        candX: [...others.flatMap((b) => [b.minX, (b.minX + b.maxX) / 2, b.maxX]), ...ed.doc.outline.map((q) => q.x)],
        candY: [...others.flatMap((b) => [b.minY, (b.minY + b.maxY) / 2, b.maxY]), ...ed.doc.outline.map((q) => q.y)],
        moved: false,
        clickSelect,
      })
      return
    }
    const additive = event.shiftKey || event.ctrlKey || event.metaKey
    if (!additive) {
      onSelect([])
    }
    startDrag({ kind: 'marquee', start: p, additive: additive ? sel : [] })
  }

  function onPointerMove(event: ReactPointerEvent<SVGSVGElement>) {
    const p = pointOf(event)
    if (readoutRef.current) {
      readoutRef.current.textContent = `x ${fmtM(p.x)} · y ${fmtM(p.y)}`
    }
    const d = drag.current
    if (!d) {
      if (drawing) {
        setHover(drawPoint(p, event).point)
      }
      return
    }
    const ed = latest.current.editor
    const step = latest.current.snapStep
    const threshold = GUIDE_PX / viewRef.current.scale

    if (d.kind === 'pan') {
      onView({ ...d.view, tx: d.view.tx + event.clientX - d.startX, ty: d.view.ty + event.clientY - d.startY })
    } else if (d.kind === 'move') {
      if (!d.moved && Math.hypot(event.clientX - d.startX, event.clientY - d.startY) < 3) {
        return
      }
      d.moved = true
      const raw = { x: p.x - d.start.x, y: p.y - d.start.y }
      let dx = raw.x
      let dy = raw.y
      const gx: number[] = []
      const gy: number[] = []
      if (!event.altKey) {
        const u = d.union
        const bx = nearestLine([u.minX + raw.x, (u.minX + u.maxX) / 2 + raw.x, u.maxX + raw.x], d.candX, threshold)
        const by = nearestLine([u.minY + raw.y, (u.minY + u.maxY) / 2 + raw.y, u.maxY + raw.y], d.candY, threshold)
        if (bx) {
          dx = raw.x + bx.delta
          gx.push(bx.line)
        } else if (step) {
          dx = snap(d.anchor.minX + raw.x, step) - d.anchor.minX
        }
        if (by) {
          dy = raw.y + by.delta
          gy.push(by.line)
        } else if (step) {
          dy = snap(d.anchor.minY + raw.y, step) - d.anchor.minY
        }
      }
      setGuides({ x: gx, y: gy })
      ed.preview({
        ...d.base,
        rak: d.base.rak.map((r) => (d.uids.has(r.uid) ? { ...r, x: r.x + dx, y: r.y + dy } : r)),
      })
    } else if (d.kind === 'resize') {
      const r = d.base.rak.find((item) => item.uid === d.uid)
      if (!r) {
        return
      }
      const q = toLocal(r, p)
      const fit = (value: number) =>
        clamp(event.altKey || !step ? Math.round(value) : snap(value, step), MIN_UKURAN, MAX_UKURAN)
      let panjang = r.panjang
      let lebar = r.lebar
      let cx = 0
      let cy = 0
      if (d.hx) {
        const fixed = (-d.hx * r.panjang) / 2
        panjang = fit(d.hx * (q.x - fixed))
        cx = fixed + (d.hx * panjang) / 2
      }
      if (d.hy) {
        const fixed = (-d.hy * r.lebar) / 2
        lebar = fit(d.hy * (q.y - fixed))
        cy = fixed + (d.hy * lebar) / 2
      }
      const c = toWorld(r, { x: cx, y: cy })
      tipAt(event, `${panjang} × ${lebar} cm`)
      ed.preview({ ...d.base, rak: d.base.rak.map((item) => (item.uid === d.uid ? { ...r, x: c.x, y: c.y, panjang, lebar } : item)) })
    } else if (d.kind === 'rotate') {
      const r = d.base.rak.find((item) => item.uid === d.uid)
      if (!r) {
        return
      }
      const deg = (Math.atan2(p.y - r.y, p.x - r.x) * 180) / Math.PI + 90
      const rotasi = norm360(event.shiftKey ? deg : Math.round(deg / 15) * 15)
      tipAt(event, `${rotasi}°`)
      ed.preview({ ...d.base, rak: d.base.rak.map((item) => (item.uid === d.uid ? { ...r, rotasi } : item)) })
    } else if (d.kind === 'marquee') {
      marqueeRef.current = {
        minX: Math.min(d.start.x, p.x),
        minY: Math.min(d.start.y, p.y),
        maxX: Math.max(d.start.x, p.x),
        maxY: Math.max(d.start.y, p.y),
      }
      setMarquee(marqueeRef.current)
    } else if (d.kind === 'vertex') {
      const outline = d.outline
      const n = outline.length
      const { point, gx, gy } = placePoint(p, [outline[(d.index - 1 + n) % n], outline[(d.index + 1) % n]], event.altKey, null)
      setGuides({ x: gx, y: gy })
      tipAt(event, `x ${fmtM(point.x)} · y ${fmtM(point.y)}`)
      const next = [...outline]
      next[d.index] = point
      ed.preview({ ...d.base, outline: next })
    }
  }

  function endDrag() {
    const d = drag.current
    drag.current = null
    setDragging(null)
    setGuides({ x: [], y: [] })
    setTip(null)
    if (!d) {
      return
    }
    const ed = latest.current.editor
    if (d.kind === 'move') {
      if (d.moved) {
        ed.settle(d.base)
      } else if (d.clickSelect) {
        onSelect([d.clickSelect])
      }
    } else if (d.kind === 'resize' || d.kind === 'rotate' || d.kind === 'vertex') {
      ed.settle(d.base)
    } else if (d.kind === 'marquee') {
      const box = marqueeRef.current
      marqueeRef.current = null
      setMarquee(null)
      if (box) {
        const hits = ed.doc.rak
          .filter((r) => {
            const b = rakBox(r)
            return b.minX < box.maxX && box.minX < b.maxX && b.minY < box.maxY && box.minY < b.maxY
          })
          .map((r) => r.uid)
        onSelect([...new Set([...d.additive, ...hits])])
      }
    }
  }

  function onDoubleClick(event: ReactMouseEvent<SVGSVGElement>) {
    const el = (event.target as Element).closest('[data-role]') as SVGElement | null
    if (mode === 'bentuk' && el?.dataset.role === 'vertex' && doc.outline.length > 3) {
      const index = Number(el.dataset.i)
      editor.commit({ ...doc, outline: doc.outline.filter((_, i) => i !== index) })
      onVertex(null)
    }
  }

  function onDragOver(event: ReactDragEvent<HTMLDivElement>) {
    if (!event.dataTransfer.types.includes(DND_TYPE)) {
      return
    }
    event.preventDefault()
    event.dataTransfer.dropEffect = 'copy'
    const payload = dndPayload()
    setDropTarget(payload?.kind === 'lokasi' ? rakAt(pointOf(event)) : null)
  }

  function onDropHere(event: ReactDragEvent<HTMLDivElement>) {
    let payload = dndPayload()
    if (!payload) {
      try {
        payload = JSON.parse(event.dataTransfer.getData(DND_TYPE)) as DndPayload
      } catch {
        payload = null
      }
    }
    setDropTarget(null)
    endDnd()
    if (!payload) {
      return
    }
    event.preventDefault()
    const p = pointOf(event)
    onDrop(payload, p, payload.kind === 'lokasi' ? rakAt(p) : null)
  }

  // Layers ----------------------------------------------------------------------------------

  const s = view.scale
  const px = (n: number) => n / s
  const selectedSet = useMemo(() => new Set(selected), [selected])

  const grid = useMemo(() => {
    const x0 = -view.tx / s
    const y0 = -view.ty / s
    const x1 = (size.w - view.tx) / s
    const y1 = (size.h - view.ty) / s
    const minor = NICE.find((step) => step * s >= 14) ?? NICE[NICE.length - 1]
    const major = MAJOR[minor]
    const lines: { key: string; d: string; major: boolean }[] = []
    for (let x = Math.floor(x0 / minor) * minor; x <= x1; x += minor) {
      lines.push({ key: `x${x}`, d: `M${x} ${y0}V${y1}`, major: x % major === 0 })
    }
    for (let y = Math.floor(y0 / minor) * minor; y <= y1; y += minor) {
      lines.push({ key: `y${y}`, d: `M${x0} ${y}H${x1}`, major: y % major === 0 })
    }
    const minorPath = lines.filter((l) => !l.major).map((l) => l.d).join('')
    const majorPath = lines.filter((l) => l.major).map((l) => l.d).join('')
    return (
      <g pointerEvents="none">
        <path d={minorPath} stroke="#e5eaf1" strokeWidth={1} vectorEffect="non-scaling-stroke" />
        <path d={majorPath} stroke="#cfd8e3" strokeWidth={1} vectorEffect="non-scaling-stroke" />
      </g>
    )
  }, [view.tx, view.ty, s, size.w, size.h])

  const rakLayer = useMemo(
    () =>
      doc.rak.map((r) => (
        <RakShape
          key={r.uid}
          rak={r}
          scale={s}
          info={r.lokasi ? lokasi.get(r.lokasi) : undefined}
          problem={flagged.has(r.uid) || checks.outside.has(r.uid) || checks.overlap.has(r.uid)}
          selected={selectedSet.has(r.uid)}
          dropTarget={dropTarget === r.uid}
          showIsi={showIsi}
          dim={mode === 'bentuk'}
        />
      )),
    [doc.rak, s, lokasi, flagged, checks, selectedSet, dropTarget, showIsi, mode],
  )

  const single = mode === 'rak' && tool === 'pilih' && selected.length === 1 ? doc.rak.find((r) => r.uid === selected[0]) : undefined
  const multiBox =
    mode === 'rak' && selected.length > 1
      ? unionBox(doc.rak.filter((r) => selectedSet.has(r.uid)).map((r) => checks.boxes.get(r.uid) ?? rakBox(r)))
      : null

  const outline = doc.outline
  const closed = outline.length >= 3
  const winding = outline.reduce((sum, a, i) => {
    const b = outline[(i + 1) % outline.length]
    return sum + a.x * b.y - b.x * a.y
  }, 0) >= 0 ? 1 : -1

  const scaleBar = useMemo(() => {
    const length = NICE.find((cm) => cm * s >= 70) ?? NICE[NICE.length - 1]
    return { width: length * s, label: fmtM(length) }
  }, [s])

  const cursor =
    dragging === 'pan' ? 'grabbing' : tool === 'geser' || space ? 'grab' : drawing ? 'crosshair' : 'default'
  const x0 = -view.tx / s
  const y0 = -view.ty / s
  const x1 = (size.w - view.tx) / s
  const y1 = (size.h - view.ty) / s

  return (
    <div
      className="denah-canvas"
      ref={wrapRef}
      onDragOver={onDragOver}
      onDragLeave={() => setDropTarget(null)}
      onDrop={onDropHere}
      style={{ cursor }}
    >
      <svg
        ref={svgRef}
        width={size.w}
        height={size.h}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onPointerLeave={() => {
          setHover(null)
          if (readoutRef.current) {
            readoutRef.current.textContent = ''
          }
        }}
        onDoubleClick={onDoubleClick}
        onContextMenu={(event) => event.preventDefault()}
      >
        <g transform={`translate(${view.tx} ${view.ty}) scale(${s})`}>
          {closed ? <polygon points={pointsAttr(outline)} fill="#ffffff" /> : null}
          {grid}
          {closed ? (
            <polygon
              points={pointsAttr(outline)}
              fill="none"
              stroke={checks.crossing ? '#dc2626' : '#334155'}
              strokeWidth={3}
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
              pointerEvents="none"
            />
          ) : null}
          {rakLayer}

          {single ? (
            <g transform={`translate(${single.x} ${single.y}) rotate(${single.rotasi})`}>
              <line
                x1={0}
                y1={-single.lebar / 2}
                x2={0}
                y2={-single.lebar / 2 - px(26)}
                stroke="#0f172a"
                strokeWidth={1.5}
                vectorEffect="non-scaling-stroke"
                pointerEvents="none"
              />
              <circle
                data-role="rotate"
                cx={0}
                cy={-single.lebar / 2 - px(26)}
                r={px(7)}
                fill="#ffffff"
                stroke="#0f172a"
                strokeWidth={1.5}
                vectorEffect="non-scaling-stroke"
                style={{ cursor: 'grab' }}
              >
                <title>Putar (Shift: per 1°)</title>
              </circle>
              {HANDLES.filter(([hx, hy]) => (hx && hy) || Math.min(single.panjang, single.lebar) * s > 36).map(([hx, hy]) => (
                <rect
                  key={`${hx},${hy}`}
                  data-role="handle"
                  data-h={`${hx},${hy}`}
                  x={(hx * single.panjang) / 2 - px(5)}
                  y={(hy * single.lebar) / 2 - px(5)}
                  width={px(10)}
                  height={px(10)}
                  fill="#ffffff"
                  stroke="#0f172a"
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                  style={{ cursor: resizeCursor(hx, hy, single.rotasi) }}
                />
              ))}
            </g>
          ) : null}
          {multiBox ? (
            <rect
              x={multiBox.minX - px(6)}
              y={multiBox.minY - px(6)}
              width={multiBox.maxX - multiBox.minX + px(12)}
              height={multiBox.maxY - multiBox.minY + px(12)}
              fill="none"
              stroke="#0f172a"
              strokeDasharray="6 4"
              strokeWidth={1}
              vectorEffect="non-scaling-stroke"
              pointerEvents="none"
            />
          ) : null}

          {mode === 'bentuk' && closed && !drawing ? (
            <g>
              {outline.map((a, i) => {
                const b = outline[(i + 1) % outline.length]
                const length = Math.hypot(b.x - a.x, b.y - a.y)
                const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
                // Outward normal: which side is outside depends on the drawing direction.
                const out = length ? (winding * px(14)) / length : 0
                return (
                  <g key={`edge${i}`}>
                    {length * s > 60 ? (
                      <text
                        x={mid.x + (b.y - a.y) * out}
                        y={mid.y - (b.x - a.x) * out}
                        fontSize={px(12)}
                        textAnchor="middle"
                        dominantBaseline="central"
                        fill="#0f172a"
                        stroke="#ffffff"
                        strokeWidth={px(3)}
                        paintOrder="stroke"
                        pointerEvents="none"
                      >
                        {fmtM(length)}
                      </text>
                    ) : null}
                    {length * s > 28 ? (
                      <circle
                        data-role="mid"
                        data-i={i}
                        cx={mid.x}
                        cy={mid.y}
                        r={px(5)}
                        fill="#ffffff"
                        stroke="#2563eb"
                        strokeWidth={1.5}
                        vectorEffect="non-scaling-stroke"
                        style={{ cursor: 'copy' }}
                      >
                        <title>Tarik untuk menambah sudut</title>
                      </circle>
                    ) : null}
                  </g>
                )
              })}
              {outline.map((p, i) => (
                <rect
                  key={`v${i}`}
                  data-role="vertex"
                  data-i={i}
                  x={p.x - px(6)}
                  y={p.y - px(6)}
                  width={px(12)}
                  height={px(12)}
                  fill={vertex === i ? '#2563eb' : '#ffffff'}
                  stroke="#1e3a8a"
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                  style={{ cursor: 'move' }}
                >
                  <title>Tarik untuk memindah sudut · klik dua kali untuk menghapus</title>
                </rect>
              ))}
            </g>
          ) : null}

          {drawing ? (
            <g pointerEvents="none">
              <polyline
                points={pointsAttr(hover ? [...drawing, hover] : drawing)}
                fill="none"
                stroke="#2563eb"
                strokeWidth={2.5}
                vectorEffect="non-scaling-stroke"
              />
              {drawing.length >= 2 && hover ? (
                <line
                  x1={hover.x}
                  y1={hover.y}
                  x2={drawing[0].x}
                  y2={drawing[0].y}
                  stroke="#2563eb"
                  strokeDasharray="4 4"
                  strokeWidth={1}
                  vectorEffect="non-scaling-stroke"
                />
              ) : null}
              {drawing.map((p, i) => (
                <circle
                  key={i}
                  cx={p.x}
                  cy={p.y}
                  r={px(i === 0 && drawing.length >= 3 ? 8 : 4)}
                  fill={i === 0 ? '#2563eb' : '#ffffff'}
                  stroke="#2563eb"
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                />
              ))}
              {hover && drawing.length ? (
                <text
                  x={hover.x + px(10)}
                  y={hover.y - px(10)}
                  fontSize={px(12)}
                  fill="#1e3a8a"
                  stroke="#ffffff"
                  strokeWidth={px(3)}
                  paintOrder="stroke"
                >
                  {fmtM(Math.hypot(hover.x - drawing[drawing.length - 1].x, hover.y - drawing[drawing.length - 1].y))}
                </text>
              ) : null}
            </g>
          ) : null}

          <g pointerEvents="none">
            {guides.x.map((x) => (
              <line key={`gx${x}`} x1={x} y1={y0} x2={x} y2={y1} stroke="#ec4899" strokeWidth={1} vectorEffect="non-scaling-stroke" />
            ))}
            {guides.y.map((y) => (
              <line key={`gy${y}`} x1={x0} y1={y} x2={x1} y2={y} stroke="#ec4899" strokeWidth={1} vectorEffect="non-scaling-stroke" />
            ))}
            {marquee ? (
              <rect
                x={marquee.minX}
                y={marquee.minY}
                width={marquee.maxX - marquee.minX}
                height={marquee.maxY - marquee.minY}
                fill="rgba(37, 99, 235, 0.08)"
                stroke="#2563eb"
                strokeDasharray="4 3"
                strokeWidth={1}
                vectorEffect="non-scaling-stroke"
              />
            ) : null}
          </g>
        </g>
      </svg>
      <div className="denah-scale" aria-hidden="true">
        <span style={{ width: scaleBar.width }} />
        {scaleBar.label}
      </div>
      <div className="denah-readout" ref={readoutRef} aria-hidden="true" />
      {tip ? (
        <div className="denah-tip" style={{ left: tip.x, top: tip.y }}>
          {tip.text}
        </div>
      ) : null}
      {children}
    </div>
  )
}

interface RakShapeProps {
  rak: Rak
  scale: number
  info: RakLokasi | undefined
  problem: boolean
  selected: boolean
  dropTarget: boolean
  showIsi: boolean
  dim: boolean
}

function RakShape({ rak, scale, info, problem, selected, dropTarget, showIsi, dim }: RakShapeProps) {
  const { panjang: p, lebar: l } = rak
  const linked = !!rak.lokasi
  const nonaktif = linked && info !== undefined && !info.aktif
  const fill = problem
    ? '#fde8e8'
    : !linked
      ? '#fff4d6'
      : nonaktif
        ? '#eceff3'
        : showIsi
          ? info && info.qty > 0
            ? '#b9d0ff'
            : '#f3f7ff'
          : '#dce8ff'
  const stroke = dropTarget ? '#16a34a' : problem ? '#dc2626' : !linked ? '#c27c0e' : nonaktif ? '#8a94a6' : '#2f5fd0'
  const dashed = !linked || nonaktif

  const main = rak.lokasi ?? (rak.label || 'Rak')
  const sub = linked
    ? showIsi
      ? info
        ? `${info.qty} pcs · ${info.barang} barang`
        : ''
      : (info?.nama ?? '')
    : rak.label
      ? 'belum ditautkan'
      : ''
  const long = Math.max(p, l)
  const short = Math.min(p, l)
  const byLength = long / (Math.max(main.length, 3) * 0.64)
  // Two lines when zoomed in far enough to read both; else the id alone, as large as fits.
  const twoFs = Math.min(short * 0.34, byLength)
  const showSub = !!sub && twoFs * 0.66 * scale >= 8
  const fs = showSub ? twoFs : Math.min(short * 0.52, byLength)
  const showMain = fs * scale >= 6
  const subFs = fs * 0.66
  const subFits = Math.floor(long / (subFs * 0.58))
  const subText = sub.length > subFits ? `${sub.slice(0, Math.max(subFits - 1, 1))}…` : sub
  const base = l > p ? 90 : 0
  const total = norm360(rak.rotasi + base)
  const textRot = base + (total > 90 && total <= 270 ? 180 : 0)

  return (
    <g
      data-role="rak"
      data-uid={rak.uid}
      transform={`translate(${rak.x} ${rak.y}) rotate(${rak.rotasi})`}
      opacity={dim ? 0.45 : 1}
      pointerEvents={dim ? 'none' : undefined}
      style={{ cursor: 'move' }}
    >
      <rect
        x={-p / 2}
        y={-l / 2}
        width={p}
        height={l}
        fill={fill}
        stroke={stroke}
        strokeWidth={dropTarget ? 3 : 1.5}
        strokeDasharray={dashed && !dropTarget ? '5 3' : undefined}
        vectorEffect="non-scaling-stroke"
      />
      {/* the front: the side stock is taken from */}
      <line x1={-p / 2} y1={l / 2} x2={p / 2} y2={l / 2} stroke={stroke} strokeWidth={4} vectorEffect="non-scaling-stroke" />
      {selected ? (
        <rect
          x={-p / 2}
          y={-l / 2}
          width={p}
          height={l}
          fill="none"
          stroke="#0f172a"
          strokeWidth={2}
          vectorEffect="non-scaling-stroke"
          pointerEvents="none"
        />
      ) : null}
      {showMain ? (
        <g transform={`rotate(${textRot})`} pointerEvents="none">
          <text
            y={showSub ? -subFs * 0.55 : 0}
            fontSize={fs}
            fontWeight={600}
            textAnchor="middle"
            dominantBaseline="central"
            fill={linked ? '#0f172a' : '#7a4b00'}
          >
            {main}
          </text>
          {showSub ? (
            <text y={fs * 0.72} fontSize={subFs} textAnchor="middle" dominantBaseline="central" fill="#475569">
              {subText}
            </text>
          ) : null}
        </g>
      ) : null}
    </g>
  )
}
