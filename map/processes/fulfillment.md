---
type: process
status: verified
verified: 2026-12-11 de84361
universe: live
description: WO: cancel claims (BR) -> checkout to a packing area (RP, BR + opname for shortages) -> load to DLV01 -> agreement to OUT01 / konsinyasi (DE if qty differs) -> faktur CSV
consumes: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/stock/stock.md]
produces: [../objects/stock/reservasi.md, ../objects/stock/stock-log.md, ../objects/stock/stock-opname.md, ../objects/outbound/delivery-edit.md, ../objects/stock/stock.md]
---

# Fulfillment: cancel, checkout, load, agreement, faktur

Takes a work order from claimed stock to delivered stock. Each step has a preview and a post.

## Input → Movement → Output

**Cancel** writes BRs against open claims and lowers `qty_diminta`. **Checkout** takes the found qty per claim and a packing lokasi (DELIVERY, not DLV01/OUT01): one RP per claim, a StockLog claim lokasi → packing; missing units become a BR, a StockOpname and a direct stock set. **Load** logs every packed qty packing → `DLV01` under the WO id. **Agreement** takes `qty_diterima` per loaded line and logs `DLV01` → `OUT01` (or the customer's KONSINYASI lokasi for a KO), returns going back to sellable rows; if any qty differs a DE is written and used as the reference. **Faktur** is a CSV of accepted lines (not for KO).

## Why this shape

Each step's state is read from what it wrote (RP exists, a log to DLV01, a log from DLV01 or a DE), so the WO header stores no status and cannot drift. Stock shortages found at checkout correct the books immediately so the next stock check sees real numbers.

## Steps

1. WO page data: `work_order_detail`. `backend/core/sales/views.py:238`, `backend/core/sales/fulfillment.py:119`
2. Cancel: `post_cancel` (+ waiting retry). `backend/core/sales/views.py:248`, `backend/core/sales/fulfillment.py:186`
3. Checkout: `_checkout_plan`, `post_checkout`. `backend/core/sales/fulfillment.py:243`, `backend/core/sales/fulfillment.py:286`
4. Print picking list: `print_data`. `backend/core/sales/fulfillment.py:335`
5. Load: `post_load` (only in READY). `backend/core/sales/views.py:270`, `backend/core/sales/fulfillment.py:405`
6. Agreement: `_agreement_plan`, `_destination`, `_plan_moves`, `post_agreement`. `backend/core/sales/fulfillment.py:488`, `backend/core/sales/fulfillment.py:431`, `backend/core/sales/fulfillment.py:530`, `backend/core/sales/fulfillment.py:603`
7. Faktur: `faktur_csv`. `backend/core/sales/views.py:292`, `backend/core/sales/fulfillment.py:686`
8. State after each step: `work_order_state`. `backend/core/sales/state.py:43`

## If you change this

- **Hits:** `WorkOrderPage.tsx`, `PrintPage.tsx`; WO and order state on every list; special lokasi DLV01 / OUT01 / packing; Pindah barang's packed-waiting rule
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| Work order page | start each step |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [reservasi](../objects/stock/reservasi.md), [delivery-edit](../objects/outbound/delivery-edit.md), [stock-opname](../objects/stock/stock-opname.md)
- Spec: [penjualan-flow.md](../../docs/penjualan-flow.md)
- Source: [fulfillment.py](../../backend/core/sales/fulfillment.py)
