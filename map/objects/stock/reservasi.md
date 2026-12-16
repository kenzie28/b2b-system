---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-16 6c318ac
entity: backend/core/models/documents.py:830
description: SR / RB / RP: claim stock at a lokasi for a WO line (also held for a PENDING order); RB only from checkout or an order cancel; pack it to a packing area
---

# StockReservasi, ReservasiBatal, ReservasiPacking

Claims on stock for a work order. Code: `StockReservasi` (SR), `ReservasiBatal` (RB; was `BatalReservasi` BR until 2026-12-11, when BR went to [Barang Rusak](barang-rusak-lost.md)), `ReservasiPacking` (RP); each is a document with its own ReferenceDocument.

## Why this shape

A claim reserves qty on one row without moving it, so picking can happen later and other orders see the reduced availability. `qty_sisa = qty − RB − RP` is never stored. Checkout writes one RP per claim (qty found, may be 0) and moves the found qty to the packing lokasi with a StockLog referencing the RP; any missing qty becomes an RB plus a [stock-opname](stock-opname.md) correction.

**No manual reservasi batal (owner, 2026-12-12, `docs/design/pending-reserve.md`).** The admin cannot cancel a claim: the WO cancel (`preview_cancel` / `post_cancel`) is removed. An RB is written only by the system, in two posts: checkout, for the selisih between claimed and found; and cancelling a PENDING order that holds stock, one RB for the full open `qty_sisa` of every claim it holds. Such a claim never reached a WO line, so it never shows as a checkout shortage (`missing_by_line`). Older manual RBs in test data stay as they are.

**Held claims (owner, 2026-12-12; no WO, owner, 2026-12-13).** [Reserve stock](../../processes/pending-reserve.md) writes SRs for a PENDING order. Every SR carries its own `order` and `barang`; a held SR has **no** `work_order_detail`, because the [work order](../outbound/work-order.md) is made only at allocation, so its number and date mark when the work started (used later for employee performance). At allocation `create_work_order` makes the WO and its lines and moves the held SRs onto them. They are ordinary claims, so every availability check (new orders, pending release, Pindah barang) already sees the held stock as gone; the open-claim sum reads the SR's own `barang`. An order keeps one SR per barang and lokasi: a top-up raises that SR's qty instead of adding a row, only while it has no WO line or at allocation, and never after an RP or RB on it. The three are always edited together because the open-claim sum is shared by every availability check.

## Shape

- SR: order FK (ReferenceDocument), barang FK, work_order_detail FK (empty while held for a PENDING order), lokasi FK, qty > 0, unique (order, barang, lokasi) (a top-up raises qty); `qty_sisa`. Migration `backend/core/migrations/0007_reservasi_before_work_order.py`. `backend/core/models/documents.py:830`
- RB: stock_reservasi FK, qty > 0. `backend/core/models/documents.py:871`
- RP: stock_reservasi FK, lokasi FK (packing area), qty ≥ 0. `backend/core/models/documents.py:893`
- SR written per walk slice; top-up on the same lokasi; moved onto the WO line at allocation. `backend/core/sales/reserve.py:125`, `backend/core/sales/reserve.py:101`, `backend/core/sales/reserve.py:138`
- Open claims in SQL. `backend/core/sales/stock.py:89`, `backend/core/sales/stock.py:101`
- Checkout (RP, selisih RB); order cancel (RB for every open held claim). `backend/core/sales/fulfillment.py:248`, `backend/core/sales/reserve.py:310`

## Connected to

- **owns:** none
- **owned-by:** its order; once allocated, a [work-order](../outbound/work-order.md) line
- **joins:** [stock](stock.md), [lokasi-stock](../masters/lokasi-stock.md), [stock-log](stock-log.md), [stock-opname](stock-opname.md)
- **looks-like-but-is-not:** [barang-pindah](barang-pindah.md); a claim moves nothing

## If you change this

- **Hits:** `open_sisa_by_row` (used by purchasing putaway / correction, gudang available, allocation); WO state (`is_checked_out`, `missing_by_line`); `held_by_barang` (an order's own held stock at allocation); penalty users on the agreement
- **Does not hit:** `Stock.qty` until checkout

## Surfaces

| Surface | Role |
|---|---|
| Work order page (claims, checkout) | read / write |
| Reserve stock; Cancel on a PENDING order | write (SR; RB) |

## See

- Source: [stock.py](../../../backend/core/sales/stock.py)
