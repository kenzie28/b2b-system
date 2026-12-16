/**
 * Plan geometry for the Denah Gudang. Every length is in centimetres; x grows to the right and y grows
 * down (seen from above), the same as SVG, so a positive rotasi turns a rak clockwise on screen.
 */

export interface Pt {
  x: number
  y: number
}

/** A rak in the editor. `uid` only lives in the browser; the server keeps the list order. */
export interface Rak {
  uid: string
  label: string
  /** centre */
  x: number
  y: number
  /** along the rak's own x axis */
  panjang: number
  /** along its own y axis; the +y side is its front */
  lebar: number
  /** degrees clockwise, 0..359 */
  rotasi: number
  lokasi: string | null
}

export interface Doc {
  outline: Pt[]
  rak: Rak[]
}

export interface Box {
  minX: number
  minY: number
  maxX: number
  maxY: number
}

// Mirrors core/gudang/denah.py.
export const MIN_UKURAN = 10
export const MAX_UKURAN = 10_000
export const BATAS = 100_000

const RAD = Math.PI / 180

export const norm360 = (deg: number) => ((Math.round(deg) % 360) + 360) % 360

export const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value))

export function snap(value: number, step: number) {
  return step > 0 ? Math.round(value / step) * step : Math.round(value)
}

/** Turn a vector `deg` degrees clockwise. */
export function rot(p: Pt, deg: number): Pt {
  const c = Math.cos(deg * RAD)
  const s = Math.sin(deg * RAD)
  return { x: p.x * c - p.y * s, y: p.x * s + p.y * c }
}

export function toLocal(r: Rak, p: Pt): Pt {
  return rot({ x: p.x - r.x, y: p.y - r.y }, -r.rotasi)
}

export function toWorld(r: Rak, p: Pt): Pt {
  const q = rot(p, r.rotasi)
  return { x: r.x + q.x, y: r.y + q.y }
}

/** Corners in world space: back-left, back-right, front-right, front-left. */
export function corners(r: Rak): Pt[] {
  const hx = r.panjang / 2
  const hy = r.lebar / 2
  return [
    { x: -hx, y: -hy },
    { x: hx, y: -hy },
    { x: hx, y: hy },
    { x: -hx, y: hy },
  ].map((p) => toWorld(r, p))
}

export function boxOf(points: Pt[]): Box {
  const box = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity }
  for (const p of points) {
    box.minX = Math.min(box.minX, p.x)
    box.minY = Math.min(box.minY, p.y)
    box.maxX = Math.max(box.maxX, p.x)
    box.maxY = Math.max(box.maxY, p.y)
  }
  return box
}

export const rakBox = (r: Rak) => boxOf(corners(r))

export function unionBox(boxes: Box[]): Box | null {
  if (!boxes.length) {
    return null
  }
  return {
    minX: Math.min(...boxes.map((b) => b.minX)),
    minY: Math.min(...boxes.map((b) => b.minY)),
    maxX: Math.max(...boxes.map((b) => b.maxX)),
    maxY: Math.max(...boxes.map((b) => b.maxY)),
  }
}

export function boxesOverlap(a: Box, b: Box) {
  return a.minX < b.maxX && b.minX < a.maxX && a.minY < b.maxY && b.minY < a.maxY
}

/** The point lies on (or inside) the rak. */
export function rakContains(r: Rak, p: Pt) {
  const q = toLocal(r, p)
  return Math.abs(q.x) <= r.panjang / 2 && Math.abs(q.y) <= r.lebar / 2
}

/** Two rak share floor (more than `tol` cm deep): separating-axis test. Touching sides do not count. */
export function raksOverlap(a: Rak, b: Rak, tol = 0.5) {
  const ca = corners(a)
  const cb = corners(b)
  for (const deg of [a.rotasi, a.rotasi + 90, b.rotasi, b.rotasi + 90]) {
    const axis = rot({ x: 1, y: 0 }, deg)
    const project = (points: Pt[]) => points.map((p) => p.x * axis.x + p.y * axis.y)
    const pa = project(ca)
    const pb = project(cb)
    if (Math.max(...pa) <= Math.min(...pb) + tol || Math.max(...pb) <= Math.min(...pa) + tol) {
      return false
    }
  }
  return true
}

