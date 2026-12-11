---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/documents.py:420
description: Online store order; created only from CSV; no customer, no min_qty
---

# OnlineOrder (OO)

A marketplace order. Code: `OnlineOrder`, `OnlineOrderDetail`. Sidebar: Penjualan → Online Order.

## Why this shape

An OO has an [online-store](../masters/online-store.md) instead of a customer lokasi, and lines carry hrg_jual and a nominal (amount) discount instead of msrp and %. There is no `min_qty` and no `min_qty_ditunggu`, so an OO is always ENTERED until its stock check. It shares the `OrderKind` machinery with SO/KO/TO.

## Shape

- Header: dokumen PK, tanggal, online_store FK. `backend/core/models/documents.py:420`
- Lines: unique per barang, qty ≥ 0, hrg_jual, diskon_nominal. `backend/core/models/documents.py:435`
- Kind `OO`. `backend/core/sales/orders.py:70`
- Line parse: hrg_jual defaults to `hrg_retail`; diskon_nominal ≤ hrg_jual × qty. `backend/core/sales/orders.py:290`

## Connected to

- **owns:** OnlineOrderDetail
- **owned-by:** [online-store](../masters/online-store.md)
- **joins:** [work-order](work-order.md); [reference-document](../documents/reference-document.md)
- **looks-like-but-is-not:** [outbound-orders](outbound-orders.md)

## If you change this

- **Hits:** `KINDS['OO']`; OO CSV template and `ORDER_EXAMPLES.OO`; order list customer/store column; faktur columns `online_store`, `hrg_jual`, `diskon_nominal`
- **Does not hit:** [lokasi-customer](../masters/lokasi-customer.md)

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Online Order | read; New OO opens the CSV import |

## See

- Source: [orders.py](../../../backend/core/sales/orders.py)
