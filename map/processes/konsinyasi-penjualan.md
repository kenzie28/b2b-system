---
type: process
status: verified
verified: 2026-12-11 de84361
universe: live
description: Monthly sales per KONSINYASI lokasi, from form or CSV -> one KP per (periode, lokasi) -> StockLog lokasi -> OUT01
consumes: [../objects/masters/lokasi-stock.md, ../objects/masters/barang.md, ../objects/stock/stock.md, ../objects/platform/pending-master-file.md]
produces: [../objects/outbound/konsinyasi-penjualan.md, ../objects/stock/stock-log.md, ../objects/stock/stock.md]
---

# Konsinyasi penjualan

Records what a consignment store sold in a month and takes it out of our stock there.

## Input → Movement → Output

The input is periode (1st of the month), a KONSINYASI lokasi and lines (barang, qty, hrg_jual, diskon %), from the form or a CSV of many groups. Each (periode, lokasi) must be new and qty may not exceed stock at the lokasi. Posting writes one KP per group and logs each line lokasi → `OUT01`, all in one transaction.

## Why this shape

Consigned stock stays ours until reported sold, so the KP is the moment it leaves. One KP per pair stops a month being reported twice. Rules follow the separate `konsinyasi` project; the KP id is the faktur number.

## Steps

1. List / form post: `kp_collection` → `create_from_form`. `backend/core/sales/views.py:321`, `backend/core/sales/konsinyasi.py:231`
2. Form preview: `kp_preview`. `backend/core/sales/views.py:339`
3. CSV: `kp_import` → `inspect_konsinyasi`; `kp_import_confirm` → `confirm_konsinyasi`. `backend/core/sales/views.py:371`, `backend/core/sales/views.py:385`, `backend/core/sales/csv_import.py:183`
4. Checks: `_check_group`. `backend/core/sales/konsinyasi.py:103`
5. Post: `post_groups`. `backend/core/sales/konsinyasi.py:194`
6. Download: `kp_download`. `backend/core/sales/views.py:358`

## If you change this

- **Hits:** `KonsinyasiPages.tsx`; `KONSINYASI_EXAMPLE`; `KP_SPEC`; stock at konsinyasi lokasi
- **Does not hit:** work orders

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Konsinyasi Penjualan | start it |

## See

- Objects: [konsinyasi-penjualan](../objects/outbound/konsinyasi-penjualan.md)
- Source: [konsinyasi.py](../../backend/core/sales/konsinyasi.py)
