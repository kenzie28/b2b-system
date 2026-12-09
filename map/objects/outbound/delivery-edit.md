---
type: object
cluster: outbound
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:547
description: DE delivery correction on an order (Salah Kirim / Barang Rusak) - qty_asli, qty_selisih, qty_final
---

# DeliveryEdit and DeliveryEditDetail

The correction after delivery: what was agreed versus what was loaded. Product: DE.

## Why this shape

It mirrors [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md) on the outbound side: a new document with signed differences, never an edit of the shipment. It is the only outbound type allowed a negative `StockLog.qty` (units coming back off the truck).

## Shape

- dokumen PK, order FK ReferenceDocument (`delivery_edits`), tanggal, alasan `CorrectionReason`; `save()` → order link check. `backend/core/models/documents.py:547`
- Detail: unique (DE, barang), qty_asli ≥ 0, qty_selisih (signed), `qty_final` = asli + selisih. `backend/core/models/documents.py:571`

## Connected to

- **owns:** DeliveryEditDetail
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [outbound-orders](outbound-orders.md), [online-order](online-order.md), [stock-log](../stock/stock-log.md)
- **looks-like-but-is-not:** [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md)

## If you change this

- **Hits:** `EDIT_DOCUMENT_TYPES`; "Agreement and delivery edit" and "Faktur file" in the spec
- **Does not hit:** WorkOrder rows

## Surfaces

| Surface | Role |
|---|---|
| penjualan screens | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [penjualan-flow.md](../../../docs/penjualan-flow.md), "Agreement and delivery edit"
