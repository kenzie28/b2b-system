---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-17 d91e529
entity: backend/core/models/gudang.py:122
description: The gudang floor plan in blok (one per floor or hall), each with its outline and the rak drawn on it, each rak tied to at most one RAK lokasi; every blok saved on its own with a versi check
---

# DenahBlok, DenahRak

The Denah Gudang (warehouse floor plan). Code: one `DenahBlok` per blok (its name and outline) and its `DenahRak` rows (the rak drawn on it), always edited together. Screen: Gudang → Denah Gudang (`/denah-gudang`), one tab per blok.

## Why this shape

**Several blok, each on its own.** Owner, 2026-12-16: the gudang has two floors with slightly different shapes, so the plan is split into blok and each blok has its own save and its own history. A `DenahBlok` has its own outline, coordinates, `versi` and rak; the page keeps an undo history, unsaved changes and a browser draft (`b2b-denah-draft-<id>`) per blok, and Simpan sends only the blok on screen. There is still one gudang (see [lokasi-stock](../masters/lokasi-stock.md)): a blok is part of the drawing, not a lokasi, and its `nama` is free text (unique, at most 40).

**Saved whole, never half.** The editor works on a copy in the browser and a save sends that blok's whole plan: `simpan` replaces the outline and deletes and re-inserts the blok's `DenahRak` rows in one transaction under `Kunci('DENAH_GUDANG')`. No other row points at a `DenahRak`, so its ids may change on every save; the list order (`urutan`) is the drawing order.

**Versi check instead of locks.** A blok's `versi` goes up by one per save. A save names the versi it was loaded from; any other versi is refused with 409 and the page offers to load that blok again. Other blok on the page are not touched. Two people editing one blok at once cannot overwrite each other unseen.

**A rak may exist before its lokasi.** The plan is drawn first and tied to real `LokasiStock` rows later, so `DenahRak.lokasi` is optional. A lokasi stands on the plan at most once across every blok (OneToOne). Only tipe RAK may be tied; an inactive RAK may (it still stands in the gudang, shown grey). Registration refuses to change the tipe of a lokasi that is on a saved blok, so the link never points at a non-RAK.

**Hard errors versus warnings.** The server refuses only what makes the plan wrong: bad numbers, an outline with fewer than 3 points, repeated points, crossing walls or under 1 m², a lokasi that is unknown, not RAK, tied twice, or on another blok. Rak that overlap, stand outside the outline, or are not tied yet are warnings the editor lists under Periksa; they may be saved, so a half-drawn plan can be kept.

Units are whole centimetres; x grows to the right and y grows down (seen from above). A rak's (x, y) is its centre; `panjang` runs along its own x axis and `lebar` along its y axis before it is turned `rotasi` degrees clockwise. Its front (where stock is taken from) is the +y side, drawn as the thick edge.

These are design choices made while building it (2026-12-16), not yet confirmed by the owner: the 409 versi check, warnings not blocking a save, inactive RAK allowed on the plan, the tipe lock in registration; and for blok: a lokasi on another blok is refused until it is freed there and that blok is saved (the editor shows it as "di <blok>" and greys it out); one lock for every blok, so such a move is checked one save at a time; a rename does not change `versi`; deleting a blok is immediate (confirmed in a dialog, not undoable) and frees its lokasi; the plan saved before blok existed became "Blok 1" (migration 0009).

## Shape

