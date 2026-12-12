# Design: Reserve available stock on a PENDING order, and WO `qty_order`

Status: draft for the owner's review (2026-12-12). Nothing is built yet.

## Context

Today a PENDING order (an SO / KO / TO with `min_qty_ditunggu` where some line is below `min_qty_diminta`) claims nothing (`backend/core/sales/reserve.py:68`, [order-ditolak design](order-ditolak.md)). It waits until stock rises and every line is covered, and only then is allocated by [pending release](../../map/processes/pending-release.md). Meanwhile any newer order that arrives through CSV can allocate the same stock first, so the PENDING order can wait for a long time.

Owner request (2026-12-12):

- The admin goes through the PENDING orders and, per order, can **reserve all the stock that is available right now**. New orders can no longer take that stock.
- On the work order, the qty that was asked for initially is called **`qty_order`**, and it must equal the order line's `qty_alokasi`.
- The physical qty found at checkout stays as it is: `qty_ketemu` is unchanged (owner, 2026-12-12), and so is `qty_fisik` on StockOpname.

## Check: is WO `qty_diminta` equal to `qty_alokasi` today?

**At creation, yes. After a cancel, no.**

- `allocate` builds `promised[barang] = qty_alokasi` for lines with `qty_alokasi > 0` (`reserve.py:92`), and `create_work_order` writes `WorkOrderDetail.qty_diminta = qty` from it (`reserve.py:148`). Lines allocated 0 get no WO line.
- `post_cancel` then **lowers** `WorkOrderDetail.qty_diminta` by each RB (`fulfillment.py:219`). From then on it is the qty still asked of the gudang, not the original allocation. `is_closed_by_cancel` (`state.py:37`) and the order page's `qty_work_order` (`views.py:51`) read that lowered value.

So "the qty we asked for initially" is not stored on the WO once a cancel has happened. It can only be rebuilt as `qty_diminta + sum(RB written by cancel)`.

## Proposal 1: WO `qty_order`

`WorkOrderDetail`:

| Field         | Today                                 | Proposed                                                                 |
| ------------- | ------------------------------------- | ------------------------------------------------------------------------ |
| `qty_diminta` | starts at `qty_alokasi`, lowered by cancel | **renamed `qty_order`**, never changed after the order is allocated. Always equals the order line's `qty_alokasi` |
| (derived)     |                                       | `qty_batal` = sum of the line's cancel RBs (not stored)                  |
| (derived)     |                                       | `qty_diminta_sisa` = `qty_order − qty_batal`: what the gudang still has to pick. Replaces every read of the old lowered value |
| `qty_ketemu`  | found at checkout                     | **unchanged**                                                            |

Changes:

- `post_cancel` stops writing to the WO line. The RBs are the record (same idea as SR `qty_sisa`, which is never stored).
- `is_closed_by_cancel`, `_cancel_plan`, `_checkout_plan`, the order page (`qty_work_order`) and `WorkOrderPage.tsx` read `qty_diminta_sisa`.
- New check, enforced in `allocate` / `release_pending` and asserted in tests: once the order is allocated, every WO line has `qty_order == order line qty_alokasi`, and every order line with `qty_alokasi > 0` has a WO line.
- Migration: RenameField `qty_diminta` → `qty_order`, then backfill `qty_order = qty_order + sum(cancel RBs)` so existing rows hold the original. Cancel RBs are the RBs written before the claim's RP (the rule `missing_by_line` already uses, `state.py:68`).

## Proposal 2: Reserve stock on a PENDING order

### The action

On the PENDING list (Penjualan, filter PENDING) the admin ticks one or more orders and presses **Reserve selected** (owner, 2026-12-12). A PENDING order's own page has the same button for that one order. It shows a preview per order and line (qty diminta, already reserved, computer stock now, will reserve) and then posts.

With several orders selected, they are reserved **oldest first** (`tanggal`, then id), in one transaction, and computer stock is read again before each order, so an older selected order takes the stock before a newer one.

Post, in one transaction under the barang locks of every selected order, for each order:

1. For each line: `reserve = min(qty_diminta − already reserved, computer_stock)`. The minimum is **not** applied, because this is a hold, not an allocation.
2. Claim `reserve` with `take_slices` (same lokasi order as allocation: rak first, then the floor), writing SR rows on the order's **holding work order** (below).
3. The order **stays PENDING**. Its lines keep `qty_komputer` / `qty_alokasi` NULL, no OD is written.

The button can be pressed again later. Each press tops up toward `qty_diminta`; a press that finds nothing new writes nothing.

