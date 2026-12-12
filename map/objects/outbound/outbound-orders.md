---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-12 77c0065
entity: backend/core/models/documents.py:350
description: SO / KO / TO: customer orders on OutboundOrder; created only from CSV and allocated (or PENDING) at once; never edited; state is derived
---

# SalesOrder, KonsinyasiOrder, TransferOrder

Customer orders. Code: `SalesOrder` (SO), `KonsinyasiOrder` (KO), `TransferOrder` (TO), each with a `*Detail`. Sidebar: Penjualan → Sales Order / Konsinyasi Order / Transfer Order (and All Orders).

## Why this shape

The three share a header ([document-header](../documents/document-header.md) `OutboundOrder`) and differ only in line columns: SO lines carry msrp and diskon %, KO and TO only qty. One `OrderKind` table drives parsing, CSV columns and serialization for all four order types (OO included). **New orders come only from CSV** (since `de84361`).

**Decision (owner, 2026-12-12, `docs/design/order-ditolak.md`): every order is decided when it is created.** ENTERED and the manual stock check are gone. At CSV confirm an order is either **allocated** at once or **PENDING**:

- `min_qty_ditunggu` with some line's computer stock below `min_qty_diminta` → PENDING: lines stored with `qty_komputer` / `qty_alokasi` NULL, no OD, no WO, nothing claimed.
- Otherwise each line gets `qty_komputer` (computer stock now) and `qty_alokasi = min(qty_komputer, qty_diminta)`, or 0 when the line is rejected (stock 0, or below `min_qty_diminta`). Every shortfall goes to an [order-ditolak](order-ditolak.md); the allocated qty is claimed on a [work-order](work-order.md) in the same transaction.

Every CSV line stays an order detail, so the order keeps everything the customer asked for. An order is **never edited or deleted**: a PENDING order can only be cancelled (`batal`, state BATAL, no OD); an allocated one has its WO, or is CLOSED when every line was rejected. Fields were renamed `qty` → `qty_diminta`, `min_qty` → `min_qty_diminta` (the CSV columns too). PENDING orders are released by [pending-release](../../processes/pending-release.md) when stock goes up. The PO-for-shortage plan is gone; PurchaseOrder is untouched.

State is never stored: BATAL (batal), PENDING (lines not allocated), CLOSED (allocated, no WO); with a WO, the WO's state (PROSES_GUDANG, READY, IN_DELIVERY, CLOSED).

## Shape

- Headers: `OutboundOrder` adds `batal` (default false; set only by cancelling a PENDING order). `backend/core/models/documents.py:163`
- Lines: unique per barang, `qty_diminta`, `min_qty_diminta`, `qty_komputer` / `qty_alokasi` NULL while PENDING. Constraints: both NULL or both set; `0 ≤ qty_alokasi ≤ qty_diminta`; `qty_alokasi ≤ qty_komputer`; `qty_alokasi = 0 or ≥ min_qty_diminta`. `backend/core/models/documents.py:182`, `backend/core/models/documents.py:363`
- `OrderKind` / `KINDS` / `REQUIRED_HEADER`. `backend/core/sales/orders.py:39`, `backend/core/sales/orders.py:61`
- Allocation rule: `waits` (step 1), `line_allocation` (step 2), `allocate`, `place_order`. `backend/core/sales/reserve.py:47`, `backend/core/sales/reserve.py:54`, `backend/core/sales/reserve.py:78`, `backend/core/sales/reserve.py:125`
- Cancel a PENDING order. `backend/core/sales/reserve.py:222`, `backend/core/sales/views.py:125`
- Jenis alamat: only once the order has a WO, and not after load. `backend/core/sales/orders.py:391`
- Pre-WO state. `backend/core/sales/state.py:55`
- List API: comma-separated `type` and `state` filters; state filtered in Python. `backend/core/sales/views.py:68`
- Migration: rename, add fields, backfill from existing WOs (claimed qty; 0 for lines left off; no WO → NULL, so PENDING). `backend/core/migrations/0003_order_ditolak.py`

## Connected to

- **owns:** the `*Detail` lines
- **owned-by:** [lokasi-customer](../masters/lokasi-customer.md)
- **joins:** [reference-document](../documents/reference-document.md); [work-order](work-order.md); [order-ditolak](order-ditolak.md); [delivery-edit](delivery-edit.md)
- **looks-like-but-is-not:** [online-order](online-order.md) (no customer, never PENDING); [konsinyasi-penjualan](konsinyasi-penjualan.md) (a sales report, not an order)

## If you change this

- **Hits:** `KINDS` line fields → CSV template and `ORDER_EXAMPLES` (`admin-frontend/src/sales/csvExamples.ts`); `parse_header` / `parse_line`; `reserve.py` allocation; order summary and state; faktur (`qty_diminta` prorates OO `diskon_nominal`); seed allocation cases
- **Does not hit:** `Stock.qty`. An order moves nothing; its WO claims and later posts move stock

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → All Orders and per-type pages | read; New X opens the CSV import; state filter PENDING … BATAL |
| Order detail | read; Cancel on PENDING (live computer stock per line shown); link to its WO and Order Ditolak |

## See

- Design: `docs/design/order-ditolak.md`
- Source: [orders.py](../../../backend/core/sales/orders.py), [reserve.py](../../../backend/core/sales/reserve.py)
