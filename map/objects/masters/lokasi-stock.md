---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/masters.py:175
description: Stock places: the gudang (settings.GUDANG_ID), RAK under it, TOKO, KONSINYASI, DELIVERY, and special ids
---

# LokasiStock

A place where stock can sit. Code: `LokasiStock`, 5-char id, `tipe` in GUDANG, RAK, TOKO, KONSINYASI, DELIVERY.

## Why this shape

Every quantity is a [stock](../stock/stock.md) row keyed by (barang, lokasi), so states like "on the truck" or "lost" are lokasi too, not flags. Code relies on **registered ids**, not just `tipe`:

| Id | Role | Named in |
|---|---|---|
| `settings.GUDANG_ID` (default `GDG01`) | the warehouse floor; every receipt lands here | `backend/b2b_system/settings.py:191` |
| `HIL01` | lost (GUDANG tipe, never sold from) | `backend/core/sales/stock.py:27` |
| `RSK01` | damaged, waiting for a decision (GUDANG tipe) | `backend/core/sales/stock.py:31` |
| `DLV01` | on the truck (load) | `backend/core/sales/stock.py:28` |
| `OUT01` | handed to the customer | `backend/core/sales/stock.py:29` |
| other DELIVERY rows (e.g. `PCK01`) | packing area | `backend/core/gudang/service.py:83` |

**Decision (owner, 2026-12-11): one gudang.** The code has not caught up yet: `docs/gudang-flow.md` says one GUDANG row read through `LokasiStock.gudang()`. On main that method does not exist; purchasing and gudang read `settings.GUDANG_ID` directly, but the sales reserve walk takes **every** active GUDANG-tipe row except HIL01/RSK01 (`backend/core/sales/stock.py:110`), and the seed registers a second gudang `GDG02` with `RAK02` and stock under it. The `gudang` FK and the "RAK must have a GUDANG parent" rule are still in the model. Also, the settings comment says migration 0004 creates the gudang row; on main 0004 is `penerimaan_edit_zero_delta` and no migration creates it: only the seed registers `GDG01`. These are drift to fix, not open questions.

## Shape

- id, nama, tipe, gudang FK self (RAK only), customer_lokasi FK (KONSINYASI), aktif. `backend/core/models/masters.py:175`
- Check: gudang set iff tipe RAK; `save()` requires the parent to be GUDANG. `backend/core/models/masters.py:204`, `backend/core/models/masters.py:219`
- Registration checks the same in bulk, and refuses to deactivate a RAK that still holds stock. `backend/core/registration/services.py:158`, `backend/core/registration/services.py:521`
- Warehouse roles for Pindah barang. `backend/core/gudang/service.py:83`

## Connected to

- **owns:** RAK children (via `gudang`)
- **owned-by:** none
- **joins:** [stock](../stock/stock.md), [stock-log](../stock/stock-log.md), [barang-pindah](../stock/barang-pindah.md), [reservasi](../stock/reservasi.md), [tugas-opname](../gudang/tugas-opname.md), [konsinyasi-penjualan](../outbound/konsinyasi-penjualan.md), [lokasi-customer](lokasi-customer.md)
- **looks-like-but-is-not:** [lokasi-customer](lokasi-customer.md)

## If you change this

- **Hits:** `SPECS['lokasi_stock']`; the special-id constants in `core/sales/stock.py`; `sellable_walk` and computer stock; `role_of` / `ALLOWED` in gudang service; `the_gudang()` in purchasing (`backend/core/purchasing/service.py:504`); opname eligibility (`backend/core/opname/service.py:126`); seed lokasi list and `test.sh --reset` ids
- **Does not hit:** [lokasi-customer](lokasi-customer.md) rows, except through KONSINYASI links

## Surfaces

| Surface | Role |
|---|---|
| admin UI Master → Stock lokasi | read / write |
| Gudang screens, stock check, receipts | read |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
