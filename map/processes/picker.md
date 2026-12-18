---
type: process
status: verified
verified: 2026-12-18 PENDING
universe: live
description: Warehouse app Picker: Terima Work Order takes the oldest untaken WO; Selesai moves found stock to a checker area (PACKING) and closes every reservasi (qty_dipakai / qty_dibatal, BH for missing); sets qty_dipick
consumes: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/stock/stock.md]
produces: [../objects/stock/reservasi.md, ../objects/stock/stock-log.md, ../objects/stock/stock-opname.md, ../objects/stock/barang-rusak-hilang.md, ../objects/outbound/work-order.md]
---

# Picker

A warehouse worker takes a work order on the phone app, walks its reservasi off the shelves and puts them on a checker area. Selesai closes every reservasi in one post.

## Input → Movement → Output

Only a worker with the Picker tick on the warehouse app list ([akses-gudang](../objects/platform/akses-gudang.md)), or the system admin, sees the Picker tile and passes its API (owner, 2026-12-18). **Terima Work Order** gives the worker the oldest work order nobody has taken (`picker`, `diterima`); a worker has at most one at a time. They mark each item taken or short (the found qty), choose a checker area (a lokasi of tipe PACKING), and press **Selesai**. Per reservasi the found qty moves claim lokasi → checker area (a StockLog referencing the WO) and is `qty_dipakai`; the rest is `qty_dibatal`, plus a StockOpname and a [Barang Hilang](../objects/stock/barang-rusak-hilang.md) (BH, sumber the WO; the StockOpname links it as `dokumen_selisih`) that take it off the lokasi; per WO line `qty_dipick` is what was found; the WO gets `selesai` and its `packing` (checker) area. Then a [checker](checker.md) counts it.

## Why this shape

**Only the picker who took a work order can finish it; the admin has no checkout (owner, 2026-12-17).** The person who walked the shelves is the one who knows what was there, so the post that closes reservasi belongs on the phone, not on the admin page. A reservasi is closed exactly when its stock reaches the checker area; that is why RP (Reservasi Packing) and RB (Reservasi Batal) no longer exist: the move is a StockLog under the WO's own id, and the reservasi row carries the qty.

**Terima is a guarded update.** Two workers pressing at once never get the same work order: the update only succeeds while `picker` is empty. A worker who already has one gets it back.

**Missing stock is written off at once**, on the lokasi it was reserved on, so the next allocation sees real numbers. If the checker later finds it on the area after all, the checker puts it back (see [checker](checker.md)).

**Progress lives on the phone** (localStorage per WO) until Selesai, so a reload or a dead battery does not lose a half-done pick; nothing is saved on the server until the one post.

## Steps

1. Waiting list and the worker's own WO: `_waiting`, `_active`, `current`. `backend/core/sales/picking.py:40`, `backend/core/sales/picking.py:30`, `backend/core/sales/picking.py:93`
2. Items in walk order (rak by id, then lantai): `_claims`, `_work_order_json`. `backend/core/sales/picking.py:52`, `backend/core/sales/picking.py:70`
3. Terima Work Order: `terima`. `backend/core/sales/picking.py:103`
4. Selesai: `selesai` (checks, reservasi close, log, opname + BH, `qty_dipick`, `selesai` / `packing`). `backend/core/sales/picking.py:146`
5. API: `picker`, `picker_terima`, `picker_selesai` under `/api/warehouse/picker/`, each `warehouse_api(…, modul='picker')`. `backend/core/warehouse/views.py:53`, `backend/core/warehouse/views.py:59`, `backend/core/warehouse/views.py:68`
6. Screen: `warehouse-frontend/src/screens/Picker.tsx`

## If you change this

- **Hits:** WO state (`is_selesai`, PROSES_GUDANG → PROSES_CHECKER), `missing_by_line` before the check, Pindah barang's packed-waiting rule (`qty_dipick` on the area until checked), the admin WO page (progress only), `seed-test.py` (`take`, `checkout`), the [checker](checker.md) (reads `qty_dipick` and the area)
- **Does not hit:** allocation; held claims of PENDING orders (they have no WO line)

## Surfaces

| Surface | Role |
|---|---|
| Warehouse app → Picker | Terima Work Order, Selesai |
| Admin Work order page | read (picker, diterima, selesai, area, reservasi) |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [reservasi](../objects/stock/reservasi.md), [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md), [lokasi-stock](../objects/masters/lokasi-stock.md) (PACKING), [akses-gudang](../objects/platform/akses-gudang.md)
- Next: [checker](checker.md)
- Source: [picking.py](../../backend/core/sales/picking.py)
