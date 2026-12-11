---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/documents.py:452
description: Monthly consignment sales report per KONSINYASI lokasi; moves sold qty to OUT01
---

# KonsinyasiPenjualan (KP)

What a consignment store sold in one month. Code: `KonsinyasiPenjualan`, `KonsinyasiPenjualanDetail`. Sidebar: Penjualan → Konsinyasi Penjualan.

## Why this shape

Consigned stock stays ours at the KONSINYASI [lokasi-stock](../masters/lokasi-stock.md) until the store reports it sold. A KP posts each line as a StockLog from that lokasi to `OUT01`, referencing the KP; the KP id is the faktur number. One KP per (periode, lokasi); periode is the 1st of the month; qty may not exceed stock at the lokasi. It can be entered on a form or from CSV (many groups in one transaction). The behaviour follows the separate `konsinyasi` project.

## Shape

- Header: dokumen PK, periode (day 1, check + save), lokasi FK. `backend/core/models/documents.py:452`
- Lines: unique per barang, qty ≥ 0, hrg_jual, diskon_persentase. `backend/core/models/documents.py:478`
- `_check_group` (pair unique, qty ≤ stock). `backend/core/sales/konsinyasi.py:103`
- `post_groups` (StockLog lokasi → OUT01). `backend/core/sales/konsinyasi.py:194`
- Form and CSV entry. `backend/core/sales/konsinyasi.py:231`, `backend/core/sales/csv_import.py:183`

## Connected to

- **owns:** KonsinyasiPenjualanDetail
- **owned-by:** a KONSINYASI [lokasi-stock](../masters/lokasi-stock.md)
- **joins:** [stock-log](../stock/stock-log.md), [stock](../stock/stock.md), [reference-document](../documents/reference-document.md)
- **looks-like-but-is-not:** [outbound-orders](outbound-orders.md) KO; a KO *sends* stock to the store, a KP *reports* it sold

## If you change this

- **Hits:** `KP_COLUMNS` / `KP_SPEC` and `KONSINYASI_EXAMPLE`; `KonsinyasiPages.tsx`; KP download CSV; stock at the konsinyasi lokasi and OUT01
- **Does not hit:** work orders. A KP never goes through picking

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Konsinyasi Penjualan (list, form, CSV) | read / write |

## See

- Source: [konsinyasi.py](../../../backend/core/sales/konsinyasi.py)
