---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-16 PENDING
entity: backend/core/models/gudang.py:88
description: The gudang floor plan: its outline and every rak drawn on it, each rak tied to at most one RAK lokasi; saved whole, with a versi check
---

# DenahGudang, DenahRak

The Denah Gudang (warehouse floor plan). Code: `DenahGudang` (the outline) and its `DenahRak` rows (the rak drawn on it), always edited together. Screen: Gudang → Denah Gudang (`/denah-gudang`).

## Why this shape

**One plan, one row.** There is one gudang (see [lokasi-stock](../masters/lokasi-stock.md)), so `DenahGudang` is a single row (pk 1), made by the first save. Its `rak` FK on `DenahRak` leaves room for more plans (a mezzanine) without a migration of the rak rows.

**Saved whole, never half.** The editor works on a copy in the browser (undo, redo, drafts) and a save sends the whole plan: `simpan` replaces the outline and deletes and re-inserts every `DenahRak` in one transaction under `Kunci('DENAH_GUDANG')`. No other row points at a `DenahRak`, so its ids may change on every save; the list order (`urutan`) is the drawing order.

**Versi check instead of locks.** `versi` goes up by one per save. A save names the versi it was loaded from; any other versi is refused with 409 and the page offers to load the newer plan. Two people editing at once cannot overwrite each other unseen.

**A rak may exist before its lokasi.** The plan is drawn first and tied to real `LokasiStock` rows later, so `DenahRak.lokasi` is optional. A lokasi stands on the plan at most once (OneToOne). Only tipe RAK may be tied; an inactive RAK may (it still stands in the gudang, shown grey). Registration refuses to change the tipe of a lokasi that is on the saved plan, so the link never points at a non-RAK.

**Hard errors versus warnings.** The server refuses only what makes the plan wrong: bad numbers, an outline with fewer than 3 points, repeated points, crossing walls or under 1 m², a lokasi that is unknown, not RAK, or tied twice. Rak that overlap, stand outside the outline, or are not tied yet are warnings the editor lists under Periksa; they may be saved, so a half-drawn plan can be kept.

Units are whole centimetres; x grows to the right and y grows down (seen from above). A rak's (x, y) is its centre; `panjang` runs along its own x axis and `lebar` along its y axis before it is turned `rotasi` degrees clockwise. Its front (where stock is taken from) is the +y side, drawn as the thick edge.

These are design choices made while building it (2026-12-16), not yet confirmed by the owner: the 409 versi check, warnings not blocking a save, inactive RAK allowed on the plan, and the tipe lock in registration.

## Shape

- `DenahGudang`: outline JSON `[[x, y], ...]`, versi, diubah_oleh, diubah. `backend/core/models/gudang.py:88`
- `DenahRak`: denah FK (CASCADE), urutan, label (note, at most 40), x, y, panjang, lebar, rotasi, lokasi OneToOne → LokasiStock (SET_NULL). `backend/core/models/gudang.py:115`, `backend/core/models/gudang.py:131`
- Read: `payload` (plan + every RAK lokasi with its qty and barang count). `backend/core/gudang/denah.py:75`, `backend/core/gudang/denah.py:55`
- Checks: `parse_outline`, `parse_rak`; save: `simpan` (lock, versi, replace). `backend/core/gudang/denah.py:135`, `backend/core/gudang/denah.py:171`, `backend/core/gudang/denah.py:227`
- API `GET` / `PUT /api/gudang/denah/`. `backend/core/gudang/views.py:168`, `backend/core/gudang/urls.py:12`
- Registration tipe lock. `backend/core/registration/services.py:566`
- Editor: `admin-frontend/src/gudang/denah/` (`DenahPage.tsx` state, save, keys; `DenahCanvas.tsx` the SVG plan; `DenahPanel.tsx` side tabs Properti, Lokasi, Periksa; `geometry.ts` overlap and inside tests; `model.ts` checks, undo history, browser draft `b2b-denah-draft`). `admin-frontend/src/gudang/denah/model.ts:52`, `admin-frontend/src/gudang/denah/model.ts:96`
- Tests: `DenahTests`, `test_denah_endpoint`. `backend/core/test_gudang.py:316`, `backend/core/test_gudang.py:530`

What the editor does: draw the outline (rectangle preset, click-to-draw with grid and straight-wall snapping, drag corners, pull a new corner out of a wall, delete a corner); add, move, resize, rotate, duplicate (Ctrl+D puts the copy in the next bay), copy and paste, multi-select (Shift+click, box), align and space evenly, repeat a rak in a row; tie a rak to a lokasi by picking it, by dragging a lokasi from the list onto it, by dropping a lokasi on empty floor (a new rak), by "Tautkan berurutan" over a selection, or by creating a new RAK lokasi in place (through master registration). It shows each rak's current stock (Isi stock) and the contents of the selected rak. Unsaved work is kept in the browser and offered back when the page opens on the same versi.

## Connected to

- **owns:** `DenahRak` rows
- **owned-by:** none
- **joins:** [lokasi-stock](../masters/lokasi-stock.md) (RAK only), [stock](../stock/stock.md) (read for the isi), [kunci](kunci.md) (`DENAH_GUDANG`)
- **looks-like-but-is-not:** [tugas-opname](tugas-opname.md), which also keys on a lokasi but per month

## If you change this

- **Hits:** `core/gudang/denah.py` limits (`MAX_RAK`, `BATAS`, `MIN_UKURAN`, `MAX_UKURAN`) and their copies in `geometry.ts`; the registration tipe lock; `seed-test.py` `denah()` and `test_seed.py`; `DenahPage.tsx`, `DenahCanvas.tsx`, `DenahPanel.tsx`
- **Does not hit:** stock, claims, allocation (`lokasi_available_stock` ignores the plan), Pindah barang, opname

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Denah Gudang | read / write |
| Master → Stock Lokasi (edit tipe) | refused while the lokasi is on the plan |

## See

- Source: [denah.py](../../../backend/core/gudang/denah.py), [gudang.py](../../../backend/core/models/gudang.py)
