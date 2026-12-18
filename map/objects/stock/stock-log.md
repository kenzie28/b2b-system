---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/models/stock.py:307
description: Append-only log: one row per stock move, dari → ke, referencing a document
---

# StockLog

The movement trail. Code: `StockLog`.

## Why this shape

Each row says "qty of barang went from dari to ke because of this document, by this user". It is written by `post_log` together with the two Stock changes. Negative qty is allowed only for PE and DE references (reversals). Some states are **read from the log**: a WO is loaded when a log to `DLV01` references it, handed off when a log leaves `DLV01`. PB increases and the picker's and checker's shortages (Barang Hilang) do not appear here; the picker's move to the checker area does, under the WO's id (see [stock](stock.md)). A [customer retur](../retur/customer-retur.md) count logs each counted unit `OUT01` → lantai under the SR / OR / KR / TR. A [Retur Pembelian](../retur/purchase-retur.md) logs only the rak → lantai part of its take; the units then leave the lantai directly, as a PB's arrive there directly, so the PR is the trail.

## Shape

- tanggal (indexed), barang, dari, ke, reference_doc, qty ≠ 0, user; dari ≠ ke. `backend/core/models/stock.py:307`
- Negative only for PE / DE. `backend/core/models/stock.py:342`
- Writer: `post_log`. `backend/core/stock.py:181`
- Read for WO state. `backend/core/sales/state.py:33`, `backend/core/sales/state.py:37`
- Retur writers: `counting.selesai`, `pembelian._take`. `backend/core/retur/counting.py:141`, `backend/core/retur/pembelian.py:160`

## Connected to

- **owns:** none
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [stock](stock.md), [barang](../masters/barang.md), [lokasi-stock](../masters/lokasi-stock.md)
- **looks-like-but-is-not:** [barang-pindah](barang-pindah.md); a BP is one kind of document a log can reference; KonsinyasiStockLog ([konsinyasi-lokasi](../masters/konsinyasi-lokasi.md)), the log of consignment-store stock

## If you change this

- **Hits:** every stock post; WO state; Pindah barang history list; the retur's handed-over test (`_handed_over`, a log out of DLV01)
- **Does not hit:** PB receive (no log)

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Pindah barang history | read |

## See

- Source: [stock.py](../../../backend/core/stock.py)
