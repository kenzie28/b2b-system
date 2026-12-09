---
type: object
cluster: stock
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:747
description: StockLog - one movement dari->ke of a barang, tied to a reference document and user; qty never 0, negative only for PE/DE
---

# StockLog

The audit line for one movement of a barang from one lokasi to another, tied to the document that caused it.

## Why this shape

Every movement names its document, so history can be traced back to a creator and a reason. Negative qty is allowed only on PE/DE (corrections) and zero is never allowed; `save()` checks this because a DB check cannot see the document type. `dari` and `ke` are both required, so a receipt from a supplier (not a lokasi) writes **no** log per the spec. That is an open question.

## Shape

- tanggal (indexed datetime), barang, dari, ke, reference_doc FK, qty, user (PROTECT). `backend/core/models/documents.py:747`
- Checks: qty ≠ 0, dari ≠ ke. `save()` adds the negative-only-for-PE/DE rule. `backend/core/models/documents.py:775`

## Connected to

- **owns:** none
- **owned-by:** [reference-document](../documents/reference-document.md) (PROTECT)
- **joins:** [barang](../masters/barang.md), [lokasi-stock](../masters/lokasi-stock.md), [barang-pindah](barang-pindah.md), [reservasi](reservasi.md), [delivery-edit](../outbound/delivery-edit.md)
- **looks-like-but-is-not:** [stock](stock.md). The log is not summed to get the balance

## If you change this

- **Hits:** `EDIT_DOCUMENT_TYPES`; every flow that writes logs (putaway, checkout, load, DE); `docs/document-flow.md` "Stock"
- **Does not hit:** `ReferenceDocument.update_terakhir`. A later log leaves it unchanged by design

## Surfaces

| Surface | Role |
|---|---|
| stock flows | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [document-flow.md](../../../docs/document-flow.md), "Stock"
