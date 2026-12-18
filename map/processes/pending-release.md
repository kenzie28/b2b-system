---
type: process
status: verified
verified: 2026-12-18 d91e529
universe: live
description: After any post that raises computer stock (receipt, cancelling a PENDING order that holds stock, agreement or delivery-edit returns, Pindah barang, Rusak / Hilang kembali, an Opname count that finds stock or reprocesses an order, a Retur count), allocate PENDING orders that are now covered, counting their own held stock, oldest first
consumes: [../objects/outbound/outbound-orders.md, ../objects/stock/stock.md]
produces: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/outbound/order-ditolak.md]
---

# Pending release

Allocates PENDING orders automatically when stock goes up. Not a screen: it runs inside other posts. Replaces the waiting retry.

## Input → Movement → Output

Before a post raises computer stock, it collects the PENDING orders (lines not allocated, not batal; holding stock by Reserve stock is allowed) with a line on those barang. After the increase, in the same transaction and under barang locks, each candidate, oldest `tanggal` (then id) first, reads its computer stock again: the free computer stock plus **its own** open held claims (`own_stock`); if every line now meets `min_qty_diminta` and the customer, barang and (for KO) [KonsinyasiLokasi](../objects/masters/konsinyasi-lokasi.md) are active, it is allocated exactly as at CSV confirm (`allocate`): snapshot on every line, an [OrderDitolak](../objects/outbound/order-ditolak.md) for any short line, a new WO with claims. An order an [opname](opname.md) count sent back to PENDING already has an OD: `allocate` modifies that one OD and gives no line more than it was given before (owner, 2026-12-17). An order that holds stock gets its WO only now: `create_work_order` claims only `qty_alokasi − held` and moves the held claims onto the WO lines (`qty_order = qty_alokasi`). Otherwise it stays PENDING. Each post's response lists the WOs it allocated: `released_work_orders` (PB receive, PE, PENDING order cancel), `work_orders` (Pindah barang, kembali) or `work_orders_created` (agreement, delivery edit, Retur count).

## Why this shape

**Owner, 2026-12-12 (`docs/design/order-ditolak.md`):** PENDING is all-or-nothing as WAITING was, and only an increase releases it. New orders are allocated at once even if an older PENDING order waits for the same barang (review point 3). Oldest first means the earliest order takes the stock first. A failed release (a `PostError` inside its savepoint, in purchasing, Pindah barang and kembali) leaves the post standing and the order PENDING. A customer, barang or konsinyasi lokasi retired while the order waits keeps it PENDING: that is what BLOCKED used to show (review point 6).

**Owner, 2026-12-12 (`docs/design/pending-reserve.md`):** stock another PENDING order holds ([pending-reserve](pending-reserve.md)) is not free, so older PENDING orders do not take it either; release still goes oldest first, over unheld stock. An order's own held qty counts for it, and since held ≤ `qty_diminta` and `qty_komputer` includes it, `qty_alokasi` is never below what it holds. The WO-cancel trigger is gone with the manual cancel; cancelling a PENDING order that holds stock replaces it.

## Steps

1. `pending_candidates`. `backend/core/sales/reserve.py:345`
2. `release_pending` → `own_stock` → `allocate` → `create_work_order` (always a new WO, held claims moved onto it). `backend/core/sales/reserve.py:361`, `backend/core/sales/reserve.py:327`, `backend/core/sales/reserve.py:266`
3. Triggers: PB receive and PE increase (`backend/core/purchasing/service.py:473`); cancelling a PENDING order that holds stock (`backend/core/sales/reserve.py:487`); agreement Salah Kirim returns (`backend/core/sales/fulfillment.py:525`); Salah Kirim returns on a delivery edit after close (`backend/core/sales/fulfillment.py:784`); the warehouse app's Retur count, for the barang counted back to the lantai (`backend/core/retur/counting.py:177`, [retur-customer](retur-customer.md)); Pindah barang into the lantai or an active rak (`backend/core/gudang/service.py:158`); Rusak / Hilang kembali (`backend/core/gudang/writeoff.py:121`; no admin screen since 2026-12-12)
4. Opname (owner, 2026-12-12, built 2026-12-17): a count that finds stock (a Barang Ketemu) collects candidates on that barang before and releases after; a shortfall that reprocesses orders collects the PENDING orders on each reprocessed order's barang before it changes, and releases them after (an order the count itself sent back is not one of them). `kirim`, `cover_opname_shortfall`. `backend/core/opname/counting.py:133`, `backend/core/sales/reserve.py:461`. See [opname](opname.md).

## If you change this

- **Hits:** every trigger above; the responses that report the allocated WOs; `is_pending` and order state; [pending-reserve](pending-reserve.md) (held claims)
- **Does not hit:** batal orders; allocated orders (their lines are set; only an opname reprocess sends one back to PENDING)

## Surfaces

| Surface | Role |
|---|---|
| none directly | runs inside receive, PENDING order cancel, agreement, delivery edit, Pindah barang, kembali, the opname count |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [outbound-orders](../objects/outbound/outbound-orders.md), [order-ditolak](../objects/outbound/order-ditolak.md)
- Source: [reserve.py](../../backend/core/sales/reserve.py)
