---
type: process
status: verified
verified: 2026-12-16 6c318ac
universe: live
description: Admin ticks PENDING orders -> Reserve: each, oldest first, holds min(qty_diminta - held, free computer stock) per line as SRs on the order and barang, no WO; the order stays PENDING until allocated (WO made then) or cancelled
consumes: [../objects/outbound/outbound-orders.md, ../objects/stock/stock.md]
produces: [../objects/stock/reservasi.md]
---

# Pending reserve

Holds the stock that is free now for chosen PENDING orders, so newer orders cannot take it while they wait.

## Input → Movement → Output

The admin picks PENDING customer orders (order list on the Pending filter: tick rows, **Reserve Selected**; or **Reserve Stock** on one order's page), sees a preview per order and line (qty diminta, already reserved, computer stock now, will reserve) and posts. In one transaction under the barang locks of every selected order, oldest `tanggal` (then id) first, computer stock is read again for each order and each line claims `min(qty_diminta − already held, computer stock)` with `take_slices` (rak first, then the lantai). The claims are SRs held on the order and barang, with **no** [work order](../objects/outbound/work-order.md); the order stays PENDING, its lines keep `qty_komputer` / `qty_alokasi` NULL and no OD is written.

## Why this shape

**Owner, 2026-12-12 (`docs/design/pending-reserve.md`).** Before this a PENDING order claimed nothing, so any newer CSV order could allocate the same stock first and the PENDING order could wait a long time. The admin decides which orders to hold; there is no automatic hold. The min qty is not applied: this is a hold, not an allocation. A press can be repeated; each tops up toward `qty_diminta`, and one that finds nothing new writes nothing.

Held stock uses the ordinary SR, so every reader of `computer_stock` (new orders, [pending release](pending-release.md), Pindah barang) already treats it as gone; older PENDING orders do not take it either. **No work order before allocation (owner, 2026-12-13).** The WO's number and date must mark when the work really started, because they will be used to measure employee performance; a WO made days earlier by Reserve stock would skew both. So an SR carries its own `order` and `barang`, and its work-order line stays empty while the order is PENDING. The earlier design (2026-12-12) made the WO on the first press in a derived state DITAHAN; that state is gone, and migration `0007_reservasi_before_work_order` removed the DITAHAN WOs, keeping their claims on the order.

What ends a hold: **allocation** by the normal rule when every line is covered (the order's own held qty counts in `qty_komputer`; `create_work_order` makes the WO then, claims only the rest and moves the held SRs onto its lines), or **cancelling the order**, which writes one RB for every open claim and releases other PENDING orders on those barang in the same transaction. There is **no "allocate now"** with only what is held, and **no manual reservasi batal** (owner, 2026-12-12).

## Steps

1. Load and check the selection (PENDING customer orders only, oldest first): `_load_pending_orders`. `backend/core/sales/reserve.py:345`
2. Per line, what a press reserves: `_reserve_rows`; preview (writes nothing, later orders see earlier ones' takes): `preview_reserve`. `backend/core/sales/reserve.py:367`, `backend/core/sales/reserve.py:384`
3. Post: `post_reserve` → `_claim_for` → `_claim` (one SR per order, barang and lokasi; a top-up raises it). `backend/core/sales/reserve.py:400`, `backend/core/sales/reserve.py:125`, `backend/core/sales/reserve.py:101`
4. What an order holds: `held_claims`, `held_by_barang`. `backend/core/sales/reserve.py:88`, `backend/core/sales/reserve.py:93`
5. The SR's `order`, `barang` and nullable `work_order_detail`. `backend/core/models/documents.py:830`
6. At allocation: `own_stock`, `allocate` → `create_work_order` (new WO, held SRs moved onto its lines), `check_work_order`. `backend/core/sales/reserve.py:241`, `backend/core/sales/reserve.py:173`, `backend/core/sales/reserve.py:138`, `backend/core/sales/reserve.py:163`
7. Cancel frees the hold: `cancel_order`. `backend/core/sales/reserve.py:310`
8. API: `orders/reserve/preview/`, `orders/reserve/`. `backend/core/sales/views.py:145`, `backend/core/sales/views.py:153`
9. Screens: `admin-frontend/src/sales/ReserveModal.tsx`, `OrderListPage.tsx`, `OrderDetailPage.tsx`
10. Tests: `PendingReserveTests`, `test_reserve_api` in `backend/core/test_sales.py`; seed has one SO holding stock (`seed-test.py`, `penjualan`)

## If you change this

- **Hits:** computer stock for every order (held claims are subtracted); [pending release](pending-release.md) (`own_stock`); the work order's number and date (made only at allocation); the PENDING order cancel; `seed-test.py`
- **Does not hit:** `Stock.qty` (a claim moves nothing); allocated orders

## Surfaces

| Surface | Role |
|---|---|
| Penjualan order list, Pending filter (checkboxes, Reserve Selected, Reserved column) | start, several orders |
| PENDING order page (Reserve Stock, Cancel) | start, one order |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [reservasi](../objects/stock/reservasi.md), [outbound-orders](../objects/outbound/outbound-orders.md)
- Design: `docs/design/pending-reserve.md`
- Source: [reserve.py](../../backend/core/sales/reserve.py)
