---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/masters.py:77
description: A customer store + ship-to address; SO/KO/TO point here
---

# LokasiCustomer

One store of a customer: shop address, ship-to address and the on-site contact. Code: `LokasiCustomer`. In order CSVs the column is `customer_lokasi` (integer id).

## Why this shape

An order needs a delivery address and a person to hand over to, which belong to a store, not to the customer company. `jenis_alamat` on the order picks which address prints (toko, kirim, or the PT's own). A KONSINYASI [lokasi-stock](lokasi-stock.md) links back here, which is how a KO knows where consigned stock goes.

## Shape

- FK customer PROTECT `related_name='lokasi'`; alamat_toko, alamat_kirim, nama_pic, no_hp, email. `backend/core/models/masters.py:77`
- Order header FK. `backend/core/models/documents.py:162`
- Order CSV parse: positive integer id, customer must be aktif. `backend/core/sales/orders.py:166`
- KO destination: exactly one active KONSINYASI lokasi for this lokasi customer. `backend/core/sales/stock.py:194`

## Connected to

- **owns:** none
- **owned-by:** [customer](customer.md)
- **joins:** [outbound-orders](../outbound/outbound-orders.md); [lokasi-stock](lokasi-stock.md) (`customer_lokasi` on KONSINYASI rows)
- **looks-like-but-is-not:** [lokasi-stock](lokasi-stock.md); that is where stock sits, this is where an order ships

## If you change this

- **Hits:** `parse_header` and order CSV columns (`backend/core/sales/orders.py:166`); `resolve_address` (`backend/core/sales/orders.py:435`); KO agreement destination (`backend/core/sales/fulfillment.py:431`); print / faktur pages
- **Does not hit:** OnlineOrder

## Surfaces

| Surface | Role |
|---|---|
| admin UI Customer detail (child rows) | read / write |
| order CSV `customer_lokasi` column | reads |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
