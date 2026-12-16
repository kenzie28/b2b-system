import { useCallback, useState } from 'react'
import type { DragEvent } from 'react'
import type { DenahData, DenahRakRow } from '../api.ts'
import type { Box, Doc, Pt, Rak } from './geometry.ts'
import { insideOutline, norm360, rakBox, raksOverlap, selfIntersects } from './geometry.ts'

let lastUid = 0
export const newUid = () => `r${++lastUid}`

export function fromApi(data: DenahData): Doc {
  return {
    outline: data.outline.map(([x, y]) => ({ x, y })),
    rak: data.rak.map((row) => ({ ...row, uid: newUid() })),
  }
}

export function toApiRak(r: Rak): DenahRakRow {
  return {
    label: r.label.trim(),
    x: Math.round(r.x),
    y: Math.round(r.y),
    panjang: Math.round(r.panjang),
    lebar: Math.round(r.lebar),
    rotasi: norm360(r.rotasi),
    lokasi: r.lokasi,
  }
}

export function toApi(doc: Doc, versi: number) {
  return {
    versi,
    outline: doc.outline.map((p) => [Math.round(p.x), Math.round(p.y)] as [number, number]),
    rak: doc.rak.map(toApiRak),
  }
}

/** What a save would send, without the versi: equal keys mean nothing to save. */
export const docKey = (doc: Doc) => JSON.stringify(toApi(doc, 0))

// Checks ---------------------------------------------------------------------------------

export interface Checks {
  /** uid -> the uids it shares floor with */
  overlap: Map<string, string[]>
  outside: Set<string>
  unlinked: string[]
  crossing: boolean
  boxes: Map<string, Box>
}

/** Warnings the editor shows. The server refuses none of them except a crossing outline. */
export function check(doc: Doc): Checks {
  const boxes = new Map(doc.rak.map((r) => [r.uid, rakBox(r)]))
  const overlap = new Map<string, string[]>()
  // Sweep by the left edge so only rak whose boxes meet are compared.
  const order = [...doc.rak].sort((a, b) => boxes.get(a.uid)!.minX - boxes.get(b.uid)!.minX)
  for (let i = 0; i < order.length; i++) {
    const a = order[i]
    const boxA = boxes.get(a.uid)!
    for (let j = i + 1; j < order.length; j++) {
      const b = order[j]
      const boxB = boxes.get(b.uid)!
      if (boxB.minX >= boxA.maxX) {
        break
      }
      if (boxB.minY < boxA.maxY && boxA.minY < boxB.maxY && raksOverlap(a, b)) {
        overlap.set(a.uid, [...(overlap.get(a.uid) ?? []), b.uid])
        overlap.set(b.uid, [...(overlap.get(b.uid) ?? []), a.uid])
      }
    }
  }
  const outside = new Set(doc.rak.filter((r) => !insideOutline(r, doc.outline)).map((r) => r.uid))
  return {
    overlap,
    outside,
    unlinked: doc.rak.filter((r) => !r.lokasi).map((r) => r.uid),
    crossing: doc.outline.length >= 3 && selfIntersects(doc.outline),
    boxes,
  }
}

// History --------------------------------------------------------------------------------

interface History {
  past: Doc[]
  present: Doc
  future: Doc[]
  /** Edits with the same key close together (typing in one field) are one undo step. */
  key: string | null
  at: number
}

const LIMIT = 200
const MERGE_MS = 1200

export function useHistory(initial: Doc) {
  const [h, setH] = useState<History>({ past: [], present: initial, future: [], key: null, at: 0 })

  /** A finished change: one undo step. */
  const commit = useCallback((next: Doc | ((doc: Doc) => Doc), key?: string) => {
    setH((cur) => {
      const value = typeof next === 'function' ? next(cur.present) : next
      if (value === cur.present) {
        return cur
      }
      const now = Date.now()
      if (key && key === cur.key && now - cur.at < MERGE_MS) {
        return { ...cur, present: value, future: [], at: now }
      }
      return { past: [...cur.past.slice(-LIMIT + 1), cur.present], present: value, future: [], key: key ?? null, at: now }
    })
  }, [])

  /** A change in progress (a drag): shown, but not an undo step until settle(base). */
  const preview = useCallback((next: Doc) => setH((cur) => ({ ...cur, present: next })), [])

  /** End a drag that started from `base`: one undo step back to it, if anything moved. */
  const settle = useCallback((base: Doc) => {
    setH((cur) =>
      cur.present === base
        ? cur
        : { past: [...cur.past.slice(-LIMIT + 1), base], present: cur.present, future: [], key: null, at: 0 },
    )
  }, [])

  const undo = useCallback(() => {
    setH((cur) =>
      cur.past.length
        ? { past: cur.past.slice(0, -1), present: cur.past[cur.past.length - 1], future: [cur.present, ...cur.future], key: null, at: 0 }
        : cur,
    )
  }, [])

  const redo = useCallback(() => {
    setH((cur) =>
      cur.future.length
        ? { past: [...cur.past, cur.present], present: cur.future[0], future: cur.future.slice(1), key: null, at: 0 }
        : cur,
    )
  }, [])

  const reset = useCallback((doc: Doc) => setH({ past: [], present: doc, future: [], key: null, at: 0 }), [])

  return {
    doc: h.present,
    canUndo: h.past.length > 0,
    canRedo: h.future.length > 0,
    commit,
    preview,
    settle,
    undo,
    redo,
    reset,
  }
}

export type Editor = ReturnType<typeof useHistory>

// Drag and drop from the side panel ---------------------------------------------------------

/** What is being dragged from the side panel onto the plan. DataTransfer cannot be read while dragging. */
export type DndPayload = { kind: 'rak-baru' } | { kind: 'lokasi'; id: string }

export const DND_TYPE = 'application/x-denah'

let current: DndPayload | null = null

export function startDnd(event: DragEvent, payload: DndPayload) {
  current = payload
  event.dataTransfer.setData(DND_TYPE, JSON.stringify(payload))
  event.dataTransfer.setData('text/plain', payload.kind === 'lokasi' ? payload.id : 'rak')
  event.dataTransfer.effectAllowed = 'copy'
}

export const dndPayload = () => current

export function endDnd() {
  current = null
}

// Unsaved work survives leaving the page ------------------------------------------------------

const DRAFT_KEY = 'b2b-denah-draft'

export interface Draft {
  versi: number
  at: string
  outline: Pt[]
  rak: Omit<Rak, 'uid'>[]
}

export function readDraft(): Draft | null {
  try {
    const text = window.localStorage.getItem(DRAFT_KEY)
    return text ? (JSON.parse(text) as Draft) : null
  } catch {
    return null
  }
}

export function writeDraft(doc: Doc, versi: number) {
  try {
    const draft: Draft = {
      versi,
      at: new Date().toISOString(),
      outline: doc.outline,
      rak: doc.rak.map(({ uid: _uid, ...rest }) => rest),
    }
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify(draft))
  } catch {
    // Storage full or blocked: the draft is only a convenience.
  }
}

export function clearDraft() {
  try {
    window.localStorage.removeItem(DRAFT_KEY)
  } catch {
    // ignore
  }
}

export const draftDoc = (draft: Draft): Doc => ({
  outline: draft.outline,
  rak: draft.rak.map((row) => ({ ...row, uid: newUid() })),
})
