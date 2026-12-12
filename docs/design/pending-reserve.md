# Design: Reserve available stock on a PENDING order, and WO `qty_order`

Status: decided (2026-12-12); every open question answered by the owner. Built 2026-12-12: see [pending-reserve](../../map/processes/pending-reserve.md).

## Context

Today a PENDING order (an SO / KO / TO with `min_qty_ditunggu` where some line is below `min_qty_diminta`) claims nothing (`backend/core/sales/reserve.py:68`, [order-ditolak design](order-ditolak.md)). It waits until stock rises and every line is covered, and only then is allocated by [pending release](../../map/processes/pending-release.md). Meanwhile any newer order that arrives through CSV can allocate the same stock first, so the PENDING order can wait for a long time.

Owner request (2026-12-12):

- The admin goes through the PENDING orders and, per order, can **reserve all the stock that is available right now**. New orders can no longer take that stock.
- On the work order, the qty that was asked for initially is called **`qty_order`**, and it must equal the order line's `qty_alokasi`.
- The physical qty found at checkout stays as it is: `qty_ketemu` is unchanged (owner, 2026-12-12), and so is `qty_fisik` on StockOpname.

## Owner decision: no manual reservasi batal (2026-12-12)

The admin **cannot cancel a reservasi**. A ReservasiBatal (RB) is only ever written by the system, the same way an OrderDitolak is only written by the allocation. Two posts write one: checkout, for the selisih between what was claimed and what the picker found; and cancelling a PENDING order that holds stock, for every open claim (owner, 2026-12-12).

**This differs from the code today.** The work order page has a manual cancel (`preview_cancel` / `post_cancel`, `backend/core/sales/fulfillment.py:196`, `:202`; URL and the cancel panel in `WorkOrderPage.tsx`) and the map describes it ([fulfillment](../../map/processes/fulfillment.md) step 2, [reservasi](../../map/objects/stock/reservasi.md)). This change removes it:

- `_cancel_plan`, `preview_cancel`, `post_cancel`, their views and URLs, `can_cancel`, and the cancel panel in `WorkOrderPage.tsx`.
- `is_closed_by_cancel` (`state.py:37`): a WO can no longer close by cancelling every line. CLOSED comes only from checkout-found-nothing, the agreement or a DE.
- The WO cancel trigger in [pending release](../../map/processes/pending-release.md) is replaced by the PENDING-order cancel (below).
- Existing manual RBs (test data only; no deployment yet) are left as they are; `./seed-test.py` stops making them.

## Check: is WO `qty_diminta` equal to `qty_alokasi`?

Today: **at creation, yes; after a manual cancel, no.** `allocate` builds `promised[barang] = qty_alokasi` (`reserve.py:92`) and `create_work_order` writes it as `qty_diminta` (`reserve.py:148`); lines allocated 0 get no WO line. Only `post_cancel` (`fulfillment.py:219`) ever lowers it. Checkout shortages do not touch it; they show as a lower `qty_ketemu`.

With manual cancel removed, nothing changes the WO line after allocation, so it **always** equals `qty_alokasi`.

## Proposal 1: WO `qty_order`

`WorkOrderDetail`:

| Field         | Today                                      | Proposed                                                                 |
| ------------- | ------------------------------------------ | ------------------------------------------------------------------------ |
| `qty_diminta` | starts at `qty_alokasi`, lowered by cancel | **renamed `qty_order`**. Written once at allocation, never changed. Always equals the order line's `qty_alokasi` |
| `qty_ketemu`  | found at checkout                          | **unchanged** (owner, 2026-12-12)                                        |

- New check, enforced in `allocate` / `release_pending` and asserted in tests: once the order is allocated, every WO line has `qty_order == order line qty_alokasi`, and every order line with `qty_alokasi > 0` has a WO line.
- Readers of the old field (`_checkout_plan`, `views.py:51` `qty_work_order`, `WorkOrderPage.tsx`, `PrintPage.tsx`) read `qty_order`.
- Migration: RenameField `qty_diminta` → `qty_order`, then set `qty_order = qty_alokasi` of the order line, which undoes any earlier manual cancel in test data.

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

