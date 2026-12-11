---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/masters.py:121
description: Barang (7-digit item) and per-supplier price history written by receipts
---

# Barang and BarangSupplier

The item master: 7-digit id, barcode, unit, prices, suppliers. Code: `Barang`, `BarangSupplier` (through table for supplier history).

## Why this shape

Every document line and stock row points at Barang with PROTECT, so a barang that has moved can never be deleted. Registration sets identity fields and `supplier_default`; arrival dates, `supplier_terakhir`, last price and the moving average are written only by a receipt or its correction. The Barang row is also the **mutex** for stock posts: `lock_barang` row-locks it before any stock read. `barcode` is deliberately not unique: legacy imports may clash, and Barcode ganda lists the clashes.

## Shape

- id CharField 7 `numeric_id(7)`; barcode nullable, indexed, not unique. `backend/core/models/masters.py:121`, `backend/core/models/masters.py:123`
- supplier_default FK required; supplier_terakhir FK; supplier_history M2M through BarangSupplier. `backend/core/models/masters.py:131`
- hrg_beli_terakhir, hrg_beli_rata_rata, hrg_retail; check terakhir_datang ≥ pertama_datang. `backend/core/models/masters.py:150`, `backend/core/models/masters.py:158`
- `BarangSupplier`: unique (barang, supplier), dates, per-supplier last and average price. `backend/core/models/masters.py:95`
- Written by PB / PE: `post_introducing_cost`, `post_existing_cost`. `backend/core/purchasing/service.py:385`, `backend/core/purchasing/service.py:408`
- Lock: `lock_barang`. `backend/core/sales/stock.py:60`
- Barcode written by Cetak Barcode. `backend/core/gudang/service.py:401`

## Connected to

- **owns:** BarangSupplier rows, [barcode-histori](../gudang/barcode-histori.md)
- **owned-by:** none
- **joins:** [supplier](supplier.md); every `*Detail` line; [stock](../stock/stock.md), [stock-log](../stock/stock-log.md)
- **looks-like-but-is-not:** [stock](../stock/stock.md). Barang has no quantity; quantity is per (barang, lokasi)

## If you change this

- **Hits:** `SPECS['barang']`; every detail table FK; price rules in purchasing service; `hrg_retail` as the default msrp / hrg_jual in order CSV (`backend/core/sales/orders.py:228`); barcode rules in gudang service; seed ids 0001001–0001003
- **Does not hit:** Stock rows. Registering a barang creates no stock

## Surfaces

| Surface | Role |
|---|---|
| admin UI Master → Barang | read / write identity |
| PB / PE posts | write prices, dates, suppliers |
| Cetak Barcode | writes barcode |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
