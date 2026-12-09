---
type: object
cluster: inbound
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:177
description: PO header (supplier, tanggal, dpp, ppn, batal) and PurchaseOrderDetail; states Open/Cancelled/Received
---

# PurchaseOrder and PurchaseOrderDetail

A purchase order to one supplier. Code: `PurchaseOrder` (`PO`), `PurchaseOrderDetail`.

## Why this shape

State is derived, not stored. Open means not `batal` and no PB. Received means a PB exists, exposed as the `received` property. Cancelled means `batal`. Deriving it means a status column cannot disagree with the receipt row. The spec has a save lock the PO row so that cancel, edit and receive cannot race.

## Shape

- dokumen PK, supplier FK PROTECT, tanggal, dpp, ppn, batal. `backend/core/models/documents.py:177`
- `received` property = a `penerimaan` exists. `backend/core/models/documents.py:194`
- Detail: unique (PO, barang), qty > 0, dpp, ppn; CASCADE from header. `backend/core/models/documents.py:203`

## Connected to

- **owns:** PurchaseOrderDetail
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [supplier](../masters/supplier.md), [barang](../masters/barang.md), [penerimaan-barang](penerimaan-barang.md) (one), [penerimaan-barang-edit](penerimaan-barang-edit.md) (many)
- **looks-like-but-is-not:** [outbound-orders](../outbound/outbound-orders.md). Sales can *create* POs for shortages (`docs/penjualan-flow.md` "Waiting and reactivation")

## If you change this

- **Hits:** PB/PE (they read the PO lines); the shortage-PO step in the sales spec; `docs/pembelian-flow.md` "Documents and states"
- **Does not hit:** Stock. A PO never moves stock; only PB/PE do

## Surfaces

| Surface | Role |
|---|---|
| pembelian screens | not built yet (spec) |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [pembelian-flow.md](../../../docs/pembelian-flow.md)
