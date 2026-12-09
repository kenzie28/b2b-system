---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/masters.py:78
description: A customer's store + ship-to address and on-site contact; outbound orders point here
---

# LokasiCustomer

One delivery point of a customer: store address, ship-to address and the on-site contact. Product: "lokasi customer".

## Why this shape

Outbound orders target a place, not a company. Each order stores `customer_lokasi` plus `jenis_alamat` (KIRIM / TOKO / PT) to choose among this row's two addresses and the customer's `alamat`. A konsinyasi `LokasiStock` can also point here, which ties a consignment shelf to a store.

## Shape

- customer FK PROTECT (`lokasi`), alamat_toko, alamat_kirim (both required), nama_pic, jabatan_pic, no_hp, email. `backend/core/models/masters.py:78`
- Registry `customer_lokasi`, duplicate check on customer + both addresses + nama_pic. `backend/core/registration/registry.py:155`
- `/api/masters/customer-lokasi/reference/` CSV of ids for the lokasi_stock import. `backend/core/registration/services.py:673`

## Connected to

- **owns:** none
- **owned-by:** [customer](customer.md)
- **joins:** [lokasi-stock](lokasi-stock.md) (`customer_lokasi`), [outbound-orders](../outbound/outbound-orders.md) and the shared base in [document-header](../documents/document-header.md)
- **looks-like-but-is-not:** [lokasi-stock](lokasi-stock.md), which is a place where stock sits; this row is an address

## If you change this

- **Hits:** `SPECS['customer_lokasi']`; reference CSV; OutboundOrder FK; LokasiStock FK; seed
- **Does not hit:** Customer's own fields

## Surfaces

| Surface | Role |
|---|---|
| customer form / detail, lokasi CSV | write |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
