---
type: object
cluster: inbound
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/documents.py:307
description: Correction of a receipt: Salah Kirim or Barang Rusak, signed qty_delta per line
---

# PenerimaanBarangEdit (PE)

A later correction to a PB. Code: `PenerimaanBarangEdit`, `PenerimaanBarangEditDetail`.

## Why this shape

A PB is never changed; each PE stacks on top, and the current receipt is the PB plus every PE in order (`current_receipt`). `qty_delta` is signed. Barang Rusak may only lower a barang already received; Salah Kirim may also introduce a new barang (positive delta). A decrease takes from the lantai, first moving unclaimed rak qty back to the lantai with StockLogs referencing the PE. PE and DE are the only documents allowed negative StockLog qty.

## Shape

- Header: dokumen PK, purchase_order FK, tanggal_edit, keterangan (CorrectionReason). `backend/core/models/documents.py:307`
- Lines: unique (edit, barang), qty_delta signed, dpp_terbaru, ppn_terbaru. `backend/core/models/documents.py:327`
- `correct` and its line rules. `backend/core/purchasing/service.py:596`, `backend/core/purchasing/service.py:642`
- `_decrease_for_correction`. `backend/core/purchasing/service.py:466`
- `current_receipt`. `backend/core/purchasing/service.py:320`
- A lowered qty writes new PENDING [Saran Purchase Order](saran-purchase-order.md) for the shortfall; the fulfilled ones are not undone (`saran.remake_after_edit`; owner, 2026-12-12). `backend/core/purchasing/service.py:706`
- A zero delta is allowed: a price-only correction (migration 0004). `backend/core/migrations/0004_penerimaan_edit_zero_delta.py`

## Connected to

- **owns:** PenerimaanBarangEditDetail
- **owned-by:** [purchase-order](purchase-order.md)
- **joins:** [penerimaan-barang](penerimaan-barang.md), [saran-purchase-order](saran-purchase-order.md), [barang](../masters/barang.md), [stock](../stock/stock.md), [stock-log](../stock/stock-log.md)
- **looks-like-but-is-not:** [delivery-edit](../outbound/delivery-edit.md); same reasons, outbound side

## If you change this

- **Hits:** `correct`, `suggest_correction`, `post_existing_cost`; gudang and rak stock; StockLog negative-qty rule (`backend/core/models/documents.py:1006`); PO detail screen correction form
- **Does not hit:** the PB row itself

## Surfaces

| Surface | Role |
|---|---|
| Pembelian PO detail → Correction | writes |

## See

- Source: [service.py](../../../backend/core/purchasing/service.py)
