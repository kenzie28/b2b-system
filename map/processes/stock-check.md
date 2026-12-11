---
type: process
status: verified
verified: 2026-12-11 uncommitted (base c2eca45)
universe: live
description: Preview each line (SHIP / WAIT / REMOVE) -> post under lock -> WO with SR claims, or HOLD; may create POs for short lines
consumes: [../objects/outbound/outbound-orders.md, ../objects/outbound/online-order.md, ../objects/stock/stock.md, ../objects/inbound/purchase-order.md]
produces: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/inbound/purchase-order.md]
---

# Stock check to work order

Turns an order into a work order by claiming stock, or holds it, and can raise POs for what is short.

## Input → Movement → Output

The input is an order with no work order, plus optional promised qty per line and the computer stock the user saw. The plan gives each line SHIP, WAIT or REMOVE from computer stock, `min_qty` and `min_qty_ditunggu`. Posting re-runs the plan under barang locks; if stock changed since the preview it refuses (409). The output is a WO whose lines carry the promised qty, with one SR per lokasi slice along the reserve walk, or (HOLD) nothing but any POs created for short lines.

## Why this shape

The preview / post split with `expected_stock` stops a user confirming numbers that are already stale. Claims, not moves, so picking can happen later while other orders see the lower availability.

## Steps

1. Preview: `stock_check_preview` → `build_plan`. `backend/core/sales/views.py:129`, `backend/core/sales/reserve.py:54`
2. Line rule: `_line_result`. `backend/core/sales/reserve.py:38`
3. Post: `stock_check_post` → `post_stock_check` (locks, re-plan, stale check). `backend/core/sales/views.py:137`, `backend/core/sales/reserve.py:238`
4. POs for short lines: `_create_purchase_orders`. `backend/core/sales/reserve.py:182`
5. WO and SR slices along `sellable_walk`: `create_work_order` → `take_slices`. `backend/core/sales/reserve.py:208`, `backend/core/sales/stock.py:163`

## If you change this

- **Hits:** `OrderDetailPage.tsx` stock-check panel; order state; `sellable_walk` order (active rak in id order, then the lantai)
- **Does not hit:** `Stock.qty`; claims reduce availability only

## Surfaces

| Surface | Role |
|---|---|
| Order detail → Stock check | start it |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [reservasi](../objects/stock/reservasi.md), [stock](../objects/stock/stock.md)
- Source: [reserve.py](../../backend/core/sales/reserve.py)
