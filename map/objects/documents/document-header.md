---
type: object
cluster: documents
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:145
description: Abstract DocumentHeader (type check, bumps update_terakhir) and OutboundOrder (tanggal, customer_lokasi, jenis_alamat, min_qty_ditunggu)
---

# DocumentHeader and OutboundOrder

The abstract bases every document header inherits. `DocumentHeader` enforces "my `dokumen` has my type". `OutboundOrder` adds the shared outbound-order fields.

## Why this shape

Saving any header (or a line through its header) has to move `ReferenceDocument.update_terakhir`, and headers cannot be trusted to remember that, so the base `save()` does it. A later `StockLog` does not touch it, because logs are not header saves. `min_qty_ditunggu` is the "wait for stock instead of dropping the line" flag from the sales path.

## Shape

- `DocumentHeader` (abstract): `DOCUMENT_TYPE`; `save()` requires `dokumen` of that type, then updates `update_terakhir`. `backend/core/models/documents.py:145`
- `document_pk(related_name)`: OneToOne to ReferenceDocument, PROTECT, primary key. `backend/core/models/documents.py:26`
- `OutboundOrder(DocumentHeader)` (abstract): tanggal, customer_lokasi FK, jenis_alamat, min_qty_ditunggu. `backend/core/models/documents.py:160`
- `_validate_order_link`: a WO/DE `order` must be SO/TO/KO/OO. `backend/core/models/documents.py:170`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [reference-document](reference-document.md); inherited by every header card in [inbound](../inbound/_index.md), [outbound](../outbound/_index.md), and SR/BR/RP/BP in [stock](../stock/_index.md)
- **looks-like-but-is-not:** a header with its own timestamps; none has them

## If you change this

- **Hits:** all 13 concrete headers; their migrations if fields move; `test_domain.py`
- **Does not hit:** detail lines. Saving a `*Detail` alone does **not** bump `update_terakhir`; a flow must re-save the header or update the reference document itself

## Surfaces

| Surface | Role |
|---|---|
| every document flow (spec) | inherits |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
