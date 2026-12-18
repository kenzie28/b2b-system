---
type: process
status: verified
verified: 2026-12-18 PENDING
universe: live
description: Monthly sales per KonsinyasiLokasi, from form or CSV -> one KP per (periode, lokasi) -> KonsinyasiStock down
consumes: [../objects/masters/konsinyasi-lokasi.md, ../objects/masters/barang.md, ../objects/platform/pending-master-file.md]
produces: [../objects/outbound/konsinyasi-penjualan.md, ../objects/masters/konsinyasi-lokasi.md]
---

# Konsinyasi penjualan

Records what a consignment store sold in a month and takes it out of our stock there.

## Input → Movement → Output

The input is periode (1st of the month), a [KonsinyasiLokasi](../objects/masters/konsinyasi-lokasi.md) and lines (barang, qty, hrg_jual, diskon %), from the form or a CSV of many groups. Each (periode, lokasi) must be new and qty may not exceed its KonsinyasiStock minus what an uncounted [Konsinyasi Retur](../objects/retur/customer-retur.md) at the lokasi will take (`konsinyasi_tersedia`; owner, 2026-12-18: one cap). Posting writes one KP per group and a negative KonsinyasiStockLog per line, all in one transaction. No StockLog: the units left the gudang to `OUT01` at the KO agreement.

## Why this shape

Consigned stock stays ours until reported sold, so the KP is the moment it leaves the store's KonsinyasiStock. One KP per pair stops a month being reported twice. Rules follow the separate `konsinyasi` project; the KP id is the faktur number.

## Steps

1. List / form post: `kp_collection` → `create_from_form`. `backend/core/sales/views.py:332`, `backend/core/sales/konsinyasi.py:232`
2. Form preview: `kp_preview`. `backend/core/sales/views.py:350`
3. CSV: `kp_import` → `inspect_konsinyasi`; `kp_import_confirm` → `confirm_konsinyasi`. `backend/core/sales/views.py:382`, `backend/core/sales/views.py:396`, `backend/core/sales/csv_import.py:267`
4. Checks: `_check_group` (qty ≤ `konsinyasi_tersedia`). `backend/core/sales/konsinyasi.py:104`, `backend/core/retur/customer.py:165`
5. Post: `post_groups`. `backend/core/sales/konsinyasi.py:195`
6. Download: `kp_download`. `backend/core/sales/views.py:369`

## If you change this

- **Hits:** `KonsinyasiPages.tsx`; `KONSINYASI_EXAMPLE`; `KP_SPEC`; KonsinyasiStock
- **Does not hit:** work orders; `Stock` / `StockLog`

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Konsinyasi Penjualan | start it |

## See

- Objects: [konsinyasi-penjualan](../objects/outbound/konsinyasi-penjualan.md)
- Source: [konsinyasi.py](../../backend/core/sales/konsinyasi.py)
