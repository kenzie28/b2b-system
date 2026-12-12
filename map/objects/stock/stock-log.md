---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-12 f89d575
entity: backend/core/models/documents.py:1073
description: Append-only log: one row per stock move, dari → ke, referencing a document
---

# StockLog

The movement trail. Code: `StockLog`.

## Why this shape

Each row says "qty of barang went from dari to ke because of this document, by this user". It is written by `post_log` together with the two Stock changes. Negative qty is allowed only for PE and DE references (reversals). Some states are **read from the log**: a WO is loaded when a log to `DLV01` references it, handed off when a log leaves `DLV01`. PB increases and checkout shortages do not appear here (see [stock](stock.md)).

## Shape

- tanggal (indexed), barang, dari, ke, reference_doc, qty ≠ 0, user; dari ≠ ke. `backend/core/models/documents.py:1073`
- Negative only for PE / DE. `backend/core/models/documents.py:1108`
- Writer: `post_log`. `backend/core/sales/stock.py:222`
- Read for WO state. `backend/core/sales/state.py:30`, `backend/core/sales/state.py:34`

## Connected to

- **owns:** none
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [stock](stock.md), [barang](../masters/barang.md), [lokasi-stock](../masters/lokasi-stock.md)
- **looks-like-but-is-not:** [barang-pindah](barang-pindah.md); a BP is one kind of document a log can reference; KonsinyasiStockLog ([konsinyasi-lokasi](../masters/konsinyasi-lokasi.md)), the log of consignment-store stock

## If you change this

- **Hits:** every stock post; WO state; Pindah barang history list
- **Does not hit:** PB receive (no log)

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Pindah barang history | read |

## See

- Source: [stock.py](../../../backend/core/sales/stock.py)
