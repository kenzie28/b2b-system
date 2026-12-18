---
type: process
status: verified
verified: 2026-12-17 d91e529
universe: live
description: Move stock between warehouse roles (lantai, rak, packing): one BP + one StockLog per line, all or nothing; Belum di rak and Stock per lokasi read the result
consumes: [../objects/stock/stock.md, ../objects/masters/lokasi-stock.md, ../objects/stock/reservasi.md]
produces: [../objects/stock/barang-pindah.md, ../objects/stock/stock-log.md, ../objects/stock/stock.md]
---

# Pindah barang

Moves stock inside the warehouse, most often from the lantai (the gudang floor) onto a rak. Marking stock rusak or hilang is not a move: see [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md).

## Input → Movement → Output

The input is lines of (barang, dari, ke, qty). Each end's warehouse role decides whether the move is allowed; qty may not exceed stock minus open claims, and stock on a checker area (PACKING) for a work order not yet loaded stays there (`qty_dipick` before the check, `qty_ketemu` after). Posting writes one BP and one StockLog per line in one transaction; a move into the lantai or a rak from outside runs [pending-release](pending-release.md). Allowed: lantai → rak; rak (also inactive) → rak or lantai; packing → rak or lantai. Belum di rak lists lantai qty by age (red after 24 hours); Stock per lokasi lists every warehouse row.

## Why this shape

Routing every move through `post_log` keeps the never-below-zero rule and the log in one place. Roles instead of `tipe` let an inactive rak still be emptied but never filled.

## Steps

1. Lokasi and roles: `lokasi` view → `warehouse_lokasi`. `backend/core/gudang/views.py:19`, `backend/core/gudang/service.py:67`
2. Available: `available` → `available_on`. `backend/core/gudang/views.py:58`, `backend/core/gudang/service.py:133`; what waits on a checker area for its load: `_packed_waiting`. `backend/core/gudang/service.py:265`
3. Post: `pindah` view → `pindah`. `backend/core/gudang/views.py:24`, `backend/core/gudang/service.py:144`
4. Belum di rak: `belum_di_rak`; sidebar badge from `ringkasan`. `backend/core/gudang/service.py:225`, `backend/core/gudang/views.py:13`
5. Stock per lokasi. `backend/core/gudang/service.py:290`

## If you change this

- **Hits:** `PindahPage.tsx`, `BelumDiRakPage.tsx`, `StockLokasiPage.tsx`; sidebar badge; `ALLOWED` and roles; `git show 07c6a30:docs/gudang-flow.md`
- **Does not hit:** purchase or sales documents (except the pending release)

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Pindah barang, Belum di rak, Stock per lokasi | start / read |

## See

- Objects: [barang-pindah](../objects/stock/barang-pindah.md), [stock](../objects/stock/stock.md)
- Spec (removed, in git): `git show 07c6a30:docs/gudang-flow.md`
- Source: [service.py](../../backend/core/gudang/service.py)
