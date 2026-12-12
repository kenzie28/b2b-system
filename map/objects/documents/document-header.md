---
type: object
cluster: documents
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/documents.py:148
description: Abstract header bases: type check against the ReferenceDocument, touches update_terakhir; OutboundOrder adds the customer-order fields
---

# DocumentHeader and OutboundOrder

Abstract bases for typed document headers. Code: `DocumentHeader`, `OutboundOrder`.

## Why this shape

Every header must sit on a ReferenceDocument of its own type; `save()` enforces it and bumps `update_terakhir` on the reference row. `OutboundOrder` holds what SO, KO and TO share (tanggal, customer_lokasi, jenis_alamat, min_qty_ditunggu, batal), so the three are one shape with different detail columns. OO does not inherit it.

## Shape

- `DocumentHeader.save`: dokumen required and of `DOCUMENT_TYPE`; updates `update_terakhir`. `backend/core/models/documents.py:148`
- `OutboundOrder` fields. `backend/core/models/documents.py:163`
- `_validate_order_link`: WO and DE may only point at SO/TO/KO/OO. `backend/core/models/documents.py:175`

## Connected to

- **owns:** none (abstract)
- **owned-by:** none
- **joins:** [reference-document](reference-document.md); inherited by every header card
- **looks-like-but-is-not:** a table; abstract models have none

## If you change this

- **Hits:** every header model (migration for each concrete table if a field is added); `OrderKind.header_fields` and order CSV columns (`backend/core/sales/orders.py:39`)
- **Does not hit:** detail tables

## Surfaces

| Surface | Role |
|---|---|
| none directly | |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
