---
type: process
status: verified
verified: 2026-12-17 PENDING
universe: live
description: Give a barang a barcode no other barang has (typed or generated EAN-13), record it, print labels; Barcode ganda lists clashes
consumes: [../objects/masters/barang.md]
produces: [../objects/masters/barang.md, ../objects/gudang/barcode-histori.md]
---

# Cetak Barcode

Sets a unique barcode on a barang and prints labels for it.

## Input → Movement → Output

The input is a barang and either a typed code or a request to generate one. Under the `barcode` lock the code is checked for shape and uniqueness, saved on Barang, and recorded in BarcodeHistori. The label count defaults to the qty on the gudang floor plus every rak. Barcode ganda lists codes that more than one barang share (legacy imports).

## Why this shape

`Barang.barcode` is not unique in the database because old data clashes, so uniqueness for new codes is enforced in the post under one shared lock.

## Steps

1. Lookup and suggestion: `barcode_barang`, `barcode_saran`, `barcode_cek`. `backend/core/gudang/views.py:81`, `backend/core/gudang/views.py:101`, `backend/core/gudang/views.py:89`
2. Post: `cetak_barcode`. `backend/core/gudang/views.py:111`, `backend/core/gudang/barcode.py:58`
3. Generated code: `generate_barcode`. `backend/core/gudang/barcode.py:48`
4. Default label qty: `qty_gudang` in `barang_barcode_detail`, the stock above zero on the lantai and every rak; the page starts the copies there (at least 1). `backend/core/gudang/barcode.py:117`, `admin-frontend/src/gudang/CetakBarcodePage.tsx:37`
5. Duplicates: `barcode_ganda`. `backend/core/gudang/barcode.py:133`

## If you change this

- **Hits:** `CetakBarcodePage.tsx`, `LabelPrintPage.tsx`, `BarcodeGandaPage.tsx`, `barcode.ts`; sidebar badge
- **Does not hit:** stock

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Barcode → Cetak Barcode, Barcode Ganda (one sidebar dropdown since 2026-12-12; a collapsed dropdown still shows the Barcode Ganda count) | start / read |

## See

- Objects: [barcode-histori](../objects/gudang/barcode-histori.md), [kunci](../objects/gudang/kunci.md), [barang](../objects/masters/barang.md)
- Source: [service.py](../../backend/core/gudang/service.py)
