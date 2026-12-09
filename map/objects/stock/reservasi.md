---
type: object
cluster: stock
universe: schema-only
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/documents.py:612
description: Claim lifecycle - StockReservasi (SR claim on a WO line at a lokasi), BatalReservasi (BR cancel), ReservasiPacking (RP pack); qty_sisa
---

# StockReservasi, BatalReservasi, ReservasiPacking

The claim lifecycle. An SR claims qty for a WO line at a lokasi, a BR cancels part of a claim, and an RP packs part of it. They share one card because `qty_sisa` is defined across all three.

## Why this shape

`StockReservasi.qty` never changes after posting. What remains is derived: `qty_sisa = qty − Σ BR.qty − Σ RP.qty`. Every partial cancel or pack is therefore its own document with its own creator, and the history cannot be rewritten. There is one claim per (WO line, lokasi). Per the spec, a short pack writes a BR for the missing qty.

## Shape

- `StockReservasi` (SR): work_order_detail FK (`claims`), lokasi FK, qty > 0; unique (line, lokasi). `backend/core/models/documents.py:612`
- `qty_sisa` property. `backend/core/models/documents.py:638`
- `BatalReservasi` (BR): stock_reservasi FK (`batal`), qty > 0. `backend/core/models/documents.py:645`
- `ReservasiPacking` (RP): stock_reservasi FK (`packing`), lokasi FK, qty ≥ 0. `backend/core/models/documents.py:667`
- Nothing in the model stops Σ BR + Σ RP from exceeding SR.qty; the flow must check it

## Connected to

- **owns:** BR and RP rows hang off an SR
- **owned-by:** [reference-document](../documents/reference-document.md) (each is a document)
- **joins:** [work-order](../outbound/work-order.md) lines, [lokasi-stock](../masters/lokasi-stock.md), [stock](stock.md), [stock-log](stock-log.md)
- **looks-like-but-is-not:** a column on Stock. Claimed qty is not subtracted from `Stock.qty`; a flow computes free stock = qty − open qty_sisa

## If you change this

- **Hits:** the PE floor check (`docs/pembelian-flow.md`: a PE may not take the gudang row below open qty_sisa); "Stock check", "Cancel a claim", "Checkout" in the sales spec; registration rejects SR/BR/RP files
- **Does not hit:** the order lines (`qty` stays)

## Surfaces

| Surface | Role |
|---|---|
| sales stock flow | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [penjualan-flow.md](../../../docs/penjualan-flow.md), "Stock check"
