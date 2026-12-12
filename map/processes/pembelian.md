---
type: process
status: verified
verified: 2026-12-12 77c0065
universe: live
description: PO create/edit/cancel while OPEN -> one PB raises gudang stock and prices -> PEs correct it later
consumes: [../objects/masters/supplier.md, ../objects/masters/barang.md, ../objects/masters/lokasi-stock.md]
produces: [../objects/inbound/purchase-order.md, ../objects/inbound/penerimaan-barang.md, ../objects/inbound/penerimaan-barang-edit.md, ../objects/stock/stock.md, ../objects/stock/stock-log.md, ../objects/masters/barang.md]
---

# Pembelian: PO, receive, correct

Buying stock: order it from a supplier, receive it into the gudang once, correct the receipt later if needed.

## Input → Movement → Output

A PO is entered on a form. It can be edited or cancelled while OPEN. Receiving writes one PB: qty lands on the lantai (`settings.GUDANG_ID`), Barang and BarangSupplier prices and dates update, and PENDING sales orders the new stock covers are allocated ([pending-release](pending-release.md)). A PE later adds or removes qty and re-prices; a decrease first pulls unclaimed qty back from rak.

## Why this shape

Receiving once and correcting with stacked PEs keeps the original receipt intact for cost history. Running the pending release inside the receipt's transaction means stock never sits unclaimed while an order waits for it.

## Steps

1. Create / edit / cancel PO. `backend/core/purchasing/views.py:30`, `backend/core/purchasing/service.py:221`, `backend/core/purchasing/service.py:248`, `backend/core/purchasing/service.py:275`
2. Receive: `po_receive` → `receive` (lines must be on the PO; blank dpp/ppn scaled from the PO). `backend/core/purchasing/views.py:85`, `backend/core/purchasing/service.py:519`
3. Gudang check: `the_gudang` (`settings.GUDANG_ID`, aktif, tipe LANTAI). `backend/core/purchasing/service.py:504`
4. Per line: `post_introducing_cost`, `_increase` on the lantai. `backend/core/purchasing/service.py:385`, `backend/core/purchasing/service.py:428`
5. Pending release: `_release_pending`. `backend/core/purchasing/service.py:484`
6. Correct: `po_correct` → `correct` (Salah Kirim / Barang Rusak). `backend/core/purchasing/views.py:96`, `backend/core/purchasing/service.py:587`
7. PE decrease: `_decrease_for_correction` (rak → lantai logs, then the lantai row). `backend/core/purchasing/service.py:458`

## If you change this

- **Hits:** `admin-frontend/src/purchasing/` (list, form, detail with receive and correction); Belum di rak (new gudang qty); PENDING orders; Barang cost fields
- **Does not hit:** rak rows on receive; Pindah barang moves qty to a rak

## Surfaces

| Surface | Role |
|---|---|
| Pembelian list / form / detail | start it |

## See

- Objects: [purchase-order](../objects/inbound/purchase-order.md), [penerimaan-barang](../objects/inbound/penerimaan-barang.md), [penerimaan-barang-edit](../objects/inbound/penerimaan-barang-edit.md)
- Spec (removed, in git): `git show 07c6a30:docs/pembelian-flow.md`
- Source: [service.py](../../backend/core/purchasing/service.py)
