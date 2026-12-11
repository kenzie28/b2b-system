---
type: process
status: verified
verified: 2026-12-11 de84361
universe: live
description: New SO/KO/TO/OO only from CSV: upload -> stored -> preview grouped by grup -> confirm inserts every order or none
consumes: [../objects/platform/pending-master-file.md, ../objects/masters/lokasi-customer.md, ../objects/masters/online-store.md, ../objects/masters/barang.md]
produces: [../objects/outbound/outbound-orders.md, ../objects/outbound/online-order.md, ../objects/documents/reference-document.md]
---

# Order CSV intake

The only way to create an order: upload a CSV of one type, check the preview, confirm.

## Input → Movement → Output

The input is a CSV for one order type with the `KINDS` columns. The upload is stored as a PendingMasterFile and parsed: rows are grouped into one order per `grup`, header columns must match within a grup, lines are parsed like the edit form. Confirm re-parses the stored body and inserts every order in one transaction, or nothing. The output is ENTERED (or WAITING / BLOCKED) orders with no work order yet.

## Why this shape

Creating orders only in bulk from the source systems keeps one entry path (decided 2026-12-11, `de84361`). Confirming from the stored body means what was previewed is what is written.

## Steps

1. "New SO/KO/TO/OO" opens the import window with an example sheet. `admin-frontend/src/sales/OrderListPage.tsx`, `admin-frontend/src/sales/SalesCsvModal.tsx`
2. Template: `order_template`. `backend/core/sales/views.py:154`
3. Upload: `order_import` → `_store` → `inspect_orders`. `backend/core/sales/views.py:185`, `backend/core/sales/csv_import.py:138`
4. Grouping and checks: `_group_orders` → `parse_header` / `parse_line`. `backend/core/sales/csv_import.py:86`, `backend/core/sales/orders.py:166`, `backend/core/sales/orders.py:228`
5. Confirm: `order_import_confirm` → `confirm_orders` → `insert_order`. `backend/core/sales/views.py:202`, `backend/core/sales/csv_import.py:150`, `backend/core/sales/orders.py:360`
6. Edit / delete before a WO: `order_detail`. `backend/core/sales/views.py:101`

## If you change this

- **Hits:** `KINDS` columns ↔ template ↔ `ORDER_EXAMPLES`; `test_sales.py` CSV tests; PendingMasterFile keys `order_SO` … `order_OO`
- **Does not hit:** stock; nothing is reserved until the stock check

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → All Orders / per-type pages | start it |

## See

- Objects: [outbound-orders](../objects/outbound/outbound-orders.md), [online-order](../objects/outbound/online-order.md)
- Spec (removed, in git): `git show 07c6a30:docs/penjualan-flow.md`
- Source: [csv_import.py](../../backend/core/sales/csv_import.py)
