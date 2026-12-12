---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-12 fd1504c
entity: backend/core/models/gudang.py:29
description: One barcode change made by Cetak Barcode, manual or generated
---

# BarcodeHistori

History of barcode changes. Code: `BarcodeHistori`. Screens: Gudang → Barcode → Cetak Barcode, Barcode Ganda.

## Why this shape

`Barang.barcode` holds only the current code and is not unique (legacy clashes). Cetak Barcode gives a barang a code no other barang has, either typed (MANUAL) or generated as an internal EAN-13 (OTOMATIS: `20` + barang id + counter + check digit), under the `barcode` [kunci](kunci.md), and records old → new here. It is not a ReferenceDocument.

## Shape

- barang, barcode_lama, barcode_baru, sumber, user, waktu. `backend/core/models/gudang.py:29`
- `cetak_barcode`, `generate_barcode`, `barcode_problem`. `backend/core/gudang/service.py:401`, `backend/core/gudang/service.py:391`, `backend/core/gudang/service.py:373`

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md)
- **joins:** [kunci](kunci.md)
- **looks-like-but-is-not:** a ReferenceDocument

## If you change this

- **Hits:** Cetak Barcode and label print pages (`admin-frontend/src/gudang/`); Barcode ganda list
- **Does not hit:** stock

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Barcode → Cetak Barcode | writes |

## See

- Source: [service.py](../../../backend/core/gudang/service.py)
