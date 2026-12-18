---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-17 d91e529
entity: backend/core/models/stock.py:49
description: Reservasi (not a document) holds stock at a lokasi for an order and barang (later its WO line); qty_reservasi / qty_dipakai / qty_dibatal, closed by the picker's Selesai; an opname shortfall releases the newest order's and decides it again
---

# StockReservasi

Claims on stock for an order. Code: `StockReservasi` (a reservasi, or claim). There is no Reservasi Batal and no Reservasi Packing any more.

## Why this shape

A claim reserves qty on one row without moving it, so picking can happen later and other orders see the reduced availability.

**A reservasi is not a document (owner, 2026-12-17).** A reservasi moves no stock, so it needs no ReferenceDocument: it is a plain row with its own id. It carries three quantities: `qty_reservasi` (what is held), `qty_dipakai` (moved to the checker area) and `qty_dibatal` (not moved). `qty_sisa = qty_reservasi − qty_dipakai − qty_dibatal` is what is still held; it is not stored, and the database checks `qty_dipakai + qty_dibatal ≤ qty_reservasi`. The SR and RB document types, and their ReferenceDocument rows, are removed (migration `0010_reservasi_qty`). The who and when of a reservasi are no longer recorded; the work order's number and date still mark when the work started.

**Closed by the picker, not the admin (owner, 2026-12-17: "we dont need ReservasiBatal and ReservasiPacking anymore").** The [picker](../../processes/picker.md)'s Selesai on the warehouse app fills `qty_dipakai` (found, moved claim lokasi → checker area by a StockLog referencing the **WO**) and `qty_dibatal` (not found, plus a [stock-opname](stock-opname.md) correction and a [Barang Hilang](barang-rusak-hilang.md)) for every open claim of the work order in one post. RP is gone: migration `0010` folded each RP qty into `qty_dipakai`, pointed the RP's packing StockLogs at the WO, and set the WO's picker / diterima / selesai / packing from the first RP. The admin checkout is removed. If the [checker](../../processes/checker.md) later counts units the picker wrote off, it moves them from `qty_dibatal` back to `qty_dipakai` (and puts the Barang Hilang back).

**No manual cancel (owner, 2026-12-12, `docs/design/pending-reserve.md`).** The admin cannot cancel a claim. Only the system fills `qty_dibatal`, in two posts: the picker's Selesai, for what was not found; and cancelling a PENDING order that holds stock, which moves the full open `qty_sisa` of every claim it holds into `qty_dibatal`. Such a claim never reached a WO line, so before the check a WO line's missing qty (`missing_by_line`) is the `qty_dibatal` of its claims.

**An opname count can take them back (owner, 2026-12-17).** Reservasi do not move stock, so the [opname](../../processes/opname.md) count counts reserved units like any other. When a final count leaves a rak with less than the open claims on it, the newest order holding one is decided again as if it had just come in, then the next newest, until the stock covers the rest. Its open claims are **deleted**, not dibatal: nothing of them is picked yet (opname runs before the pickers), so they are released whole, and the order claims again along the walk (another rak, or less, or none). Deleting keeps `missing_by_line` and the picker's Hilang free of opname cancels, and lets the new claims reuse the (order, barang, lokasi) key. A PENDING order holding stock there keeps waiting and holds that barang again from the stock free now, up to what it held.

**Held claims (owner, 2026-12-12; no WO, owner, 2026-12-13).** [Reserve stock](../../processes/pending-reserve.md) writes claims for a PENDING order. Every claim carries its own `order` and `barang`. A held claim has **no** `work_order_detail`, because the [work order](../outbound/work-order.md) is made only at allocation. At allocation `create_work_order` makes the WO and its lines and moves the held claims onto them. They are ordinary claims, so every availability check (new orders, pending release, Pindah barang) already sees the held stock as gone; the open-claim sum reads the claim's own `barang`. An order keeps one claim per barang and lokasi. A top-up raises that claim's `qty_reservasi` instead of adding a row, but only while it has no WO line or at allocation, and never once anything of it is dipakai or dibatal.

## Shape

- id, order FK (ReferenceDocument), barang FK, work_order_detail FK (empty while held for a PENDING order), lokasi FK, `qty_reservasi` > 0, `qty_dipakai` ≥ 0, `qty_dibatal` ≥ 0, dipakai + dibatal ≤ reservasi; unique (order, barang, lokasi); `qty_sisa`. `backend/core/models/stock.py:49`
- Migration from SR / RB / RP: `qty` → `qty_reservasi`, RP sum → `qty_dipakai`, RB sum → `qty_dibatal`. `backend/core/migrations/0010_reservasi_qty.py`
- Written per walk slice; top-up on the same lokasi; moved onto the WO line at allocation. `backend/core/sales/reserve.py:131`, `backend/core/sales/reserve.py:108`, `backend/core/sales/reserve.py:144`
- Open claims in SQL (`sisa_db`). `backend/core/stock.py:59`, `backend/core/stock.py:68`
- Closed by the picker; found again by the checker; order cancel. `backend/core/sales/picking.py:146`, `backend/core/sales/checking.py:163`, `backend/core/sales/reserve.py:487`
- Released and claimed again after an opname shortfall: `cover_opname_shortfall`, `reprocess`, `_rehold`. `backend/core/sales/reserve.py:461`, `backend/core/sales/reserve.py:424`, `backend/core/sales/reserve.py:408`
- Missing per WO line; penalty users. `backend/core/sales/state.py:75`, `backend/core/sales/fulfillment.py:340`

## Connected to

- **owns:** none
- **owned-by:** its order; once allocated, a [work-order](../outbound/work-order.md) line
- **joins:** [stock](stock.md), [lokasi-stock](../masters/lokasi-stock.md), [stock-log](stock-log.md), [stock-opname](stock-opname.md)
- **looks-like-but-is-not:** [barang-pindah](barang-pindah.md); a reservasi moves nothing, the picker's StockLog does

## If you change this

- **Hits:** the opname reprocess (`cover_opname_shortfall`); `open_sisa_by_row` (used by purchasing correction, gudang available, allocation); `missing_by_line` before the check; `held_by_barang` (an order's own held stock at allocation); the picker's Selesai and the checker's found-again move; the agreement's penalty list
- **Does not hit:** `Stock.qty` until the picker's Selesai

## Surfaces

| Surface | Role |
|---|---|
| Admin Work order page (Reservasi table) | read |
| Warehouse app → Picker | write (Selesai closes every claim) |
| Warehouse app → Checker | write (found again) |
| Reserve stock; Cancel on a PENDING order | write (reservasi; qty_dibatal) |
| Warehouse app → Opname | write (released and claimed again) |

## See

- Source: [stock.py](../../../backend/core/stock.py), [picking.py](../../../backend/core/sales/picking.py)
