---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/models/outbound.py:23
description: SO / KO / TO: customer orders on OutboundOrder; created only from CSV and allocated (or PENDING) at once; never edited, only decided again after an opname shortfall; state is derived
---

# SalesOrder, KonsinyasiOrder, TransferOrder

Customer orders. Code: `SalesOrder` (SO), `KonsinyasiOrder` (KO), `TransferOrder` (TO), each with a `*Detail`. Sidebar: Penjualan → Sales Order / Konsinyasi Order / Transfer Order (and All Orders).

## Why this shape

The three share a header ([document-header](../documents/document-header.md) `OutboundOrder`) and differ only in line columns: SO lines carry msrp and diskon %, KO and TO only qty. One `OrderKind` table drives parsing, CSV columns and serialization for all four order types (OO included). **New orders come only from CSV** (since `de84361`).

**Decision (owner, 2026-12-12, `docs/design/order-ditolak.md`): every order is decided when it is created.** ENTERED and the manual stock check are gone. At CSV confirm an order is either **allocated** at once or **PENDING**:

- `min_qty_ditunggu` with some line's computer stock below `min_qty_diminta` → PENDING: lines stored with `qty_komputer` / `qty_alokasi` NULL, no OD, no WO, nothing claimed (until the admin reserves stock for it).
- Otherwise each line gets `qty_komputer` (computer stock now) and `qty_alokasi = min(qty_komputer, qty_diminta)`, or 0 when the line is rejected (stock 0, or below `min_qty_diminta`). Every shortfall goes to an [order-ditolak](order-ditolak.md); the allocated qty is claimed on a [work-order](work-order.md) in the same transaction.

**Decided again after an opname count (owner, 2026-12-17).** When an [opname](../../processes/opname.md) count leaves a rak below its open reservasi, the newest order holding them is decided again by the same rule, as if it had just come in: new `qty_komputer` / `qty_alokasi` (never above what it was given before: once refused, always refused), its one [order-ditolak](order-ditolak.md) modified, its WO revised; or PENDING again (lines back to NULL, WO deleted, OD kept). Applies to SO / KO / TO and [OO](online-order.md) alike.

Every CSV line stays an order detail, so the order keeps everything the customer asked for. An order is **never edited or deleted** by a person: a PENDING order can only be cancelled (`batal`, state BATAL, no OD); an allocated one has its WO, or is CLOSED when every line was rejected. Fields were renamed `qty` → `qty_diminta`, `min_qty` → `min_qty_diminta` (the CSV columns too). PENDING orders are released by [pending-release](../../processes/pending-release.md) when stock goes up. The PO-for-shortage plan is gone; PurchaseOrder is untouched.