- `DenahBlok`: nama (unique), urutan (tab order), outline JSON `[[x, y], ...]`, versi, diubah_oleh, diubah. `backend/core/models/gudang.py:122`, `backend/core/models/gudang.py:132`
- `DenahRak`: blok FK (CASCADE), urutan, label (note, at most 40), x, y, panjang, lebar, rotasi, lokasi OneToOne → LokasiStock (SET_NULL). `backend/core/models/gudang.py:154`, `backend/core/models/gudang.py:163`, `backend/core/models/gudang.py:171`
- Migration from one plan to blok. `backend/core/migrations/0009_denah_blok.py`
- Read: `payload` (every blok + every RAK lokasi with its qty and barang count), `blok_payload` (one blok after a save). `backend/core/gudang/denah.py:98`, `backend/core/gudang/denah.py:104`, `backend/core/gudang/denah.py:58`
- Checks: `parse_outline`, `parse_rak` (with the other-blok check); save: `simpan` (lock, versi, replace); blok: `buat_blok`, `ubah_nama`, `hapus_blok`. `backend/core/gudang/denah.py:156`, `backend/core/gudang/denah.py:192`, `backend/core/gudang/denah.py:262`, `backend/core/gudang/denah.py:337`, `backend/core/gudang/denah.py:347`, `backend/core/gudang/denah.py:357`
- API `GET` / `POST /api/gudang/denah/` (list, add a blok); `GET` / `PUT` / `PATCH` / `DELETE /api/gudang/denah/<id>/` (one blok, save its plan, rename, delete). `backend/core/gudang/views.py:159`, `backend/core/gudang/views.py:170`, `backend/core/gudang/urls.py:12`
- Registration tipe lock. `backend/core/registration/records.py:352`
- Editor: `admin-frontend/src/gudang/denah/` (`DenahPage.tsx` blok tabs, per-blok state, save, keys; `DenahCanvas.tsx` the SVG plan; `DenahPanel.tsx` side tabs Properti, Lokasi, Periksa; `geometry.ts` overlap and inside tests; `model.ts` checks, undo history, per-blok browser draft). `admin-frontend/src/gudang/denah/DenahPage.tsx:87`, `admin-frontend/src/gudang/denah/DenahPage.tsx:200`, `admin-frontend/src/gudang/denah/model.ts:60`, `admin-frontend/src/gudang/denah/model.ts:127`, `admin-frontend/src/gudang/denah/model.ts:186`
- Tests: `DenahTests` (including each blok saving on its own and a lokasi on one blok only), `test_denah_endpoints`. `backend/core/tests/test_gudang.py:318`, `backend/core/tests/test_gudang.py:365`, `backend/core/tests/test_gudang.py:377`, `backend/core/tests/test_gudang.py:583`

What the editor does: add, rename (double-click a tab, or Ubah nama) and delete blok; on the blok shown, draw the outline (rectangle preset, click-to-draw with grid and straight-wall snapping, drag corners, pull a new corner out of a wall, delete a corner); add, move, resize, rotate, duplicate (Ctrl+D puts the copy in the next bay), copy and paste, multi-select (Shift+click, box), align and space evenly, repeat a rak in a row; tie a rak to a lokasi by picking it, by dragging a lokasi from the list onto it, by dropping a lokasi on empty floor (a new rak), by "Tautkan berurutan" over a selection, or by creating a new RAK lokasi in place (through master registration). "Lihat" on a lokasi of another blok switches to it. It shows each rak's current stock (Isi stock) and the contents of the selected rak. A blok with unsaved changes has a dot on its tab; switching blok keeps them. Unsaved work is kept in the browser per blok and offered back when the page opens on the same versi.

## Connected to

- **owns:** `DenahRak` rows (per blok)
- **owned-by:** none
- **joins:** [lokasi-stock](../masters/lokasi-stock.md) (RAK only), [stock](../stock/stock.md) (read for the isi), [kunci](kunci.md) (`DENAH_GUDANG`)
- **looks-like-but-is-not:** [tugas-opname](tugas-opname.md), which also keys on a lokasi but per month

## If you change this

- **Hits:** `core/gudang/denah.py` limits (`MAX_NAMA` too) (`MAX_RAK`, `BATAS`, `MIN_UKURAN`, `MAX_UKURAN`) and their copies in `geometry.ts`; the registration tipe lock; `seed-test.py` `denah()` and `test_seed.py`; `DenahPage.tsx`, `DenahCanvas.tsx`, `DenahPanel.tsx`
- **Does not hit:** stock, claims, allocation (`lokasi_available_stock` ignores the plan), Pindah barang, opname

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Denah Gudang | read / write |
| Master → Stock Lokasi (edit tipe) | refused while the lokasi is on a saved blok |

## See

- Source: [denah.py](../../../backend/core/gudang/denah.py), [gudang.py](../../../backend/core/models/gudang.py)
