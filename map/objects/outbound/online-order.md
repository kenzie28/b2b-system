---
type: object
cluster: outbound
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:421
description: OnlineOrder (OO) from a marketplace store - hrg_jual and diskon_nominal per line, no ship-to
---

# OnlineOrder and OnlineOrderDetail

An order from a marketplace store. Product: OO.

## Why this shape

It inherits `DocumentHeader`, not `OutboundOrder`: there is no customer lokasi, no address choice and no min_qty. The price is what the marketplace charged (`hrg_jual`, `diskon_nominal` as an amount, not a percent). It still counts as an order for WO/DE linking.

## Shape

- dokumen PK, tanggal, online_store FK. `backend/core/models/documents.py:421`
- Detail: unique (OO, barang), qty ≥ 0, hrg_jual, diskon_nominal. `backend/core/models/documents.py:436`

## Connected to

- **owns:** OnlineOrderDetail
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [online-store](../masters/online-store.md), [work-order](work-order.md)
- **looks-like-but-is-not:** [outbound-orders](outbound-orders.md)

## If you change this

- **Hits:** `ORDER_DOCUMENT_TYPES` membership; "Online order" in the spec; surat jalan prints the store
- **Does not hit:** LokasiCustomer

## Surfaces

| Surface | Role |
|---|---|
| penjualan screens | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [penjualan-flow.md](../../../docs/penjualan-flow.md), "Online order"
