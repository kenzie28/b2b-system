---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/documents.py:314
description: SO / KO / TO: customer orders on OutboundOrder; created only from CSV; state is derived
---

# SalesOrder, KonsinyasiOrder, TransferOrder

Customer orders. Code: `SalesOrder` (SO), `KonsinyasiOrder` (KO), `TransferOrder` (TO), each with a `*Detail`. Sidebar: Penjualan → Sales Order / Konsinyasi Order / Transfer Order (and All Orders).

## Why this shape

The three share a header ([document-header](../documents/document-header.md) `OutboundOrder`) and differ only in line columns: SO lines carry msrp and diskon %, KO and TO only qty and min_qty. One `OrderKind` table drives parsing, CSV columns and serialization for all four order types (OO included). **New orders come only from CSV** (since `de84361`); `POST /api/sales/orders/` is gone, but an order with no work order can still be edited or deleted. State is never stored: ENTERED / WAITING / BLOCKED before a [work-order](work-order.md), then the WO's state. `min_qty_ditunggu` decides whether a short line waits (WAITING) or is dropped at the stock check.

## Shape

- Headers and lines (unique per barang, qty ≥ 0, min_qty ≥ 0). `backend/core/models/documents.py:314`, `backend/core/models/documents.py:346`, `backend/core/models/documents.py:383`
- `OrderKind` / `KINDS` / `REQUIRED_HEADER`. `backend/core/sales/orders.py:35`, `backend/core/sales/orders.py:57`
- CSV: one order per `grup`; header columns must match inside a grup. `backend/core/sales/csv_import.py:86`, `backend/core/sales/csv_import.py:150`
- Edit / delete only without a work order. `backend/core/sales/orders.py:378`, `backend/core/sales/orders.py:398`
- Pre-WO state. `backend/core/sales/state.py:74`
- List API: comma-separated `type` and `state` filters; state filtered in Python. `backend/core/sales/views.py:62`

## Connected to

- **owns:** the `*Detail` lines
- **owned-by:** [lokasi-customer](../masters/lokasi-customer.md)
- **joins:** [reference-document](../documents/reference-document.md); [work-order](work-order.md); [delivery-edit](delivery-edit.md); [purchase-order](../inbound/purchase-order.md) (open lines → WAITING)
- **looks-like-but-is-not:** [online-order](online-order.md) (no customer); [konsinyasi-penjualan](konsinyasi-penjualan.md) (a sales report, not an order)

## If you change this

- **Hits:** `KINDS` line fields → CSV template, `GRID_SPECS`, `LINE_FIELDS` and `ORDER_EXAMPLES` in the frontend (`admin-frontend/src/sales/api.ts`, `admin-frontend/src/sales/csvExamples.ts`); `parse_header` / `parse_line`; order summary and state; faktur columns
- **Does not hit:** stock. An order moves nothing until the stock check makes a WO and claims

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → All Orders and per-type pages | read; New X opens the CSV import |
| Order detail / edit | read / edit before WO |

## See

- Source: [orders.py](../../../backend/core/sales/orders.py)
