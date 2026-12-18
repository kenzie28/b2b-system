---
type: process
status: verified
verified: 2026-12-18 PENDING
universe: live
description: Warehouse app Checker: Check Work Order takes the oldest picked WO (never one the checker picked); blind scan-and-count; mismatches named without qty (Cari Barang / Barang Tidak Ketemu); the count becomes qty_ketemu and the Surat Jalan
consumes: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/stock/stock.md]
produces: [../objects/outbound/surat-jalan.md, ../objects/outbound/work-order.md, ../objects/stock/stock-log.md, ../objects/stock/stock-opname.md, ../objects/stock/barang-rusak-hilang.md, ../objects/stock/reservasi.md]
---

# Checker

A second warehouse worker counts what the picker put on the checker area, without seeing the work order's qty. The accepted count is the work order's final qty and its Surat Jalan.

## Input → Movement → Output

Only a worker with the Checker tick on the warehouse app list ([akses-gudang](../objects/platform/akses-gudang.md)), or the system admin, sees the Checker tile and passes its API (owner, 2026-12-18). **Check Work Order** gives the worker the oldest work order whose picking is done, that has something on the checker area, has no checker, and was not picked by them; the screen names the picker (karyawan name) and lists the barang, never a qty. The worker scans each barang's barcode with the phone camera (or types the code printed on the label; a barang without a barcode is counted by tapping it) and types how many. **Kirim** compares the count with `qty_order`: while a barang differs, nothing is written and the answer names those barang only; the worker chooses **Cari Barang** (count again, those barang flagged) or **Barang Tidak Ketemu** (send the count as it is). An accepted count sets `qty_ketemu` per line, makes the [Surat Jalan](../objects/outbound/surat-jalan.md) (lines = every counted qty > 0), and sets `checker_selesai`, in one transaction.

## Why this shape

**Blind count (owner, 2026-12-17).** The checker never sees the work order's qty, and the mismatch answer carries neither qty nor direction (more or less): with a direction a worker could find the qty by resubmitting instead of counting. A count above `qty_order` is never accepted; the answer then only says Barang Tidak Ketemu cannot be chosen.

**Cari Barang is a recount, not a post (owner, 2026-12-17).** Nothing is saved; the named barang are flagged on the phone until counted again.

**The count is the final qty (owner, 2026-12-17).** `qty_ketemu` = the checker's count; it is what the Surat Jalan says, what the load moves to DLV01, and what the agreement starts from. The picker's own count stays in `qty_dipick`. Per line with c counted and p picked:

- c < p: p − c went missing on the checker area: a StockOpname and a [Barang Hilang](../objects/stock/barang-rusak-hilang.md) (BH, sumber the WO; the StockOpname links it as `dokumen_selisih`) there;
- c > p (never above `qty_order`): units the picker wrote off turned up on the area: their Barang Hilang is put back (kembali) on the reservasi's lokasi and moved to the area, and the reservasi's `qty_dibatal` goes down and `qty_dipakai` up by the same qty.

**Not your own pick (decision 2026-12-17, not asked of the owner).** The count is a check on the picker, so a worker's own picks are left out of their Check Work Order queue. A one-person shift therefore cannot check its own work; lift the `exclude(picker=user)` in `_waiting` to allow it.

**The barcode is never shown.** Typing is a fallback for a label the camera cannot read (or a Bluetooth scanner); the code must come from the label, so a scan or a typed code still proves the barang is physically there. Barcodes are EAN-13 (valid check digit) or Code 128, as [Cetak Barcode](cetak-barcode.md) prints them.

**The camera needs HTTPS** (or localhost): browsers only open it on a secure page. The phone's own BarcodeDetector is used when it has one; otherwise ZXing (EAN-13 and Code 128 readers only) is downloaded the first time the camera opens.

## Steps

1. Queue and the worker's own check: `_waiting`, `_active`, `current`. `backend/core/sales/checking.py:60`, `backend/core/sales/checking.py:50`, `backend/core/sales/checking.py:110`
2. What the checker sees (no qty): `_work_order_json`, picker name `_picker_nama`. `backend/core/sales/checking.py:86`, `backend/core/sales/checking.py:72`
3. Check Work Order: `terima` (guarded update). `backend/core/sales/checking.py:119`
4. Kirim: `selesai` (mismatch answer, then per-line moves, `qty_ketemu`, Surat Jalan). `backend/core/sales/checking.py:207`; found again `_found_again` `backend/core/sales/checking.py:163`; lost on the area `_lost_on_area` `backend/core/sales/checking.py:192`
5. API: `checker`, `checker_terima`, `checker_selesai` under `/api/warehouse/checker/`, each `warehouse_api(…, modul='checker')`. `backend/core/warehouse/views.py:79`, `backend/core/warehouse/views.py:85`, `backend/core/warehouse/views.py:94`
6. Screens and camera: `warehouse-frontend/src/screens/Checker.tsx`, `warehouse-frontend/src/screens/ScanView.tsx`, `warehouse-frontend/src/scanner.ts`, `warehouse-frontend/src/zxing.ts`

## If you change this

- **Hits:** WO state (`is_dicek`: PROSES_CHECKER → READY / CLOSED), `missing_by_line` after the check (`qty_order − qty_ketemu`), [Surat Jalan](../objects/outbound/surat-jalan.md) and the admin print, load (`_packed` reads `qty_ketemu`), Pindah barang's packed-waiting rule, the agreement's penalty list (adds `checker`), `seed-test.py` (`check`)
- **Does not hit:** allocation; the picker's post

## Surfaces

| Surface | Role |
|---|---|
| Warehouse app → Checker | Check Work Order, scan and count, Kirim, Cari Barang / Barang Tidak Ketemu |
| Admin Work order page | read (checker, Qty Picker / Qty Checker, Surat Jalan); print |

## See

- Objects: [surat-jalan](../objects/outbound/surat-jalan.md), [work-order](../objects/outbound/work-order.md), [reservasi](../objects/stock/reservasi.md), [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md), [akses-gudang](../objects/platform/akses-gudang.md)
- Before: [picker](picker.md). After: [fulfillment](fulfillment.md) (print, load, agreement)
- Source: [checking.py](../../backend/core/sales/checking.py)
