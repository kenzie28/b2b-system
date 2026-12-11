---
type: object
cluster: inbound
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/documents.py:177
description: PO header and lines; OPEN until one PB receives it, or cancelled
---

# PurchaseOrder (PO)

An order to a supplier. Code: `PurchaseOrder`, `PurchaseOrderDetail`. Sidebar: Pembelian.

## Why this shape

Status is derived, not stored: `batal` → CANCELLED, a [penerimaan-barang](penerimaan-barang.md) exists → RECEIVED, else OPEN. A PO is received **once** (PB is one-to-one); later differences go through [penerimaan-barang-edit](penerimaan-barang-edit.md). Open PO lines matter to sales: an order short of stock is WAITING if an open PO covers the barang, BLOCKED if the barang or its supplier is inactive. The sales stock check can also **create** POs for short lines.

## Shape

- Header: dokumen PK, supplier FK, tanggal, dpp, ppn, batal. `backend/core/models/documents.py:177`
- Lines: unique (po, barang), qty > 0, dpp, ppn. `backend/core/models/documents.py:203`
- Status: `po_status`; edits and cancel only while OPEN (`_require_open`). `backend/core/purchasing/service.py:147`, `backend/core/purchasing/service.py:268`
- Create / edit / cancel. `backend/core/purchasing/service.py:221`, `backend/core/purchasing/service.py:248`, `backend/core/purchasing/service.py:275`
- Created by the stock check. `backend/core/sales/reserve.py:182`
- Read by order state. `backend/core/sales/state.py:57`

## Connected to

- **owns:** PurchaseOrderDetail
- **owned-by:** [supplier](../masters/supplier.md)
- **joins:** [penerimaan-barang](penerimaan-barang.md), [penerimaan-barang-edit](penerimaan-barang-edit.md), [barang](../masters/barang.md)
- **looks-like-but-is-not:** [outbound-orders](../outbound/outbound-orders.md); those are customer orders

## If you change this

- **Hits:** purchasing views (`backend/core/purchasing/views.py:30`); `serialize_po`; PO screens in `admin-frontend/src/purchasing/`; `open_purchase_by_barang` → order WAITING / BLOCKED; `_create_purchase_orders` in the stock check
- **Does not hit:** stock. A PO moves no quantity until its PB

## Surfaces

| Surface | Role |
|---|---|
| Pembelian list / form / detail | read / write |
| Penjualan stock check | creates POs, reads open lines |

## See

- Source: [service.py](../../../backend/core/purchasing/service.py)
