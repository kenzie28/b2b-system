---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/masters.py:175
description: LokasiStock (5-char id) - one fixed GUDANG (settings.GUDANG_ID), RAK shelves, TOKO, KONSINYASI, DELIVERY, HILANG
---

# LokasiStock

A place where stock sits. Product: "stock lokasi". Types: the gudang (the one warehouse floor), rak (a shelf in it), toko, konsinyasi (a consignee's site), delivery (truck / handed over) and hilang (lost-goods bin).

## Why this shape

Stock and every movement are keyed on (barang, lokasi), so "on a shelf", "on the truck" and "at a consignee" are lokasi rows, not flags on the stock row. **There is one warehouse** (owner decision, 2026-12-09: no second warehouse expected for 5+ years). It is a fixed row named by `settings.GUDANG_ID`, not a constant with no row, because `Stock`, `StockLog`, `StockReservasi` and `BarangPindah` all need a real FK target. A migration creates the row and registration never offers `GUDANG`, so no "only one" validation is needed. A second warehouse would bring back a `gudang` parent on RAK (an additive migration) and one outer loop in the stock walk.

## Shape

- id `UpperCaseCharField` 5; nama; tipe (default RAK); customer_lokasi FK; aktif. `backend/core/models/masters.py:175`
- `Tipe` adds `HILANG` (was `HIL01` as a GUDANG). `backend/core/models/masters.py:182`
- `LokasiStock.gudang()` returns the warehouse row; stock flows call it and never hardcode the id. `backend/core/models/masters.py:211`
- `save()` backstop: GUDANG only for `GUDANG_ID`; that row cannot change tipe or go inactive. `backend/core/models/masters.py:220`
- `GUDANG_ID` setting (env, default GDG01). `backend/b2b_system/settings.py:192`
- Migration: guard (aborts on any other GUDANG), drop `gudang`, create the row. `backend/core/migrations/0004_single_gudang.py`
- Registry `lokasi_stock`, tipe choices without GUDANG. `backend/core/registration/registry.py:211`
- Edits to the warehouse row (rename only). `backend/core/registration/services.py:429`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [lokasi-customer](lokasi-customer.md); [stock](../stock/stock.md), [stock-log](../stock/stock-log.md) (dari/ke), [reservasi](../stock/reservasi.md), [barang-pindah](../stock/barang-pindah.md), [konsinyasi-penjualan](../outbound/konsinyasi-penjualan.md)
- **looks-like-but-is-not:** [lokasi-customer](lokasi-customer.md), which is an address. A KONSINYASI or TOKO lokasi may point at one

## If you change this

- **Hits:** `Tipe` (registry choices, migration); computer stock = gudang row + active RAK rows (`docs/penjualan-flow.md` "Lokasi"); PB/PE land on `gudang()` (`docs/pembelian-flow.md`); seed ids RAK01…HIL01; `test.sh` reset list
- **Does not hit:** Barang. Adding a second warehouse does **not** hit Stock or documents, only this model, the registry and the stock walk

## Surfaces

| Surface | Role |
|---|---|
| admin UI Stock lokasi screens | read / write (GDG01: rename only) |
| future PB / PE / putaway / stock check | call `LokasiStock.gudang()` |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
- Spec: [domain-model.md](../../../docs/domain-model.md), "LokasiStock"
