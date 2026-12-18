---
type: object
cluster: retur
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/models/retur.py:187
description: PR / Retur Pembelian: undamaged goods sent back to a supplier; posted directly by the admin (no picking yet), taking unclaimed stock off the gudang at once; final, with a Nota Retur Pembelian CSV
---

# PurchaseRetur (PR, Retur Pembelian)

Goods we send back to a supplier. Code: `PurchaseRetur`, `PurchaseReturDetail`; document type `PR`. Sidebar: Pembelian → Retur Pembelian.

## Why this shape

**Decisions (owner, 2026-12-18):**

- **Posted directly by the admin, with no picking, for now.** Posting takes the stock off the gudang in the same transaction. A picking step on the warehouse app will come later; when it does, the take moves from `create` into that step.
- **Undamaged goods only.** A PR takes sellable stock; sending Barang Rusak back is not handled yet.

**What it takes.** Only qty that no order has claimed (`drawable_rows`): the lantai first, then each rak, whose qty is moved to the lantai with a StockLog under the PR. The lantai row then goes down directly, the mirror of how a PB raises it, so the PR itself is the trail (as a [PE](../inbound/penerimaan-barang-edit.md) lowers a receipt).

**A PR is not a PE.** A PE corrects a receipt as it arrived. A PR returns goods that were already in stock, as their own document, and may name barang from any receipt of the supplier. The barang must be supplied by that supplier: a BarangSupplier link, or the barang's `supplier_default`.

**Money.** `dpp` and `ppn` are line totals that the Nota Retur Pembelian asks back from the supplier. A blank dpp is the last buy price × qty; a blank ppn is 0. Barang and BarangSupplier prices, the moving average and Saran Purchase Order are untouched.

**Final.** A PR has no edit and no cancel.

## Shape

- Header: dokumen PK (`PR`), supplier, tanggal, alasan (`AlasanRetur`), keterangan. `backend/core/models/retur.py:187`
- Lines: barang (`related_name='purchase_retur_lines'`), qty > 0, dpp, ppn; unique per (retur, barang). `backend/core/models/retur.py:207`
- Validate, preview, post: `validate`, `preview`, `create`, `_take`; supplier check `_supplied_by`; cap `tersedia`. `backend/core/retur/pembelian.py:50`, `backend/core/retur/pembelian.py:149`, `backend/core/retur/pembelian.py:179`, `backend/core/retur/pembelian.py:160`, `backend/core/retur/pembelian.py:34`, `backend/core/retur/pembelian.py:45`
- Nota: `nota_csv` (`nota-retur-pembelian-<id>.csv`, total = dpp + ppn). `backend/core/retur/pembelian.py:250`

## Connected to

- **owns:** PurchaseReturDetail
- **owned-by:** [reference-document](../documents/reference-document.md) (PR)
- **joins:** [supplier](../masters/supplier.md), [barang](../masters/barang.md), [stock](../stock/stock.md), [stock-log](../stock/stock-log.md) (rak → lantai), [reservasi](../stock/reservasi.md) (only unclaimed qty)
- **looks-like-but-is-not:** [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md) (corrects a receipt); [customer-retur](customer-retur.md) (goods coming in)

## If you change this

- **Hits:** `core/retur/pembelian.py`, `core/retur/views.py` (`pembelian_*`), `admin-frontend/src/retur/PurchaseReturPages.tsx`, the `purchase-retur-lines` grid CSV (`core/sales/csv_import.py`), the seed's `retur()`, `test_retur.py` (`PurchaseRetur*`)
- **Does not hit:** pending release (a PR lowers stock); prices; Saran Purchase Order

## Surfaces

| Surface | Role |
|---|---|
| Pembelian → Retur Pembelian (list, New, detail) | writes (post); reads; Nota Retur Pembelian CSV |

## See

- Process: [retur-pembelian](../../processes/retur-pembelian.md)
- Source: [pembelian.py](../../../backend/core/retur/pembelian.py)
