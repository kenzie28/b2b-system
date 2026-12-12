---
type: object
cluster: inbound
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/documents.py:213
description: PO header and lines; OPEN until one PB receives it, or cancelled
---

# PurchaseOrder (PO)

An order to a supplier. Code: `PurchaseOrder`, `PurchaseOrderDetail`. Sidebar: Pembelian.

## Why this shape

Status is derived, not stored: `batal` → CANCELLED, a [penerimaan-barang](penerimaan-barang.md) exists → RECEIVED, else OPEN. A PO is received **once** (PB is one-to-one); later differences go through [penerimaan-barang-edit](penerimaan-barang-edit.md). Sales no longer reads or creates POs (owner, 2026-12-12, `docs/design/order-ditolak.md`): WAITING / BLOCKED and the stock check's PO-for-shortage plan are gone. Receiving a PO raises stock, which runs [pending-release](../../processes/pending-release.md).

## Shape

- Header: dokumen PK, supplier FK, tanggal, dpp, ppn, batal. `backend/core/models/documents.py:213`
- Lines: unique (po, barang), qty > 0, dpp, ppn. `backend/core/models/documents.py:239`
- Status: `po_status`; edits and cancel only while OPEN (`_require_open`). `backend/core/purchasing/service.py:147`, `backend/core/purchasing/service.py:268`
- Create / edit / cancel. `backend/core/purchasing/service.py:221`, `backend/core/purchasing/service.py:248`, `backend/core/purchasing/service.py:275`

## Connected to

- **owns:** PurchaseOrderDetail
- **owned-by:** [supplier](../masters/supplier.md)
- **joins:** [penerimaan-barang](penerimaan-barang.md), [penerimaan-barang-edit](penerimaan-barang-edit.md), [barang](../masters/barang.md)
- **looks-like-but-is-not:** [outbound-orders](../outbound/outbound-orders.md); those are customer orders

## If you change this

- **Hits:** purchasing views (`backend/core/purchasing/views.py:30`); `serialize_po`; PO screens in `admin-frontend/src/purchasing/`
- **Does not hit:** stock. A PO moves no quantity until its PB

## Surfaces

| Surface | Role |
|---|---|
| Pembelian list / form / detail | read / write |

## See

- Source: [service.py](../../../backend/core/purchasing/service.py)
