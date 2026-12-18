---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/gudang.py:10
description: Named lock rows; a post selects one FOR UPDATE to run one at a time (Cetak Barcode, Denah Gudang save)
---

# Kunci

A named mutex in the database. Code: `Kunci`.

## Why this shape

Stock posts lock on Barang rows, but a post that must be unique across all barang (a new barcode no other barang has) needs one shared lock. `ambil(nama)` creates the row if missing and selects it FOR UPDATE until the transaction ends.

## Shape

- nama PK. `backend/core/models/gudang.py:10`
- `ambil`. `backend/core/models/gudang.py:22`
- Used by Cetak Barcode with `'barcode'`. `backend/core/gudang/barcode.py:64`
- Used by the Denah Gudang with `'DENAH_GUDANG'` (one lock for every blok): two saves check `versi` and the other-blok lokasi one after the other; adding, renaming and deleting a blok take it too. `backend/core/gudang/denah.py:270`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [barcode-histori](barcode-histori.md), [denah-gudang](denah-gudang.md)
- **looks-like-but-is-not:** `lock_barang`, which locks per barang

## If you change this

- **Hits:** `cetak_barcode`, `denah.simpan`, `denah.buat_blok`, `denah.ubah_nama`, `denah.hapus_blok`
- **Does not hit:** stock posts

## Surfaces

| Surface | Role |
|---|---|
| none directly | |

## See

- Source: [gudang.py](../../../backend/core/models/gudang.py)