export function polygonArea(poly: Pt[]) {
  let total = 0
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i]
    const b = poly[(i + 1) % poly.length]
    total += a.x * b.y - b.x * a.y
  }
  return Math.abs(total) / 2
}

export function pointInPolygon(p: Pt, poly: Pt[]) {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const a = poly[i]
    const b = poly[j]
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) {
      inside = !inside
    }
  }
  return inside
}

export function distToSegment(p: Pt, a: Pt, b: Pt) {
  const dx = b.x - a.x
  const dy = b.y - a.y
  const length = dx * dx + dy * dy
  const t = length ? clamp(((p.x - a.x) * dx + (p.y - a.y) * dy) / length, 0, 1) : 0
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))
}

const cross = (o: Pt, a: Pt, b: Pt) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)

/** The segments cross at a point inside both (touching ends or collinear runs do not count). */
export function segmentsCross(p1: Pt, p2: Pt, p3: Pt, p4: Pt) {
  const d1 = cross(p3, p4, p1)
  const d2 = cross(p3, p4, p2)
  const d3 = cross(p1, p2, p3)
  const d4 = cross(p1, p2, p4)
  return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))
}

const onSegment = (p: Pt, q: Pt, r: Pt) =>
  Math.min(p.x, r.x) <= q.x && q.x <= Math.max(p.x, r.x) && Math.min(p.y, r.y) <= q.y && q.y <= Math.max(p.y, r.y)

/** Crossing or touching, as the server checks the outline (core/gudang/denah.py segments_touch). */
function segmentsTouch(p1: Pt, p2: Pt, p3: Pt, p4: Pt) {
  if (segmentsCross(p1, p2, p3, p4)) {
    return true
  }
  return (
    (cross(p3, p4, p1) === 0 && onSegment(p3, p1, p4)) ||
    (cross(p3, p4, p2) === 0 && onSegment(p3, p2, p4)) ||
    (cross(p1, p2, p3) === 0 && onSegment(p1, p3, p2)) ||
    (cross(p1, p2, p4) === 0 && onSegment(p1, p4, p2))
  )
}

/** Two sides of the outline that are not neighbours cross or touch. */
export function selfIntersects(poly: Pt[]) {
  const n = poly.length
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      if (j === i + 1 || (i === 0 && j === n - 1)) {
        continue
      }
      if (segmentsTouch(poly[i], poly[(i + 1) % n], poly[j], poly[(j + 1) % n])) {
        return true
      }
    }
  }
  return false
}

/** The rak stands wholly inside the gudang outline (standing against a wall is inside). */
export function insideOutline(r: Rak, poly: Pt[]) {
  if (poly.length < 3) {
    return true
  }
  const edges = poly.map((p, i) => [p, poly[(i + 1) % poly.length]] as const)
  const rc = corners(r)
  for (const c of rc) {
    if (!pointInPolygon(c, poly) && !edges.some(([a, b]) => distToSegment(c, a, b) < 1)) {
      return false
    }
  }
  for (let i = 0; i < 4; i++) {
    const a = rc[i]
    const b = rc[(i + 1) % 4]
    if (edges.some(([p, q]) => segmentsCross(a, b, p, q))) {
      return false
    }
  }
  // A wall corner poking into the rak.
  return !poly.some((p) => {
    const q = toLocal(r, p)
    return Math.abs(q.x) < r.panjang / 2 - 1 && Math.abs(q.y) < r.lebar / 2 - 1
  })
}

export function rectangle(panjang: number, lebar: number, at: Pt = { x: 0, y: 0 }): Pt[] {
  return [
    { x: at.x, y: at.y },
    { x: at.x + panjang, y: at.y },
    { x: at.x + panjang, y: at.y + lebar },
    { x: at.x, y: at.y + lebar },
  ]
}

const meter = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })

export const fmtM = (cm: number) => `${meter.format(cm / 100)} m`

export const fmtM2 = (cm2: number) => `${meter.format(cm2 / 10_000)} m²`
