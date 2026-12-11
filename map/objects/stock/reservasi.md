---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-11 uncommitted (base c2eca45)
entity: backend/core/models/documents.py:624
description: SR / RB / RP: claim stock at a lokasi for a WO line; cancel part of a claim; pack it to a packing area
---

# StockReservasi, ReservasiBatal, ReservasiPacking

Claims on stock for a work order. Code: `StockReservasi` (SR), `ReservasiBatal` (RB; was `BatalReservasi` BR until 2026-12-11, when BR went to [Barang Rusak](barang-rusak-lost.md)), `ReservasiPacking` (RP); each is a document with its own ReferenceDocument.

## Why this shape

A claim reserves qty on one row without moving it, so picking can happen later and other orders see the reduced availability. `qty_sisa = qty − RB − RP` is never stored. Checkout writes one RP per claim (qty found, may be 0) and moves the found qty to the packing lokasi with a StockLog referencing the RP; any missing qty becomes an RB plus a [stock-opname](stock-opname.md) correction. Cancel writes RBs and lowers the WO line's `qty_diminta`. The three are always edited together because the open-claim sum is shared by every availability check.

## Shape

- SR: work_order_detail FK, lokasi FK, qty > 0, unique (line, lokasi); `qty_sisa`. `backend/core/models/documents.py:624`
- BR: stock_reservasi FK, qty > 0. `backend/core/models/documents.py:657`
- RP: stock_reservasi FK, lokasi FK (packing area), qty ≥ 0. `backend/core/models/documents.py:679`
- SR written per walk slice. `backend/core/sales/reserve.py:208`
- Open claims in SQL. `backend/core/sales/stock.py:85`, `backend/core/sales/stock.py:97`
- Checkout and cancel. `backend/core/sales/fulfillment.py:296`, `backend/core/sales/fulfillment.py:196`

## Connected to

- **owns:** none
- **owned-by:** [work-order](../outbound/work-order.md) lines
- **joins:** [stock](stock.md), [lokasi-stock](../masters/lokasi-stock.md), [stock-log](stock-log.md), [stock-opname](stock-opname.md)
- **looks-like-but-is-not:** [barang-pindah](barang-pindah.md); a claim moves nothing

## If you change this

- **Hits:** `open_sisa_by_row` (used by purchasing putaway / correction, gudang available, stock check); WO state (`is_checked_out`, `missing_by_line`); penalty users on the agreement
- **Does not hit:** `Stock.qty` until checkout

## Surfaces

| Surface | Role |
|---|---|
| Work order page (claims, cancel, checkout) | read / write |

## See

- Source: [stock.py](../../../backend/core/sales/stock.py)
