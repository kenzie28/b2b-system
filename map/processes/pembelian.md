---
type: process
status: verified
verified: 2026-12-18 PENDING
universe: live
description: PO create/edit/cancel while OPEN (by hand or from Saran Purchase Order) -> one PB raises gudang stock and prices -> PEs correct it later
consumes: [../objects/masters/supplier.md, ../objects/masters/barang.md, ../objects/masters/lokasi-stock.md]
produces: [../objects/inbound/purchase-order.md, ../objects/inbound/penerimaan-barang.md, ../objects/inbound/penerimaan-barang-edit.md, ../objects/stock/stock.md, ../objects/stock/stock-log.md, ../objects/masters/barang.md]
---

# Pembelian: PO, receive, correct

Buying stock: order it from a supplier, receive it into the gudang once, correct the receipt later if needed.

## Input → Movement → Output

A PO is entered on a form, by hand or from pending [Saran Purchase Order](../objects/inbound/saran-purchase-order.md) rows of one supplier (Pembelian → Saran Purchase Order → Make Purchase Order prefills it; owner, 2026-12-12). It can be edited or cancelled while OPEN. Receiving writes one PB: qty lands on the lantai (`settings.GUDANG_ID`), Barang and BarangSupplier prices and dates update, and PENDING sales orders the new stock covers are allocated ([pending-release](pending-release.md)). A PE later adds or removes qty and re-prices; a decrease first pulls unclaimed qty back from rak.

## Why this shape

Receiving once and correcting with stacked PEs keeps the original receipt intact for cost history. Running the pending release inside the receipt's transaction means stock never sits unclaimed while an order waits for it.

## Steps

1. Create / edit / cancel PO; saran DALAM_PROSES on create (`saran.link`), back to PENDING on an edit that drops their barang or on cancel; FULFILLED by the PB (`saran.fulfil`); a PE that lowers a qty writes new PENDING saran (`saran.remake_after_edit`). `backend/core/purchasing/saran.py:173`, `backend/core/purchasing/saran.py:205`, `backend/core/purchasing/saran.py:212`, `backend/core/purchasing/saran.py:217`, `backend/core/purchasing/saran.py:222`.
   PO views and service: `backend/core/purchasing/views.py:14`, `backend/core/purchasing/service.py:204`, `backend/core/purchasing/service.py:235`, `backend/core/purchasing/service.py:263`
2. Receive: `po_receive` → `receive` (lines must be on the PO; blank dpp/ppn scaled from the PO). `backend/core/purchasing/views.py:69`, `backend/core/purchasing/service.py:508`
3. Gudang check: `the_gudang` (`settings.GUDANG_ID`, aktif, tipe LANTAI). `backend/core/purchasing/service.py:493`
4. Per line: `post_introducing_cost`, `_increase` on the lantai. `backend/core/purchasing/service.py:374`, `backend/core/purchasing/service.py:417`
5. Pending release: `_release_pending`. `backend/core/purchasing/service.py:473`
6. Correct: `po_correct` → `correct` (Salah Kirim / Barang Rusak). `backend/core/purchasing/views.py:80`, `backend/core/purchasing/service.py:577`
7. PE decrease: `_decrease_for_correction` (rak → lantai logs, then the lantai row). `backend/core/purchasing/service.py:447`

## If you change this

- **Hits:** `admin-frontend/src/purchasing/` (list, form, detail with receive and correction); [retur-pembelian](retur-pembelian.md) (shares `drawable_rows`, `last_buy_price`, `the_gudang` and the money rules); Belum di rak (new gudang qty); PENDING orders; Barang cost fields
- **Does not hit:** rak rows on receive; Pindah barang moves qty to a rak

## Surfaces

| Surface | Role |
|---|---|
| Pembelian list / form / detail | start it |

## See

- Objects: [purchase-order](../objects/inbound/purchase-order.md), [penerimaan-barang](../objects/inbound/penerimaan-barang.md), [penerimaan-barang-edit](../objects/inbound/penerimaan-barang-edit.md)
- Spec (removed, in git): `git show 07c6a30:docs/pembelian-flow.md`
- Source: [service.py](../../backend/core/purchasing/service.py)
