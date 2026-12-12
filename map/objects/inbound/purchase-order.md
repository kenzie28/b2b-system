---
type: object
cluster: inbound
universe: live
status: verified
verified: 2026-12-12 f89d575
entity: backend/core/models/documents.py:213
description: PO header and lines; OPEN until one PB receives it, or cancelled
---

# PurchaseOrder (PO)

An order to a supplier. Code: `PurchaseOrder`, `PurchaseOrderDetail`. Sidebar: Pembelian → Purchase Order (Pembelian is a dropdown since 2026-12-12, with [Saran Purchase Order](saran-purchase-order.md) beside it; owner).

## Why this shape

Status is derived, not stored: `batal` → CANCELLED, a [penerimaan-barang](penerimaan-barang.md) exists → RECEIVED, else OPEN. A PO is received **once** (PB is one-to-one); later differences go through [penerimaan-barang-edit](penerimaan-barang-edit.md). Sales no longer reads or creates POs (owner, 2026-12-12, `docs/design/order-ditolak.md`): WAITING / BLOCKED and the stock check's PO-for-shortage plan are gone. Receiving a PO raises stock, which runs [pending-release](../../processes/pending-release.md). A PO can be made from [Saran Purchase Order](saran-purchase-order.md) rows (owner, 2026-12-12): the form comes prefilled and `create_po` links the saran (`header.saran`); they become DALAM_PROSES, then FULFILLED when the PB is created; cancelling the PO before that puts them back to PENDING, and so does an edit that drops their barang. A PB Edit that lowers a qty writes a new saran instead of undoing one.

## Shape

- Header: dokumen PK, supplier FK, tanggal, dpp, ppn, batal. `backend/core/models/documents.py:213`
- Lines: unique (po, barang), qty > 0, dpp, ppn. `backend/core/models/documents.py:239`
- Status: `po_status`; edits and cancel only while OPEN (`_require_open`). `backend/core/purchasing/service.py:149`, `backend/core/purchasing/service.py:275`
- Create / edit / cancel. `backend/core/purchasing/service.py:223`, `backend/core/purchasing/service.py:254`, `backend/core/purchasing/service.py:282`

## Connected to

- **owns:** PurchaseOrderDetail
- **owned-by:** [supplier](../masters/supplier.md)
- **joins:** [saran-purchase-order](saran-purchase-order.md), [penerimaan-barang](penerimaan-barang.md), [penerimaan-barang-edit](penerimaan-barang-edit.md), [barang](../masters/barang.md)
- **looks-like-but-is-not:** [outbound-orders](../outbound/outbound-orders.md); those are customer orders

## If you change this

- **Hits:** purchasing views (`backend/core/purchasing/views.py:30`); `serialize_po`; PO screens in `admin-frontend/src/purchasing/`
- **Does not hit:** stock. A PO moves no quantity until its PB

## Surfaces

| Surface | Role |
|---|---|
| Pembelian → Purchase Order list / form / detail | read / write |
| Pembelian → Saran Purchase Order → Make Purchase Order | opens the form prefilled |

## See

- Source: [service.py](../../../backend/core/purchasing/service.py)