- WO state: BATAL when its order is batal. DITAHAN when its order is still PENDING (some order line `qty_alokasi IS NULL`). Checkout, print, load and agreement refuse it with a 409.
- Order state: still **PENDING**, shown as "PENDING · sebagian direservasi" with the reserved qty per line.
- `qty_order` on a DITAHAN WO line holds the qty reserved so far. It becomes final (`= qty_alokasi`) at allocation.

### When the order is finally allocated

Pending release and the CSV-confirm rule are unchanged, except that an order's **own** held claims count for it:

- `qty_komputer` for a line = computer stock now **+ the order's own open SR sisa on that barang**.
- Step 1 (wait or allocate) and step 2 (`qty_alokasi = min(qty_komputer, qty_diminta)`, OD for any shortfall) run as today on that number.
- `allocate` then reuses the holding WO instead of creating one: it sets `qty_order = qty_alokasi` on each line and claims only the difference (`qty_alokasi − held`) with new SRs. A line can never be allocated below what it holds: `qty_komputer` includes the held qty, and held ≤ `qty_diminta`, so `qty_alokasi` ≥ held.
- The WO leaves DITAHAN and goes to PROSES_GUDANG.

### Code points that assume "PENDING = no WO"

These change to "PENDING = lines not allocated":

- `is_pending` (`reserve.py:160`): drop `work_order_for(order.pk) is None`.
- `pending_candidates` (`reserve.py:170`): drop `.exclude(dokumen__work_orders__isnull=False)`.
- `order_overview` (`reserve.py:235`): for a PENDING order with a WO, the state is PENDING, not the WO state.
- `cancel_order` (`reserve.py:222`): cancelling a PENDING order that holds stock writes, automatically, one RB for the full open `qty_sisa` of every SR on its DITAHAN WO, then runs `pending_candidates` / `release_pending` for those barang, all in the same transaction (owner, 2026-12-12). The WO stays as the record, with every claim at sisa 0; its state is BATAL like the order.
- `missing_by_line` (`state.py:68`): an RB on a claim with no RP is an order-cancel RB, not a checkout shortage.
- `work_order_state` (`state.py:41`) gains DITAHAN; lists and filters gain it.
- SR's unique (line, lokasi): a top-up on a lokasi that already has an SR for that line raises the existing SR's qty instead of adding a row. Only allowed while the WO is DITAHAN and before any RP.

### Ordering and fairness

- The admin picks which PENDING orders to hold; there is no automatic hold.
- Held stock is not taken by older PENDING orders either. Pending release still goes oldest first, but only over unheld stock.

## UI

- Order list, PENDING filter: a checkbox per row, a **Reserve selected** button, and a "Reserved" column (sum held / sum diminta).
- PENDING order page: per line computer stock now (as today), reserved, still short; buttons **Reserve stock** and **Cancel**.
- Work order page: DITAHAN banner, every action disabled. Columns `qty_order`, `ketemu`.

## No "allocate now" (owner, 2026-12-12)

A PENDING order that holds stock is never shipped with only what it holds. It is allocated by the normal rule when every line is covered, or the admin cancels it (which frees its claims, above) and makes a new order, which goes through CSV intake and the allocation as usual.

## Critical files

- `backend/core/models/documents.py` (`WorkOrderDetail`), a new migration
- `backend/core/sales/reserve.py` (`allocate`, `create_work_order`, `is_pending`, `pending_candidates`, `release_pending`, `cancel_order`, `order_overview`, new `reserve_pending` + preview)
- `backend/core/sales/state.py` (DITAHAN; remove `is_closed_by_cancel`), `fulfillment.py` (remove cancel; checkout guards), `views.py`, `urls.py`
- `admin-frontend/src/sales/{OrderDetailPage.tsx, OrderListPage.tsx, WorkOrderPage.tsx, PrintPage.tsx, api.ts}`
- Tests in `backend/core/test_sales.py`; `seed-test.py` with a PENDING order that holds stock
- Map, in the same change: `objects/outbound/work-order.md`, `objects/stock/reservasi.md`, `objects/outbound/outbound-orders.md`, `processes/pending-release.md`, `processes/fulfillment.md`, and a new `processes/pending-reserve.md`
