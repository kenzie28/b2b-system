---
type: process
status: verified
verified: 2026-12-18 d91e529
universe: live
description: WO after the warehouse app's picker and checker: print the Surat Jalan -> load the checked qty to DLV01 -> agreement to OUT01, plus KonsinyasiStock for a KO (DE if qty differs) -> faktur CSV
consumes: [../objects/outbound/work-order.md, ../objects/outbound/surat-jalan.md, ../objects/stock/stock.md]
produces: [../objects/stock/stock-log.md, ../objects/outbound/delivery-edit.md, ../objects/stock/stock.md]
---

# Fulfillment: print, load, agreement, faktur

Takes a checked work order from the checker area to delivered stock. Each step has a preview and a post.

## Input → Movement → Output

Picking and checking happen on the warehouse app: the [picker](picker.md) moves the reservasi to a checker area (PACKING) and the [checker](checker.md) counts it blind, which sets the final `qty_ketemu` and makes the [Surat Jalan](../objects/outbound/surat-jalan.md). Then on the admin work order page: **Print** the Surat Jalan. **Load** logs every checked qty (`qty_ketemu`) checker area → `DLV01` under the WO id. **Agreement** takes `qty_diterima` per loaded line and logs `DLV01` → `OUT01`; for a KO the same qty also goes into the KonsinyasiStock of the customer's [KonsinyasiLokasi](../objects/masters/konsinyasi-lokasi.md) (owner, 2026-12-12). Short units go back to the lantai (`settings.GUDANG_ID`) for Salah Kirim, or off the truck into a [Barang Rusak](../objects/stock/barang-rusak-hilang.md) (BR, sumber the DE) for Barang Rusak (owner, 2026-12-11); if any qty differs a DE is written and used as the reference. **Faktur** is a CSV of accepted lines (not for KO). **Delivery edit after close**: on a closed, delivered order the admin enters the qty the customer has now; returns go to the lantai (Salah Kirim) or become a [Barang Rusak](../objects/stock/barang-rusak-hilang.md) (BR, sumber the DE) for Barang Rusak, increases come from sellable stock; any number of times. On a KO, returns must still be in KonsinyasiStock, and every change moves it too. A DE after close shares one cap with the [retur](retur-customer.md) (owner, 2026-12-18, option A): it may not go below what an SR / OR / TR holds (each preview row's `qty_minimal`, **Min** on the card), and on a KO it may take back only KonsinyasiStock no uncounted KR waits for.

## Why this shape

Each step's state is read from what it wrote (the picker's `selesai`, the checker's `checker_selesai`, a log to DLV01, a log from DLV01 or a DE), so the WO header stores no status and cannot drift.

**No admin checkout (owner, 2026-12-17: "Remove it").** Only the picker who accepted a work order can finish its picking, and only a checker can set its final qty; the admin page shows their progress (picker, checker, times, area, Qty Picker / Qty Checker, reservasi) and prints. The checkout preview / post, its URLs, CSV grid and card are removed.

**The Surat Jalan is a document the checker makes; the admin prints it (owner, 2026-12-17).** Print reads its lines, so print and load always agree with the checker's count.

**No manual cancel (owner, 2026-12-12, `docs/design/pending-reserve.md`).** The admin cannot cancel a reservasi. `qty_dibatal` is filled only by the picker (what was not found) or by cancelling a PENDING order that holds stock. A WO line's `qty_order` never changes after allocation. The agreement's penalty list names, per short line, the picker, the checker and the user of the latest opname.

## Steps

1. WO page data: `work_order_detail`. `backend/core/sales/fulfillment.py:133`
2. (warehouse app) [picker](picker.md), then [checker](checker.md).
3. Print the Surat Jalan: `print_data`, `_can_print`. `backend/core/sales/views.py:277`, `backend/core/sales/fulfillment.py:202`, `backend/core/sales/fulfillment.py:196`
4. Load: `_packed` (the checked qty), `preview_load`, `post_load` (only in READY). `backend/core/sales/fulfillment.py:247`, `backend/core/sales/fulfillment.py:252`, `backend/core/sales/fulfillment.py:268`, `backend/core/sales/views.py:282`
5. Agreement: `_agreement_plan`, `_destination`, `_plan_moves`, `post_agreement`. `backend/core/sales/fulfillment.py:377`, `backend/core/sales/fulfillment.py:294`, `backend/core/sales/fulfillment.py:419`, `backend/core/sales/fulfillment.py:506`, `backend/core/sales/views.py:289`, `backend/core/sales/views.py:295`; penalty users `_penalty_users` `backend/core/sales/fulfillment.py:340`
6. Delivery edit after close: `can_delivery_edit`, `_delivery_edit_plan` (retur floor, `delivery_edit_floor`), `preview_delivery_edit`, `post_delivery_edit`. `backend/core/sales/fulfillment.py:656`, `backend/core/sales/fulfillment.py:661`, `backend/core/retur/customer.py:194`, `backend/core/sales/fulfillment.py:752`, `backend/core/sales/fulfillment.py:771`, `backend/core/sales/views.py:304`, `backend/core/sales/views.py:310`
7. Faktur: `faktur_csv`. `backend/core/sales/views.py:319`, `backend/core/sales/fulfillment.py:572`
8. State after each step: `work_order_state`. `backend/core/sales/state.py:43`

## If you change this

- **Hits:** `WorkOrderPage.tsx` (progress, no checkout or cancel panel), `DeliveryEditCard.tsx`, `PrintPage.tsx`; the [retur](retur-customer.md) cap (`current_delivered`, `can_delivery_edit`, what reads as handed over); WO and order state on every list; special lokasi DLV01 / OUT01 / PACKING; Pindah barang's packed-waiting rule
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| Admin Work order page | print, load, agreement, delivery edit, faktur |
| Warehouse app | picker and checker (before this) |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [surat-jalan](../objects/outbound/surat-jalan.md), [reservasi](../objects/stock/reservasi.md), [delivery-edit](../objects/outbound/delivery-edit.md), [stock-opname](../objects/stock/stock-opname.md)
- Spec (removed, in git): `git show 07c6a30:docs/penjualan-flow.md`
- Source: [fulfillment.py](../../backend/core/sales/fulfillment.py)
