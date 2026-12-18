---
type: process
status: verified
verified: 2026-12-17 d91e529
universe: live
description: New SO/KO/TO/OO only from CSV (SO/KO/TO pick customer lokasi and jenis alamat in the upload window): upload -> stored -> preview grouped by grup with the allocation -> confirm inserts and allocates every order (or leaves it PENDING), or writes nothing
consumes: [../objects/platform/pending-master-file.md, ../objects/masters/lokasi-customer.md, ../objects/masters/online-store.md, ../objects/masters/barang.md]
produces: [../objects/outbound/outbound-orders.md, ../objects/outbound/online-order.md, ../objects/documents/reference-document.md, ../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/outbound/order-ditolak.md]
---

# Order CSV intake

The only way to create an order: upload a CSV of one type, check the preview, confirm. Confirm also allocates.

## Input → Movement → Output

The input is a CSV for one order type with the `KINDS` columns (`qty_diminta`, `min_qty_diminta`; renamed 2026-12-12). **Owner, 2026-12-13:** for SO, KO and TO the customer lokasi and jenis alamat are not columns: they are picked once in the upload window and apply to every order of the file. The window lists active customers' lokasi (KO: only those with exactly one active konsinyasi lokasi) and shows the real address for each jenis alamat: Alamat Kirim = `alamat_kirim` and Alamat Toko = `alamat_toko` of the [lokasi customer](../objects/masters/lokasi-customer.md), Alamat PT = `alamat` of the [customer](../objects/masters/customer.md). The pick travels in the query string of upload and confirm (`customer_lokasi`, `jenis_alamat`); a missing or bad pick is two file errors (no row), checked once by `check_chosen`. The upload is stored as a PendingMasterFile and parsed: rows are grouped into one order per `grup`, header columns must match within a grup. Inactive customer and a KO without one active konsinyasi lokasi stay file errors. The preview also runs the allocation rule read-only, per order in file order: PENDING or allocate, and per line `qty_komputer` / `qty_alokasi` / `qty_ditolak` / alasan, with a note that confirm recalculates. Confirm re-parses the stored body and, in one transaction, locks every barang in the file, then for each order in file order inserts it with every line and either leaves it PENDING (claims nothing) or allocates it: snapshot per line, an [OrderDitolak](../objects/outbound/order-ditolak.md) for any selisih, a WO with [reservasi](../objects/stock/reservasi.md) for lines with `qty_alokasi > 0`. Computer stock is read again for each order, so earlier orders in the file draw it down first. The output: `created`, `pending`, `order_ditolak`, `work_orders` ids.

## Why this shape

Creating orders only in bulk from the source systems keeps one entry path (decided 2026-12-11, `de84361`). Confirming from the stored body means what was previewed is what is written. Allocating at confirm, with the claim in the same transaction, is the owner's decision of 2026-12-12 (`docs/design/order-ditolak.md`): no manual stock check, and a difference between preview and confirm is **not** a 409, because the OD records what actually happened.

## Steps

1. "New SO/KO/TO/OO" opens the import window with an example sheet; SO/KO/TO first pick Customer Lokasi and Jenis Alamat (`order_lokasi` gives the list and each address). `backend/core/sales/views.py:184`, `backend/core/sales/csv_import.py:84`, `backend/core/sales/orders.py:56`. `admin-frontend/src/sales/OrderListPage.tsx`, `admin-frontend/src/sales/SalesCsvModal.tsx`
2. Template: `order_template`. `backend/core/sales/views.py:210`
3. Upload: `order_import` → `_store` → `inspect_orders`. `backend/core/sales/views.py:218`, `backend/core/sales/csv_import.py:193`
4. Grouping and checks; allocation preview `allocation_preview`. `backend/core/sales/csv_import.py:150`. Grouping: `_group_orders` → `parse_header` / `parse_line`. `backend/core/sales/csv_import.py:94`, `backend/core/sales/orders.py:176`, `backend/core/sales/orders.py:238`
5. Confirm: `order_import_confirm` → `confirm_orders` → `insert_order` → `place_order` (`backend/core/sales/reserve.py:315`). `backend/core/sales/views.py:235`, `backend/core/sales/csv_import.py:214`, `backend/core/sales/orders.py:340`
6. No edit or delete afterwards; a PENDING order can only be cancelled or have stock reserved for it ([pending-reserve](pending-reserve.md)). `backend/core/sales/views.py:106`, `backend/core/sales/views.py:124`

## If you change this

- **Hits:** `KINDS` columns ↔ template ↔ `ORDER_EXAMPLES` (the source systems' upload format); `SalesCsvModal.tsx` allocation table; `test_sales.py` CSV tests; PendingMasterFile keys `order_SO` … `order_OO`; computer stock and claims (confirm reserves)
- **Does not hit:** `Stock.qty`; claims lower availability only

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → All Orders / per-type pages | start it |

## See

- Objects: [outbound-orders](../objects/outbound/outbound-orders.md), [online-order](../objects/outbound/online-order.md), [order-ditolak](../objects/outbound/order-ditolak.md)
- Next: [fulfillment](fulfillment.md); PENDING orders: [pending-release](pending-release.md)
- Spec (removed, in git): `git show 07c6a30:docs/penjualan-flow.md`
- Source: [csv_import.py](../../backend/core/sales/csv_import.py)
