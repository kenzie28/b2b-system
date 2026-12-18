---
type: process
status: verified
verified: 2026-12-18 PENDING
universe: live
description: Warehouse app Opname: a worker counts their Tugas Opname rak one barang at a time (scan, qty, three tries, never shown the qty); a final count writes StockOpname plus BH or BK; a count below the rak's reservasi decides the newest orders again
consumes: [../objects/gudang/tugas-opname.md, ../objects/stock/stock.md, ../objects/stock/reservasi.md, ../objects/masters/barang.md]
produces: [../objects/stock/stock-opname.md, ../objects/gudang/opname-percobaan.md, ../objects/stock/barang-rusak-hilang.md, ../objects/stock/barang-ketemu.md, ../objects/outbound/outbound-orders.md, ../objects/outbound/work-order.md, ../objects/outbound/order-ditolak.md, ../objects/inbound/saran-purchase-order.md, ../objects/stock/reservasi.md]
---

# Opname

A warehouse worker counts the rak they are responsible for this month, on the phone app. Each barang is counted blind, with three tries; the count that stands corrects the stock row.

## Input → Movement → Output

The worker opens Opname and sees this month's rak whose [Tugas Opname](../objects/gudang/tugas-opname.md) names their karyawan id, by rak code only, with how many barang are counted. In a rak, **Ambil barang berikutnya** gives the first barang (by id) with stock on the rak and no count yet for this Tugas: its name and code, never its qty. They scan its barcode (a wrong code costs nothing; a barang with no barcode is confirmed by a tap), type how many are there and press **Kirim**.

The server compares the qty with the rak's [stock](../objects/stock/stock.md) row at that moment, reserved units included. A match is **Tercatat**. A miss is **Tidak Sesuai**, with no qty and no hint of more or less, and the worker counts again; the third try is final and **Tercatat** either way. Every try is an [opname-percobaan](../objects/gudang/opname-percobaan.md). The final one writes a [StockOpname](../objects/stock/stock-opname.md) (`qty_komputer`, `qty_fisik`, `tugas`) and, when they differ, a [Barang Hilang](../objects/stock/barang-rusak-hilang.md) for the shortfall or a [Barang Ketemu](../objects/stock/barang-ketemu.md) for the surplus, linked as `dokumen_selisih`.

When a shortfall leaves the rak holding less than the open [reservasi](../objects/stock/reservasi.md) on it, the newest order holding one is decided again as if it had just come in, then the next newest, until the stock covers what is left. Then PENDING orders the count made room for are released ([pending-release](pending-release.md)).

## Why this shape

**Owner, 2026-12-17:**

- The assignment is the existing Tugas Opname (admin, per month), not a new model. Tugas Opname is rak only now (the lantai was dropped), and the warehouse app shows the rak code only. The Tugas is the gate: there is no Opname password on the phone, and the Picker / Checker ticks on [akses-gudang](../objects/platform/akses-gudang.md) (2026-12-18) do not apply here.
- Reservasi do not move stock, so reserved units are still on the rak: they are counted like any other. A barang with no stock on the rak is not shown.
- Three tries, the qty never shown, and only "Tercatat" at the end, so the count is honest. The tries are kept on the server so a reload gives no more; every try stays on record to judge how well people count.
- A find never changes an earlier Barang Hilang: both stay as history, reconciled later by summing them.
- Opname runs in the morning before the pickers start, so there is no guard against a pick in progress.
- A shortfall under the reservasi cancels them and reprocesses the order (PENDING or Order Ditolak, "as if that order just came in again"), the newest first. Only the part the stock cannot cover is affected (stock 10, reserved 5, counted 8: nothing changes).
- One Order Ditolak per order at most: a reprocess modifies it. Once refused, always refused: a line never gets more than it was given before, so an OD line only grows. When it grows, its PENDING saran is raised; if it has none, a new PENDING saran is added.
- The work order is revised to the new allocation; an order that turns PENDING loses its work order (deleted with its document; a later allocation makes a new one) and keeps its OD.

A PENDING order that held stock on the rak (Reserve stock) stays PENDING; it holds that barang again from the stock free now, up to what it held (decided while building, 2026-12-17).

## Steps

1. My rak: `opname` → `my_rak` (this month's Tugas for the signed-in karyawan id, active rak only). `backend/core/warehouse/views.py:108`, `backend/core/opname/counting.py:97`
2. A rak: `opname_rak` → `rak` → `rak_state` (counted / total, the next barang with no qty, tries left; a rak not yours is 404, because the app reads 403 as signed out). `backend/core/warehouse/views.py:114`, `backend/core/opname/counting.py:108`, `backend/core/opname/counting.py:79`
3. A try: `opname_kirim` → `kirim` under `lock_barang`: OpnamePercobaan; on a match or the third try, StockOpname plus `write_off` (BH) or `ketemu` (BK). `backend/core/warehouse/views.py:123`, `backend/core/opname/counting.py:133`, `backend/core/stock.py:266`, `backend/core/stock.py:291`
4. Found stock: `pending_candidates` before the BK, `release_pending` after, in a savepoint (`_release`). `backend/core/sales/reserve.py:345`, `backend/core/opname/counting.py:122`
5. Shortfall under the reservasi: `cover_opname_shortfall` → newest first → `reprocess`. An allocated order: its open claims are deleted (nothing is picked yet), then PENDING again (snapshot cleared, `delete_work_order`) or `allocate` again, which modifies the one OD (`_write_order_ditolak`, `grow`) and revises the WO (`revise_work_order`). A held PENDING order: `_rehold`. `backend/core/sales/reserve.py:461`, `backend/core/sales/reserve.py:424`, `backend/core/sales/reserve.py:171`, `backend/core/sales/reserve.py:266`, `backend/core/sales/reserve.py:229`, `backend/core/purchasing/saran.py:50`, `backend/core/sales/reserve.py:179`, `backend/core/sales/reserve.py:408`
6. Screen: rak list → rak → barang → scan (`ScanView`) → qty → result. `warehouse-frontend/src/screens/Opname.tsx`, `warehouse-frontend/src/api.ts`

## If you change this

- **Hits:** `allocate` (every allocation now reads the order's OD and its WO), pending release, the picker's work orders (a reprocess revises or deletes an unpicked WO), saran totals, `test_warehouse.OpnameCountTests`
- **Does not hit:** the admin Tugas Opname screen and its password; StockLog

## Surfaces

| Surface | Role |
|---|---|
| Warehouse app → Opname | start it |
| `/api/warehouse/opname/`, `…/<rak>/`, `…/<rak>/kirim/` | read / write |

Later, not built: an admin read-only "Hasil Opname" list.

## See

- Objects: [tugas-opname](../objects/gudang/tugas-opname.md), [stock-opname](../objects/stock/stock-opname.md), [opname-percobaan](../objects/gudang/opname-percobaan.md), [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md), [barang-ketemu](../objects/stock/barang-ketemu.md), [order-ditolak](../objects/outbound/order-ditolak.md), [work-order](../objects/outbound/work-order.md), [saran-purchase-order](../objects/inbound/saran-purchase-order.md), [akses-gudang](../objects/platform/akses-gudang.md)
- Source: [counting.py](../../backend/core/opname/counting.py), [reserve.py](../../backend/core/sales/reserve.py), [Opname.tsx](../../warehouse-frontend/src/screens/Opname.tsx)
