---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/documents.py:734
description: SR / RB / RP: claim stock at a lokasi for a WO line (also held for a PENDING order); RB only from checkout or an order cancel; pack it to a packing area
---

# StockReservasi, ReservasiBatal, ReservasiPacking

Claims on stock for a work order. Code: `StockReservasi` (SR), `ReservasiBatal` (RB; was `BatalReservasi` BR until 2026-12-11, when BR went to [Barang Rusak](barang-rusak-lost.md)), `ReservasiPacking` (RP); each is a document with its own ReferenceDocument.

## Why this shape

A claim reserves qty on one row without moving it, so picking can happen later and other orders see the reduced availability. `qty_sisa = qty − RB − RP` is never stored. Checkout writes one RP per claim (qty found, may be 0) and moves the found qty to the packing lokasi with a StockLog referencing the RP; any missing qty becomes an RB plus a [stock-opname](stock-opname.md) correction.

**No manual reservasi batal (owner, 2026-12-12, `docs/design/pending-reserve.md`).** The admin cannot cancel a claim: the WO cancel (`preview_cancel` / `post_cancel`) is removed. An RB is written only by the system, in two posts: checkout, for the selisih between claimed and found; and cancelling a PENDING order that holds stock, one RB for the full open `qty_sisa` of every claim on its DITAHAN WO. So an RB on a claim with no RP is an order-cancel RB, not a checkout shortage (`missing_by_line`). Older manual RBs in test data stay as they are.

**Held claims (owner, 2026-12-12).** [Reserve stock](../../processes/pending-reserve.md) writes SRs for a PENDING order on its DITAHAN [work order](../outbound/work-order.md). They are ordinary claims, so every availability check (new orders, pending release, Pindah barang) already sees the held stock as gone; no new claim type. A line keeps one SR per lokasi: a top-up on a lokasi it already claims raises that SR's qty instead of adding a row, only while the WO is DITAHAN or at its allocation, and never after an RP or RB on it. The three are always edited together because the open-claim sum is shared by every availability check.

## Shape

- SR: work_order_detail FK, lokasi FK, qty > 0, unique (line, lokasi) (a top-up raises qty); `qty_sisa`. `backend/core/models/documents.py:734`
- RB: stock_reservasi FK, qty > 0. `backend/core/models/documents.py:767`
- RP: stock_reservasi FK, lokasi FK (packing area), qty ≥ 0. `backend/core/models/documents.py:789`
- SR written per walk slice; top-up on the same lokasi. `backend/core/sales/reserve.py:118`, `backend/core/sales/reserve.py:99`
- Open claims in SQL. `backend/core/sales/stock.py:89`, `backend/core/sales/stock.py:101`
- Checkout (RP, selisih RB); order cancel (RB for every open held claim). `backend/core/sales/fulfillment.py:251`, `backend/core/sales/reserve.py:304`

## Connected to

- **owns:** none
- **owned-by:** [work-order](../outbound/work-order.md) lines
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
