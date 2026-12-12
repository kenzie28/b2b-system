---
type: process
status: verified
verified: 2026-12-12 fd1504c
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

1. Lookup and suggestion: `barcode_barang`, `barcode_saran`, `barcode_cek`. `backend/core/gudang/views.py:90`, `backend/core/gudang/views.py:110`, `backend/core/gudang/views.py:98`
2. Post: `cetak_barcode`. `backend/core/gudang/views.py:120`, `backend/core/gudang/service.py:401`
3. Generated code: `generate_barcode`. `backend/core/gudang/service.py:391`
4. Default label qty: `warehouse_qty`. `backend/core/gudang/service.py:436`
5. Duplicates: `barcode_ganda`. `backend/core/gudang/service.py:485`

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