**Reserve stock on a PENDING order (owner, 2026-12-12, `docs/design/pending-reserve.md`).** The admin can hold, per PENDING order, the computer stock that is free now (see [pending-reserve](../../processes/pending-reserve.md)). The order stays PENDING (shown "PENDING · sebagian direservasi" with the reserved qty per line): its lines keep `qty_komputer` / `qty_alokasi` NULL and no OD is written; the claims are held on the order and barang, and it has **no** [work order](work-order.md) until it is allocated (owner, 2026-12-13: the WO's number and date mark when the work started, for employee performance). When it is finally allocated, its own held claims count in `qty_komputer`. There is **no "allocate now"**: a PENDING order is never shipped with only what it holds; it is allocated by the normal rule, or the admin cancels it, which frees its claims (their open qty goes to `qty_dibatal`; no document) and releases other PENDING orders on those barang, in the same transaction.

State is never stored: BATAL (batal), PENDING (lines not allocated, no WO, may hold stock), CLOSED (allocated, no WO); allocated with a WO, the WO's state (PROSES_GUDANG, PROSES_CHECKER, READY, IN_DELIVERY, CLOSED).

## Shape

- Headers: `OutboundOrder` adds `batal` (default false; set only by cancelling a PENDING order). `backend/core/models/documents.py:157`
- Lines (`SalesOrderDetail`, `KonsinyasiOrderDetail`, `TransferOrderDetail`): unique per barang, `qty_diminta`, `min_qty_diminta`, `qty_komputer` / `qty_alokasi` NULL while PENDING. Constraints: both NULL or both set; `0 ≤ qty_alokasi ≤ qty_diminta`; `qty_alokasi ≤ qty_komputer`; `qty_alokasi = 0 or ≥ min_qty_diminta`. `backend/core/models/documents.py:176`, `backend/core/models/outbound.py:36`, `backend/core/models/outbound.py:71`, `backend/core/models/outbound.py:111`
- `OrderKind` / `KINDS` / `REQUIRED_HEADER`. `backend/core/sales/orders.py:39`, `backend/core/sales/orders.py:68`
- Allocation rule: `waits` (step 1), `line_allocation` (step 2), `allocate`, `place_order`. `backend/core/sales/reserve.py:64`, `backend/core/sales/reserve.py:71`, `backend/core/sales/reserve.py:266`, `backend/core/sales/reserve.py:315`
- Decided again after an opname shortfall: `reprocess`. `backend/core/sales/reserve.py:424`
- Cancel a PENDING order (held claims' open qty to `qty_dibatal`, then pending release). `backend/core/sales/reserve.py:487`, `backend/core/sales/views.py:124`
- PENDING = lines not allocated: `is_pending`, `pending_candidates`, `order_overview`. `backend/core/sales/reserve.py:337`, `backend/core/sales/reserve.py:345`, `backend/core/sales/reserve.py:604`
- Reserve stock: `preview_reserve`, `post_reserve`; API `orders/reserve/preview/`, `orders/reserve/`. `backend/core/sales/reserve.py:560`, `backend/core/sales/reserve.py:576`, `backend/core/sales/views.py:139`, `backend/core/sales/views.py:147`
- Jenis alamat: only once the order has a WO, and not after load. `backend/core/sales/orders.py:350`
- State of an order that is not allocated (or has no WO). `backend/core/sales/state.py:62`
- List API: comma-separated `type` and `state` filters; state filtered in Python. `backend/core/sales/views.py:67`
- Migration: rename, add fields, backfill from existing WOs (claimed qty; 0 for lines left off; no WO → NULL, so PENDING). `backend/core/migrations/0003_order_ditolak.py`

## Connected to

- **owns:** the `*Detail` lines
- **owned-by:** [lokasi-customer](../masters/lokasi-customer.md)
- **joins:** [reference-document](../documents/reference-document.md); [work-order](work-order.md); [order-ditolak](order-ditolak.md); [delivery-edit](delivery-edit.md)
- **looks-like-but-is-not:** [online-order](online-order.md) (no customer, never PENDING); [konsinyasi-penjualan](konsinyasi-penjualan.md) (a sales report, not an order)

## If you change this

- **Hits:** the retur that read these orders ([customer-retur](../retur/customer-retur.md): SR reads an SO's lines for the Nota Retur, TR pools a lokasi's TOs); `KINDS` line fields → CSV template and `ORDER_EXAMPLES` (`admin-frontend/src/sales/csvExamples.ts`); `parse_header` / `parse_line`; `reserve.py` allocation; order summary and state; faktur (`qty_diminta` prorates OO `diskon_nominal`); seed allocation cases
- **Does not hit:** `Stock.qty`. An order moves nothing; its WO claims and later posts move stock

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → All Orders and per-type pages | read; New X opens the CSV import; state filter PENDING … BATAL; on PENDING a checkbox per row, **Reserve Selected**, and a Reserved column (held / diminta) |
| Order detail | read; on PENDING: **Reserve Stock** and **Cancel**, per line computer stock now, reserved, still short; link to its WO and Order Ditolak; on a closed SO: its [Sales Retur](../retur/customer-retur.md) links and **Create Retur** (`retur`, `can_retur`, `backend/core/sales/views.py:105`) |

## See

- Design: `docs/design/order-ditolak.md`, `docs/design/pending-reserve.md`
- Source: [orders.py](../../../backend/core/sales/orders.py), [reserve.py](../../../backend/core/sales/reserve.py)