Because SR claims are already subtracted in `computer_stock` (`open_sisa_by_row`, `stock.py:101`), every new order, every other release and Pindah barang immediately see the held stock as gone. No new claim type is needed.

### Where the claims live: the WO is created early, as DITAHAN

SR needs a `work_order_detail`, so the first Reserve press creates the order's WO (`ReferenceDocument.buat('WO', ...)`) with one line per reserved barang. Until the order is allocated, the WO is in a new derived state **DITAHAN** ("Ditahan", held):

- WO state: DITAHAN when its order is still PENDING (some order line `qty_alokasi IS NULL`). Checkout, print, load and agreement refuse it with a 409. Cancel is allowed (it writes RBs and frees the stock, then runs pending release as today).
- Order state: still **PENDING**, shown as "PENDING · sebagian direservasi" with the reserved qty per line.
- `qty_order` on a DITAHAN WO line holds the qty reserved so far. It becomes final (`= qty_alokasi`) at allocation.

### When the order is finally allocated

Pending release and the CSV-confirm rule are unchanged, except that an order's **own** held claims count for it:

- `qty_komputer` for a line = computer stock now **+ the order's own open SR sisa on that barang**.
- Step 1 (wait or allocate) and step 2 (`qty_alokasi = min(qty_komputer, qty_diminta)`, OD for any shortfall) run as today on that number.
- `allocate` then reuses the holding WO instead of creating one: it sets `qty_order = qty_alokasi` on each line and claims only the difference (`qty_alokasi − held`) with new SRs. If a line ends up allocated below what it holds (only possible if the admin also changed things meanwhile), the excess is released with an RB. Lines allocated 0 that held stock release all of it with an RB, and their WO line is removed only if it has no SR left.
- The WO leaves DITAHAN and goes to PROSES_GUDANG.

### Code points that assume "PENDING = no WO"

These change to "PENDING = lines not allocated":

- `is_pending` (`reserve.py:160`): drop `work_order_for(order.pk) is None`.
- `pending_candidates` (`reserve.py:170`): drop `.exclude(dokumen__work_orders__isnull=False)`.
- `order_overview` (`reserve.py:235`): for a PENDING order with a WO, the state is PENDING, not the WO state.
- `cancel_order` (`reserve.py:222`): cancelling a PENDING order that holds claims writes an RB for every open SR, then runs `release_pending` for those barang, in the same transaction.
- `work_order_state` (`state.py:41`) gains DITAHAN; lists and filters gain it.
- SR's unique (line, lokasi): a top-up on a lokasi that already has an SR for that line raises the existing SR's qty instead of adding a row. Only allowed while the WO is DITAHAN and before any RP.

### Ordering and fairness

- The admin picks which PENDING orders to hold; there is no automatic hold.
- Held stock is not taken by older PENDING orders either. Pending release still goes oldest first, but only over unheld stock.

## UI

- Order list, PENDING filter: a checkbox per row, a **Reserve selected** button, and a "Reserved" column (sum held / sum diminta).
- PENDING order page: per line computer stock now (as today), reserved, still short; buttons **Reserve stock** and **Cancel**.
- Work order page: DITAHAN banner, picking actions disabled, cancel allowed. Columns `qty_order`, `batal`, `sisa`, `ketemu`.

## Open questions for the owner

1. **qty_order vs cancels.** This doc keeps `qty_order` fixed and derives what is left after cancels. The alternative is to rename only, and let cancel keep lowering it; then `qty_order` stops equalling `qty_alokasi` after a cancel. Recommended: fixed.
2. **Release with what is held.** Should the admin also be able to say "stop waiting, allocate now with what is reserved" (the rest becomes an OD)? Not in this design.

## Critical files

- `backend/core/models/documents.py` (`WorkOrderDetail`), a new migration
- `backend/core/sales/reserve.py` (`allocate`, `create_work_order`, `is_pending`, `pending_candidates`, `release_pending`, `cancel_order`, `order_overview`, new `reserve_pending` + preview)
- `backend/core/sales/state.py` (DITAHAN, `is_closed_by_cancel`), `fulfillment.py` (cancel, checkout guards), `views.py`, `urls.py`
- `admin-frontend/src/sales/{OrderDetailPage.tsx, OrderListPage.tsx, WorkOrderPage.tsx, api.ts}`
- Tests in `backend/core/test_sales.py`; `seed-test.py` with a PENDING order that holds stock
- Map, in the same change: `objects/outbound/work-order.md`, `objects/stock/reservasi.md`, `objects/outbound/outbound-orders.md`, `processes/pending-release.md`, `processes/fulfillment.md`, and a new `processes/pending-reserve.md`
