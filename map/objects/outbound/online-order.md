---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-18 PENDING
entity: backend/core/models/outbound.py:138
description: Online store order; created only from CSV and allocated at once; no customer, no min_qty_diminta, never PENDING
---

# OnlineOrder (OO)

A marketplace order. Code: `OnlineOrder`, `OnlineOrderDetail`. Sidebar: Penjualan → Online Order.

## Why this shape

An OO has an [online-store](../masters/online-store.md) instead of a customer lokasi, and lines carry hrg_jual and a nominal (amount) discount instead of msrp and %. There is no `min_qty_diminta` and no `min_qty_ditunggu`, so an OO never waits: at CSV confirm each line gets `qty_alokasi = min(qty_komputer, qty_diminta)`, or 0 when computer stock is 0 (owner, 2026-12-12; see [order-ditolak](order-ditolak.md)). It shares the `OrderKind` machinery and the allocation with SO/KO/TO. The faktur still prorates `diskon_nominal` over `qty_diminta`.

## Shape

- Header: dokumen PK, tanggal, online_store FK. `backend/core/models/outbound.py:138`
- Lines: unique per barang, `qty_diminta` ≥ 0, `qty_komputer` / `qty_alokasi` (same constraints as SO/KO/TO, without the min rule), hrg_jual, diskon_nominal. `backend/core/models/outbound.py:153`
- Kind `OO`. `backend/core/sales/orders.py:81`
- Line parse: hrg_jual defaults to `hrg_retail`; diskon_nominal ≤ hrg_jual × qty_diminta. `backend/core/sales/orders.py:300`

## Connected to

- **owns:** OnlineOrderDetail
- **owned-by:** [online-store](../masters/online-store.md)
- **joins:** [work-order](work-order.md); [order-ditolak](order-ditolak.md); [reference-document](../documents/reference-document.md); [customer-retur](../retur/customer-retur.md) (OR; its Nota Retur prorates the line's `diskon_nominal` share)
- **looks-like-but-is-not:** [outbound-orders](outbound-orders.md)

## If you change this

- **Hits:** `KINDS['OO']`; OO CSV template and `ORDER_EXAMPLES.OO`; order list customer/store column; faktur columns `online_store`, `hrg_jual`, `diskon_nominal`
- **Does not hit:** [lokasi-customer](../masters/lokasi-customer.md)

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Online Order | read; New OO opens the CSV import |
| Order detail (closed OO) | Online Retur links and **Create Retur** |

## See

- Source: [orders.py](../../../backend/core/sales/orders.py)
