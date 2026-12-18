---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-18 PENDING
entity: backend/core/models/masters.py:121
description: Barang (7-digit item), its packaging tiers (BarangKemasan) and per-supplier price history written by receipts
---

# Barang, BarangKemasan and BarangSupplier

The item master: 7-digit id, barcode, base unit, prices, suppliers, and any number of packaging tiers above the base unit. Code: `Barang`, `BarangKemasan` (packaging tiers), `BarangSupplier` (through table for supplier history).

## Why this shape

**Decision (owner, 2026-12-18): `blokir` is app80's code, copied as it is.** 0 = not blocked; 1–10 name the reason (app80 `sr_brgblokirket`). Every app80 barang comes over, blocked or not, and the [transformer](../../processes/transformer-sync.md) sets `aktif = (blokir == 0)` on every run. Registration and CSV take `blokir` (0–99) as a plain column and do not tie it to `aktif`. `satuan` is not copied from app80 (owner: not maintained there).

Every document line and stock row points at Barang with PROTECT, so a barang that has moved can never be deleted. Registration sets identity fields and `supplier_default`; arrival dates, `supplier_terakhir`, last price and the moving average are written only by a receipt or its correction. The Barang row is also the **mutex** for stock posts: `lock_barang` row-locks it before any stock read. `barcode` is deliberately not unique: legacy imports may clash, and Barcode ganda lists the clashes.

**Packaging tiers (owner, 2026-12-17).** A barang comes packed in a variable number of tiers: a correction pen is a box of 12 PCS in a karton of 10 boxes; a pen is a pack of 12 PCS in a box of 10 packs in a karton of 20 boxes. `Barang.satuan` is the base unit (isi 1), and each `BarangKemasan` row is one tier above it, with `isi` counted in **base units**: pen PACK 12, BOX 120, KARTON 2400. So tiers sort by isi with no level number to renumber, and a conversion is one multiplication. Editing one tier never silently changes the totals of the others. `rincian` (read only) shows a tier the way the carton prints it: BOX 120 is "10 PACK".

Every stock and document qty stays an integer in the base unit; a tier only converts or shows a qty. The owner decided (2026-12-17) there is **no** sealed-versus-loose stock (count PCS), **no** barcode per tier, and **no** rounding of a PO or saran to whole cartons. So tiers touch nothing outside the master.

Each tier's isi must be a multiple of the next smaller tier's isi (the base unit counts as 1), so the tiers nest. A tier's satuan is not the base unit and is used once per barang, and so is its isi. The nesting rule spans rows, so registration checks it, not the database (`_check_kemasan`). Only a pair with a new tier can break, and divisibility carries along the chain, so each new tier is checked against its neighbours. The check locks the Barang row, so two saves cannot each pass alone. Removing a tier keeps the rest nested, so a tier can be deleted (the only master row that can be). A barang's own satuan cannot be changed to one of its tier names.

## Shape

- id CharField 7 `numeric_id(7)`; barcode nullable, indexed, not unique. `backend/core/models/masters.py:121`, `backend/core/models/masters.py:123`
- supplier_default FK required; supplier_terakhir FK; supplier_history M2M through BarangSupplier. `backend/core/models/masters.py:131`
- hrg_beli_terakhir, hrg_beli_rata_rata, hrg_retail; check terakhir_datang ≥ pertama_datang. `backend/core/models/masters.py:150`, `backend/core/models/masters.py:158`
- `BarangSupplier`: unique (barang, supplier), dates, per-supplier last and average price. `backend/core/models/masters.py:95`
- `BarangKemasan`: barang FK (CASCADE, `related_name='kemasan'`), satuan (`UpperCaseCharField` 10), isi (base units); unique (barang, satuan), unique (barang, isi), isi ≥ 2; ordered by isi. `backend/core/models/masters.py:175`
- Nesting check, base-unit clash on a barang edit, rincian. `backend/core/registration/validation.py:30`, `backend/core/registration/validation.py:210`, `backend/core/registration/serialize.py:21`
- Written by PB / PE: `post_introducing_cost`, `post_existing_cost`. `backend/core/purchasing/service.py:374`, `backend/core/purchasing/service.py:397`
- Lock: `lock_barang`. `backend/core/stock.py:47`
- Barcode written by Cetak Barcode (`cetak_barcode`). `backend/core/gudang/barcode.py:58`
- `blokir` small int, default 0. `backend/core/models/masters.py:160`; registry column kind `blokir` `backend/core/registration/registry.py:215`, `backend/core/registration/parsing.py:136`

## Connected to

- **owns:** BarangSupplier rows, BarangKemasan rows, [barcode-histori](../gudang/barcode-histori.md)
- **owned-by:** none
- **joins:** [supplier](supplier.md); every `*Detail` line; [stock](../stock/stock.md), [stock-log](../stock/stock-log.md)
- **looks-like-but-is-not:** [stock](../stock/stock.md). Barang has no quantity; quantity is per (barang, lokasi), always in the base unit. A BarangKemasan row is not a unit any qty is stored in.

## If you change this

- **Hits:** `SPECS['barang']` and `SPECS['barang_kemasan']`; every detail table FK; price rules in purchasing service; `hrg_retail` as the default msrp / hrg_jual in order CSV (`backend/core/sales/orders.py:238`); barcode rules in gudang service; seed ids 0001001–0001003 (0001001 has PACK 10, BOX 50, KARTON 200)
- **Does not hit:** Stock rows. Registering a barang creates no stock. Adding, editing or deleting a tier changes no qty anywhere.
- **If a tier ever carries a qty** (sealed cartons, tier barcodes, ordering in KARTON), that is a new decision: stock and every `*Detail` qty are base units today, and a tier's isi can be edited after the fact, so a document would have to copy the isi it used.

## Surfaces

| Surface | Role |
|---|---|
| admin UI Master → Barang, tab Detail | read / write identity |
| admin UI Master → Barang, tab Kemasan (Add, Upload CSV, edit, Delete) | read / write tiers |
| PB / PE posts | write prices, dates, suppliers |
| Cetak Barcode | writes barcode |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
- Registration: [master-registration](../../processes/master-registration.md), [master-registry](../platform/master-registry.md)
