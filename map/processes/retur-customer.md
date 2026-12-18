---
type: process
status: verified
verified: 2026-12-18 PENDING
universe: live
description: Admin enters an SR / OR / KR / TR against what the customer still has (shared cap with Delivery Edit and KP) -> the warehouse app's Retur counts it blind (Hitung Ulang / Terima Hitungan, never above the retur) -> counted units OUT01 -> lantai (KR also leaves KonsinyasiStock), pending release; Nota Retur CSV for SR / OR
consumes: [../objects/outbound/outbound-orders.md, ../objects/outbound/online-order.md, ../objects/outbound/work-order.md, ../objects/outbound/delivery-edit.md, ../objects/masters/konsinyasi-lokasi.md, ../objects/masters/lokasi-customer.md, ../objects/stock/stock.md]
produces: [../objects/retur/customer-retur.md, ../objects/stock/stock-log.md, ../objects/masters/konsinyasi-lokasi.md]
---

# Retur (customer)

Undamaged goods come back from a customer: the admin enters what is expected, a warehouse worker counts what actually arrived, and only the counted units return to sellable stock.

## Input → Movement → Output

On Penjualan → Retur → New Retur the admin picks the type and the sumber (an order for SR / OR, a lokasi for KR / TR). The form offers only sumber that still have something to return, and lists each barang with **Bisa Diretur** and its stock on OUT01. The admin types the qty (or fills it from a CSV: barang, qty), with alasan, tanggal and keterangan, then reviews and posts. Posting writes the retur (DIAJUKAN) and moves nothing. On the warehouse app, a worker with the Retur tick opens **Retur** and sees the waiting retur (who it comes from, the date and the number of barang, never a qty). They pick the one whose goods are in front of them (**Hitung retur ini**: SEDANG_DIHITUNG), then scan or tap each barang and type how many, and send it with **Kirim hitungan**. A count that matches, or one accepted with **Terima Hitungan**, sets `qty_diterima` on every line and moves each counted unit OUT01 → lantai under the retur. A KR also lowers the lokasi's KonsinyasiStock. The count then releases PENDING orders that the stock now covers (SELESAI). The admin downloads the Nota Retur CSV for an SR or OR.

## Why this shape

**Owner decisions, 2026-12-18:** undamaged goods only (no Barang Rusak); no "Retur Masuk" module, only **Retur** on the warehouse app with its own AksesGudang tick; the admin enters every retur (no customer tiket, not even for konsinyasi); Delivery Edit after close stays and shares one cap with the retur (option A). The shared cap is on [customer-retur](../objects/retur/customer-retur.md).

**Blind count, as at the [checker](checker.md).** The worker never sees `qty_diajukan`. When a barang differs, the answer names it with no qty and no direction, and the worker chooses **Hitung Ulang** (those barang are flagged on the phone and nothing is saved) or **Terima Hitungan** (send the count as it is). A count above the retur is never accepted: the screen says the extra units are set aside for the admin and counted to the retur only. Units that did not arrive move nothing, and they stay on OUT01 (the customer still has them).

**Entered first, counted later, never the other way round.** Entering claims the qty at once, so a Delivery Edit or KP made between entry and count cannot take the same units. That is why the count can never be refused for want of stock: OUT01 and KonsinyasiStock were reserved for it at entry.

**One retur per worker, one worker per retur.** Hitung Retur is a guarded update. A worker who is counting sees only their own retur; someone else's is a 409. Only the penghitung may finish it. The admin may cancel only before the count starts.

**What the count posts.** Counted units go OUT01 → `settings.GUDANG_ID` (lantai, Belum di rak), in one transaction with `qty_diterima` and `dihitung`, under `lock_barang`. For a KR, `post_konsinyasi(-qty)` runs under the same document. Then `release_pending`, as after any post that raises computer stock ([pending-release](pending-release.md)).

**Copied orders.** An order copied by the [transformer](transformer-sync.md) never posted stock (no OUT01), so it is not offered. A KR on konsinyasi stock that came only from Migrasi Stock is refused by the OUT01 check; a DE on such an order has the same limit.

## Steps

1. Sumber and caps: `sumber_options`, `sumber_detail`, `bisa_diretur`, `_handed_over` (as `is_handed_off`: a DLV01 log under the WO or any DE). `backend/core/retur/customer.py:270`, `backend/core/retur/customer.py:308`, `backend/core/retur/customer.py:175`, `backend/core/retur/customer.py:261`
2. Enter: `validate` (lock the sumber, then `lock_barang`, then the caps and OUT01), `preview`, `create`; cancel `cancel`. `backend/core/retur/customer.py:385`, `backend/core/retur/customer.py:422`, `backend/core/retur/customer.py:442`, `backend/core/retur/customer.py:475`
3. Admin API under `/api/retur/customer/`: list (type, state, q), preview, sumber, detail, cancel, nota. `backend/core/retur/views.py:26`, `backend/core/retur/urls.py`
4. Warehouse queue and Hitung Retur: `current`, `terima`. `backend/core/retur/counting.py:80`, `backend/core/retur/counting.py:94`
5. Kirim: `selesai` (selisih answer, posts, KonsinyasiStock, release). `backend/core/retur/counting.py:141`
6. Warehouse API under `/api/warehouse/retur/`, each `warehouse_api(…, modul='retur')`. `backend/core/warehouse/views.py:109`, `backend/core/warehouse/views.py:115`, `backend/core/warehouse/views.py:124`
7. Shared cap on the other side: DE floor `backend/core/sales/fulfillment.py:683`; KO availability for DE `backend/core/sales/fulfillment.py:718` and KP `backend/core/sales/konsinyasi.py:106`
8. Nota Retur: `nota_csv` (SR: msrp, diskon; OR: hrg_jual and its share of the order's diskon_nominal; tanggal = the count). `backend/core/retur/customer.py:577`
9. Screens: `admin-frontend/src/retur/ReturPages.tsx`, `warehouse-frontend/src/screens/Retur.tsx`; order detail links `backend/core/sales/views.py:105`

## If you change this

- **Hits:** [delivery-edit](../objects/outbound/delivery-edit.md) and [fulfillment](fulfillment.md) (the floor, KO availability), [konsinyasi-penjualan](konsinyasi-penjualan.md) (`konsinyasi_tersedia`), [pending-release](pending-release.md), [akses-gudang](../objects/platform/akses-gudang.md) and [system-controls](system-controls.md) (Retur tick), [seed-test-data](seed-test-data.md)
- **Does not hit:** allocation, reservasi, Order Ditolak, Saran Purchase Order

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Retur | enter, review, cancel, Nota Retur |
| Order detail (SO, OO) | Create Retur; Retur links |
| Warehouse app → Retur | Hitung retur ini, scan and count, Kirim hitungan, Hitung Ulang / Terima Hitungan |

## See

- Objects: [customer-retur](../objects/retur/customer-retur.md), [delivery-edit](../objects/outbound/delivery-edit.md), [konsinyasi-lokasi](../objects/masters/konsinyasi-lokasi.md), [stock-log](../objects/stock/stock-log.md)
- Before: [fulfillment](fulfillment.md) (the order reached the customer). Alongside: [retur-pembelian](retur-pembelian.md)
- Source: [customer.py](../../backend/core/retur/customer.py), [counting.py](../../backend/core/retur/counting.py)
