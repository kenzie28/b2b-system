---
type: process
status: verified
verified: 2026-12-12 PENDING
universe: live
description: After any post that raises computer stock (receipt, WO cancel, agreement or delivery-edit returns, Pindah barang, Rusak / Hilang kembali; Opname when built), allocate PENDING orders that are now covered, oldest first
consumes: [../objects/outbound/outbound-orders.md, ../objects/stock/stock.md]
produces: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/outbound/order-ditolak.md]
---

# Pending release

Allocates PENDING orders automatically when stock goes up. Not a screen: it runs inside other posts. Replaces the waiting retry.

## Input → Movement → Output

Before a post raises computer stock, it collects the PENDING orders (lines not allocated, not batal, no WO) with a line on those barang. After the increase, in the same transaction and under barang locks, each candidate, oldest `tanggal` (then id) first, reads computer stock again; if every line now meets `min_qty_diminta` and the customer, barang and (for KO) [KonsinyasiLokasi](../objects/masters/konsinyasi-lokasi.md) are active, it is allocated exactly as at CSV confirm (`allocate`): snapshot on every line, an [OrderDitolak](../objects/outbound/order-ditolak.md) for any short line, a WO with claims. Otherwise it stays PENDING. The post's response lists `work_orders_created`.

## Why this shape

**Owner, 2026-12-12 (`docs/design/order-ditolak.md`):** PENDING is all-or-nothing as WAITING was, and only an increase releases it. New orders are allocated at once even if an older PENDING order waits for the same barang (review point 3). Oldest first means the earliest order takes the stock first. A failed release (a `PostError` inside its savepoint, in purchasing, Pindah barang and kembali) leaves the post standing and the order PENDING. A customer, barang or konsinyasi lokasi retired while the order waits keeps it PENDING: that is what BLOCKED used to show (review point 6).

## Steps

1. `pending_candidates`. `backend/core/sales/reserve.py:170`
2. `release_pending` → `allocate` → `create_work_order`. `backend/core/sales/reserve.py:188`, `backend/core/sales/reserve.py:78`
3. Triggers: PB receive and PE increase (`backend/core/purchasing/service.py:484`); WO cancel (`backend/core/sales/fulfillment.py:211`); agreement Salah Kirim returns (`backend/core/sales/fulfillment.py:699`); Salah Kirim returns on a delivery edit after close (`backend/core/sales/fulfillment.py:942`); Pindah barang into the lantai or an active rak (`backend/core/gudang/service.py:186`); Rusak / Hilang kembali (`backend/core/gudang/writeoff.py:121`; no admin screen since 2026-12-12)
4. **Not wired yet:** an Opname count that finds stock (`qty_fisik > qty_komputer`). No opname count post exists; when it is built it must call `pending_candidates` before and `release_pending` after (owner, 2026-12-12). See [stock-opname](../objects/stock/stock-opname.md).

## If you change this

- **Hits:** every trigger above; the responses that report `work_orders_created`; `is_pending` and order state
- **Does not hit:** batal orders; allocated orders (their lines are set, they never come back)

## Surfaces

| Surface | Role |
|---|---|
| none directly | runs inside receive, WO cancel, agreement, delivery edit, Pindah barang, kembali |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [outbound-orders](../objects/outbound/outbound-orders.md), [order-ditolak](../objects/outbound/order-ditolak.md)
- Source: [reserve.py](../../backend/core/sales/reserve.py)
