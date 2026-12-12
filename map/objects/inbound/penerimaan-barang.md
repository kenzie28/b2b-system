---
type: object
cluster: inbound
universe: live
status: verified
verified: 2026-12-12 f89d575
entity: backend/core/models/documents.py:263
description: Goods receipt against a PO: raises gudang stock and supplier prices; writes no StockLog
---

# PenerimaanBarang (PB)

The one receipt of a PO. Code: `PenerimaanBarang`, `PenerimaanBarangDetail`.

## Why this shape

Receiving is where stock enters the system, so it also owns cost: each line updates Barang and BarangSupplier last price, moving average and arrival dates. Lines may only be barang on the PO; blank dpp/ppn are scaled from the PO line. Quantity lands on the lantai (`settings.GUDANG_ID`, tipe LANTAI) through `_increase`, **not** `post_log`, so a PB writes no [stock-log](../stock/stock-log.md); the trail is the PB itself. After the increase it runs [pending-release](../../processes/pending-release.md), so PENDING orders this receipt now covers are allocated (WO, claims, OD for short lines) in the same transaction.

## Shape

- Header: dokumen PK, purchase_order one-to-one PROTECT, dpp_final, ppn_final. `backend/core/models/documents.py:263`
- Lines: unique (pb, barang), qty > 0. `backend/core/models/documents.py:283`
- `receive`. `backend/core/purchasing/service.py:527`
- `_increase` (direct Stock change). `backend/core/purchasing/service.py:436`
- `the_gudang`. `backend/core/purchasing/service.py:512`
- `post_introducing_cost`. `backend/core/purchasing/service.py:393`
- `_release_pending`. `backend/core/purchasing/service.py:492`
- The PO's [Saran Purchase Order](saran-purchase-order.md) become FULFILLED (`saran.fulfil`; owner, 2026-12-12). `backend/core/purchasing/service.py:581`

## Connected to

- **owns:** PenerimaanBarangDetail
- **owned-by:** [purchase-order](purchase-order.md)
- **joins:** [saran-purchase-order](saran-purchase-order.md), [barang](../masters/barang.md), [stock](../stock/stock.md), [lokasi-stock](../masters/lokasi-stock.md)
- **looks-like-but-is-not:** [penerimaan-barang-edit](penerimaan-barang-edit.md); a PB is never edited in place

## If you change this

- **Hits:** `receive` and the cost functions; Barang / BarangSupplier prices; gudang stock and Belum di rak (`masuk_sejak`); sales pending release; `current_receipt` used by PE
- **Does not hit:** rak rows. Receipts never go straight to a rak; Pindah barang does that

## Surfaces

| Surface | Role |
|---|---|
| Pembelian PO detail → Receive | writes |

## See

- Source: [service.py](../../../backend/core/purchasing/service.py)
