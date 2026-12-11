---
type: process
status: verified
verified: 2026-12-11 dfe67cf + delivery edit after close
universe: live
description: WO: cancel claims (RB) -> checkout to a PACKING lokasi (RP; RB + opname + Barang Lost for shortages) -> load to DLV01 -> agreement to OUT01 / konsinyasi (DE if qty differs) -> faktur CSV
consumes: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/stock/stock.md]
produces: [../objects/stock/reservasi.md, ../objects/stock/stock-log.md, ../objects/stock/stock-opname.md, ../objects/outbound/delivery-edit.md, ../objects/stock/stock.md]
---

# Fulfillment: cancel, checkout, load, agreement, faktur

Takes a work order from claimed stock to delivered stock. Each step has a preview and a post.

## Input → Movement → Output

**Cancel** writes RBs against open claims and lowers `qty_diminta`. **Checkout** takes the found qty per claim and a packing lokasi (tipe PACKING): one RP per claim, a StockLog claim lokasi → packing; missing units become an RB, a StockOpname and a [Barang Lost](../objects/stock/barang-rusak-lost.md) (BL, sumber the WO) that lowers the stock row. **Load** logs every packed qty packing → `DLV01` under the WO id. **Agreement** takes `qty_diterima` per loaded line and logs `DLV01` → `OUT01` (or the customer's KONSINYASI lokasi for a KO), short units going back to the lantai (`settings.GUDANG_ID`) for Salah Kirim, or off the truck into a [Barang Rusak](../objects/stock/barang-rusak-lost.md) (BR, sumber the DE) for Barang Rusak (owner, 2026-12-11); if any qty differs a DE is written and used as the reference. **Faktur** is a CSV of accepted lines (not for KO). **Delivery edit after close**: on a closed, delivered order the admin enters the qty the customer has now; returns go to the lantai (Salah Kirim) or become a [Barang Rusak](../objects/stock/barang-rusak-lost.md) (BR, sumber the DE) for Barang Rusak, increases come from sellable stock; any number of times.

## Why this shape

Each step's state is read from what it wrote (RP exists, a log to DLV01, a log from DLV01 or a DE), so the WO header stores no status and cannot drift. Stock shortages found at checkout correct the books immediately so the next stock check sees real numbers.

## Steps

1. WO page data: `work_order_detail`. `backend/core/sales/views.py:239`, `backend/core/sales/fulfillment.py:125`
2. Cancel: `post_cancel` (+ waiting retry). `backend/core/sales/views.py:249`, `backend/core/sales/fulfillment.py:200`
3. Checkout: `_checkout_plan`, `post_checkout`. `backend/core/sales/fulfillment.py:252`, `backend/core/sales/fulfillment.py:295`
4. Print picking list: `print_data`. `backend/core/sales/fulfillment.py:353`
5. Load: `post_load` (only in READY). `backend/core/sales/views.py:271`, `backend/core/sales/fulfillment.py:423`
6. Agreement: `_agreement_plan`, `_destination`, `_plan_moves`, `post_agreement`. `backend/core/sales/fulfillment.py:506`, `backend/core/sales/fulfillment.py:449`, `backend/core/sales/fulfillment.py:548`, `backend/core/sales/fulfillment.py:624`
7. Delivery edit after close: `preview_delivery_edit`, `post_delivery_edit`. `backend/core/sales/views.py:293`
8. Faktur: `faktur_csv`. `backend/core/sales/views.py:308`, `backend/core/sales/fulfillment.py:709`
9. State after each step: `work_order_state`. `backend/core/sales/state.py:43`

## If you change this

- **Hits:** `WorkOrderPage.tsx`, `DeliveryEditCard.tsx`, `PrintPage.tsx`; WO and order state on every list; special lokasi DLV01 / OUT01 / packing; Pindah barang's packed-waiting rule
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| Work order page | start each step |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [reservasi](../objects/stock/reservasi.md), [delivery-edit](../objects/outbound/delivery-edit.md), [stock-opname](../objects/stock/stock-opname.md)
- Spec (removed, in git): `git show 07c6a30:docs/penjualan-flow.md`
- Source: [fulfillment.py](../../backend/core/sales/fulfillment.py)
