---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-12 f89d575
entity: backend/core/models/documents.py:651
description: Monthly consignment sales report per KonsinyasiLokasi; takes sold qty off its KonsinyasiStock
---

# KonsinyasiPenjualan (KP)

What a consignment store sold in one month. Code: `KonsinyasiPenjualan`, `KonsinyasiPenjualanDetail`. Sidebar: Penjualan → Konsinyasi Penjualan.

## Why this shape

Consigned stock stays ours in the KonsinyasiStock of a [KonsinyasiLokasi](../masters/konsinyasi-lokasi.md) until the store reports it sold. A KP posts each line as a negative KonsinyasiStockLog referencing the KP; the KP id is the faktur number. It writes no StockLog: the gudang's stock already went to `OUT01` at the KO agreement (owner, 2026-12-12). One KP per (periode, lokasi); periode is the 1st of the month; qty may not exceed the KonsinyasiStock at the lokasi. It can be entered on a form or from CSV (many groups in one transaction). The behaviour follows the separate `konsinyasi` project.

## Shape

- Header: dokumen PK, periode (day 1, check + save), lokasi FK to KonsinyasiLokasi. `backend/core/models/documents.py:651`
- Lines: unique per barang, qty ≥ 0, hrg_jual, diskon_persentase. `backend/core/models/documents.py:677`
- `_check_group` (pair unique, qty ≤ KonsinyasiStock). `backend/core/sales/konsinyasi.py:103`
- `post_groups` (`post_konsinyasi` −qty). `backend/core/sales/konsinyasi.py:194`
- Form and CSV entry. `backend/core/sales/konsinyasi.py:231`, `backend/core/sales/csv_import.py:245`

## Connected to

- **owns:** KonsinyasiPenjualanDetail
- **owned-by:** a [konsinyasi-lokasi](../masters/konsinyasi-lokasi.md)
- **joins:** KonsinyasiStock ([konsinyasi-lokasi](../masters/konsinyasi-lokasi.md)), [reference-document](../documents/reference-document.md)
- **looks-like-but-is-not:** [outbound-orders](outbound-orders.md) KO; a KO *sends* stock to the store, a KP *reports* it sold

## If you change this

- **Hits:** `KP_COLUMNS` / `KP_SPEC` and `KONSINYASI_EXAMPLE`; `KonsinyasiPages.tsx`; KP download CSV; KonsinyasiStock
- **Does not hit:** work orders (a KP never goes through picking); `Stock` / `StockLog`

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Konsinyasi Penjualan (list, form, CSV) | read / write |

## See

- Source: [konsinyasi.py](../../../backend/core/sales/konsinyasi.py)
