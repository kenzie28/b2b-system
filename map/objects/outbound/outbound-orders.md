---
type: object
cluster: outbound
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:315
description: SalesOrder (SO), KonsinyasiOrder (KO), TransferOrder (TO) and their details - qty, min_qty; SO also msrp, diskon
---

# SalesOrder, KonsinyasiOrder, TransferOrder

The three customer-facing outbound orders: a sale (SO), stock sent on consignment (KO) and a transfer to the customer's own lokasi (TO). They share one card because all three inherit `OutboundOrder` and follow one path in the spec. One card per type is the default; this one breaks it on purpose.

## Why this shape

Each line has `qty` and `min_qty`. When stock is short, the spec reserves if at least `min_qty` is available. Otherwise it drops the line, or waits on a PO when the header's `min_qty_ditunggu` is on. Only SO carries price (`msrp`, `diskon` %), because KO is settled later through [konsinyasi-penjualan](konsinyasi-penjualan.md) and TO is not a sale.

## Shape

- `SalesOrder` / `SalesOrderDetail` (qty ≥ 0, min_qty ≥ 0, msrp, diskon %). `backend/core/models/documents.py:315`
- `KonsinyasiOrder` / detail (qty, min_qty). `backend/core/models/documents.py:347`
- `TransferOrder` / detail (qty, min_qty). `backend/core/models/documents.py:384`
- Header fields from `OutboundOrder`. `backend/core/models/documents.py:160`
- All detail tables: unique (header, barang), CASCADE

## Connected to

- **owns:** their detail lines
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [lokasi-customer](../masters/lokasi-customer.md), [barang](../masters/barang.md), [work-order](work-order.md) (via `order`), [purchase-order](../inbound/purchase-order.md) (shortage, spec)
- **looks-like-but-is-not:** [online-order](online-order.md), which has no customer, no min_qty and a store instead

## If you change this

- **Hits:** `ORDER_DOCUMENT_TYPES`; WorkOrder/DeliveryEdit order link; the stock-check rules (`docs/penjualan-flow.md` "Stock check", "Waiting and reactivation")
- **Does not hit:** Stock directly. Orders claim stock only through WO → SR

## Surfaces

| Surface | Role |
|---|---|
| penjualan screens | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [penjualan-flow.md](../../../docs/penjualan-flow.md), "Customer order"
