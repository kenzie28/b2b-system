---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-13 PENDING
entity: backend/core/models/masters.py:77
description: A customer store + ship-to address; SO/KO/TO point here
---

# LokasiCustomer

One store of a customer: shop address, ship-to address and the on-site contact. Code: `LokasiCustomer`. Orders pick it in the order upload window (not a CSV column since 2026-12-13, owner); the order keeps it as `customer_lokasi`.

## Why this shape

An order needs a delivery address and a person to hand over to, which belong to a store, not to the customer company. `jenis_alamat` on the order picks which address prints (toko, kirim, or the PT's own). A [KonsinyasiLokasi](konsinyasi-lokasi.md) links back here, which is how a KO knows where consigned stock goes.

## Shape

- FK customer PROTECT `related_name='lokasi'`; alamat_toko, alamat_kirim, nama_pic, no_hp, email. `backend/core/models/masters.py:77`
- Order header FK. `backend/core/models/documents.py:163`
- Order CSV parse: positive integer id, customer must be aktif. `backend/core/sales/orders.py:177`
- KO destination: exactly one active KonsinyasiLokasi for this lokasi customer. `backend/core/sales/stock.py:190`

## Connected to

- **owns:** none
- **owned-by:** [customer](customer.md)
- **joins:** [outbound-orders](../outbound/outbound-orders.md); [konsinyasi-lokasi](konsinyasi-lokasi.md) (`customer_lokasi`)
- **looks-like-but-is-not:** [lokasi-stock](lokasi-stock.md); that is where stock sits, this is where an order ships

## If you change this

- **Hits:** `parse_header` and order CSV columns (`backend/core/sales/orders.py:177`); `resolve_address` (`backend/core/sales/orders.py:426`); KO agreement destination (`backend/core/sales/fulfillment.py:402`); print / faktur pages
- **Does not hit:** OnlineOrder

## Surfaces

| Surface | Role |
|---|---|
| admin UI Customer detail → Lokasi tab: Add, Upload CSV for that customer (only there; [master-registration](../../processes/master-registration.md)) | read / write |
| order upload window: Customer Lokasi and the address of each Jenis Alamat (Kirim = `alamat_kirim`, Toko = `alamat_toko`, PT = the customer's `alamat`) | reads |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
