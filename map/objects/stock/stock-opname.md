---
type: object
cluster: stock
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:716
description: StockOpname count - qty_komputer vs qty_fisik at a lokasi, selisih; not a document
---

# StockOpname

A stock count: system qty versus physical qty at one lokasi. It is **not** a document: it has no `ReferenceDocument` and an optional user.

## Why this shape

It records an observation, not a posting, so it has no id allocation. The spec uses it on a short checkout to write down qty the picker could not find. `selisih` is derived (fisik − komputer).

## Shape

- barang, lokasi, tanggal, qty_komputer ≥ 0, qty_fisik ≥ 0, user (SET_NULL), keterangan. `backend/core/models/documents.py:716`
- `selisih` property. `backend/core/models/documents.py:742`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [barang](../masters/barang.md), [lokasi-stock](../masters/lokasi-stock.md), [stock](stock.md)
- **looks-like-but-is-not:** a stock adjustment document. Whether an opname changes `Stock` is decided by the flow, not the model

## If you change this

- **Hits:** short-checkout rule in `docs/penjualan-flow.md` "Checkout"
- **Does not hit:** ReferenceDocument or StockLog (no FK to either)

## Surfaces

| Surface | Role |
|---|---|
| checkout (spec) | writes |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
