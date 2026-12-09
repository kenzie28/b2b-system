---
type: object
cluster: stock
universe: schema-only
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/documents.py:690
description: BP move of one barang between two different lokasi (putaway gudang -> rak, shelf-to-shelf moves)
---

# BarangPindah

Moving one barang from one lokasi to another. Product: BP. The main use is putaway (the gudang floor → a rak) after a receipt. The operator picks only the rak; the source is always `LokasiStock.gudang()`.

## Why this shape

It is a single-line document (barang, dari, ke, qty) rather than a header with lines, because each move gets its own `StockLog`. `dari ≠ ke` is enforced by both a check and `save()`. Per the spec, putaway moves stock rows but leaves computer stock unchanged and leaves claims on their original lokasi.

## Shape

- dokumen PK, barang FK, dari FK, ke FK, qty > 0; check ends_differ. `backend/core/models/documents.py:690`

## Connected to

- **owns:** none
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [stock](stock.md) (two rows), [stock-log](stock-log.md) (one row, reference_doc = this BP)
- **looks-like-but-is-not:** [stock-log](stock-log.md). BP is the decision; the log is the audit line

## If you change this

- **Hits:** "Putaway" in `docs/pembelian-flow.md`; registration rejects BP files
- **Does not hit:** claims

## Surfaces

| Surface | Role |
|---|---|
| putaway screen | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [pembelian-flow.md](../../../docs/pembelian-flow.md), "Putaway"
