---
type: process
status: verified
verified: 2026-12-12 PENDING
universe: live
description: Admin ticks PENDING orders -> Reserve: each, oldest first, holds min(qty_diminta - held, free computer stock) per line as SRs on a DITAHAN WO; the order stays PENDING until allocated or cancelled
consumes: [../objects/outbound/outbound-orders.md, ../objects/stock/stock.md]
produces: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md]
---

# Pending reserve

Holds the stock that is free now for chosen PENDING orders, so newer orders cannot take it while they wait.

## Input → Movement → Output

The admin picks PENDING customer orders (order list on the Pending filter: tick rows, **Reserve Selected**; or **Reserve Stock** on one order's page), sees a preview per order and line (qty diminta, already reserved, computer stock now, will reserve) and posts. In one transaction under the barang locks of every selected order, oldest `tanggal` (then id) first, computer stock is read again for each order and each line claims `min(qty_diminta − already held, computer stock)` with `take_slices` (rak first, then the lantai). The claims are SRs on the order's [work order](../objects/outbound/work-order.md), created on the first press and DITAHAN while the order is PENDING; the order stays PENDING, its lines keep `qty_komputer` / `qty_alokasi` NULL and no OD is written.

## Why this shape

**Owner, 2026-12-12 (`docs/design/pending-reserve.md`).** Before this a PENDING order claimed nothing, so any newer CSV order could allocate the same stock first and the PENDING order could wait a long time. The admin decides which orders to hold; there is no automatic hold. The min qty is not applied: this is a hold, not an allocation. A press can be repeated; each tops up toward `qty_diminta`, and one that finds nothing new writes nothing.

Held stock uses the ordinary SR, so every reader of `computer_stock` (new orders, [pending release](pending-release.md), Pindah barang) already treats it as gone; older PENDING orders do not take it either. SR needs a work-order line, hence the early WO in the derived state DITAHAN, where checkout, print, load and agreement refuse it.

What ends a hold: **allocation** by the normal rule when every line is covered (the order's own held qty counts in `qty_komputer`; `allocate` reuses the DITAHAN WO and claims only the rest), or **cancelling the order**, which writes one RB for every open claim and releases other PENDING orders on those barang in the same transaction. There is **no "allocate now"** with only what is held, and **no manual reservasi batal** (owner, 2026-12-12).

## Steps

1. Load and check the selection (PENDING customer orders only, oldest first): `_load_pending_orders`. `backend/core/sales/reserve.py:348`
2. Per line, what a press reserves: `_reserve_rows`; preview (writes nothing, later orders see earlier ones' takes): `preview_reserve`. `backend/core/sales/reserve.py:370`, `backend/core/sales/reserve.py:387`
3. Post: `post_reserve` → `_claim_into` → `_claim` (a top-up on a lokasi the line already claims raises that SR). `backend/core/sales/reserve.py:403`, `backend/core/sales/reserve.py:118`, `backend/core/sales/reserve.py:99`
4. What an order holds: `held_by_barang`. `backend/core/sales/reserve.py:86`
5. WO state DITAHAN / BATAL from the order: `order_not_allocated`. `backend/core/sales/state.py:40`
6. At allocation: `own_stock`, `allocate` reusing the WO, `check_work_order`. `backend/core/sales/reserve.py:235`, `backend/core/sales/reserve.py:160`, `backend/core/sales/reserve.py:150`
7. Cancel frees the hold: `cancel_order`. `backend/core/sales/reserve.py:304`
8. API: `orders/reserve/preview/`, `orders/reserve/`. `backend/core/sales/views.py:145`, `backend/core/sales/views.py:153`
9. Screens: `admin-frontend/src/sales/ReserveModal.tsx`, `OrderListPage.tsx`, `OrderDetailPage.tsx`, `WorkOrderPage.tsx` (DITAHAN banner)
10. Tests: `PendingReserveTests`, `test_reserve_api` in `backend/core/test_sales.py`; seed has one SO holding stock (`seed-test.py`, `penjualan`)

## If you change this

- **Hits:** computer stock for every order (held claims are subtracted); [pending release](pending-release.md) (`own_stock`); WO state on every list; the PENDING order cancel; `seed-test.py`
- **Does not hit:** `Stock.qty` (a claim moves nothing); allocated orders

## Surfaces

| Surface | Role |
|---|---|
| Penjualan order list, Pending filter (checkboxes, Reserve Selected, Reserved column) | start, several orders |
| PENDING order page (Reserve Stock, Cancel) | start, one order |
| Work order page | read (DITAHAN, every action off) |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [reservasi](../objects/stock/reservasi.md), [outbound-orders](../objects/outbound/outbound-orders.md)
- Design: `docs/design/pending-reserve.md`
- Source: [reserve.py](../../backend/core/sales/reserve.py)
