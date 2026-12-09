---
type: object
cluster: documents
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:35
description: The 23-char document id (A80+type+yymmdd+user+serial), creator, dibuat/update_terakhir; PK of every document header
---

# ReferenceDocument

The identity row every business document hangs off: id, type, creator and timestamps. Every header's primary key is a one-to-one to this row.

## Why this shape

One id format across 14 document types means a `StockLog`, `WorkOrder` or `DeliveryEdit` can point at "some document" with one FK. Creator and timestamps live only here, so headers carry no `user`, `created_at` or `updated_at`. The serial is computed as max+1 inside the prefix and retried on `IntegrityError`, which is safe under concurrent saves without a sequence table.

## Shape

- 14 `DocumentType` codes: PO PB PE SO KO KP TO OO WO DE SR BR RP BP. `backend/core/models/documents.py:36`
- id = `A80` + type(2) + yymmdd + user pk(7) + serial(5) = 23 chars. `backend/core/models/documents.py:56`
- DB check: type = id[4:5]. `backend/core/models/documents.py:70`
- `save()` validates every id part and keeps `dibuat` immutable. `backend/core/models/documents.py:81`
- `ReferenceDocument.buat(type, user)` is **the only way to allocate**: max+1 serial, 5 retries, ≤ 99999. `backend/core/models/documents.py:116`
- `ORDER_DOCUMENT_TYPES` {SO,TO,KO,OO}, `EDIT_DOCUMENT_TYPES` {PE,DE}. `backend/core/models/documents.py:22`

## Connected to

- **owns:** nothing; it is owned *through* each header's `dokumen` PK
- **owned-by:** the creating user (`auth_user`, PROTECT)
- **joins:** [document-header](document-header.md) (all headers), [work-order](../outbound/work-order.md) and [delivery-edit](../outbound/delivery-edit.md) via `order`, [stock-log](../stock/stock-log.md) via `reference_doc`
- **looks-like-but-is-not:** the HRD karyawan id. The 7 digits are the **local Django `User.pk`** that sign-in creates as a mirror (`backend/core/views.py:50`), not `karyawan_id`

## If you change this

- **Hits:** every header (PK type), StockLog, WO/DE `order` link, `docs/document-flow.md` "Reference document ids", `test_domain.py`. Adding a type means adding a choice, a migration and the DB check still holding
- **Does not hit:** masters

## Surfaces

| Surface | Role |
|---|---|
| every document save (spec) | allocates with `buat` |
| `test_domain.py` | covers id rules |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [document-flow.md](../../../docs/document-flow.md), "Reference document ids" and "Timestamps"
