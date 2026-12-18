---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-17 d91e529
entity: backend/core/models/imports.py:6
description: One uploaded CSV per (user, key) held between preview and confirm; used by masters, orders, KP and Tugas Opname
---

# PendingMasterFile

An uploaded CSV, held between preview and confirm. Not a master row, despite the name.

## Why this shape

Confirm re-reads the stored body instead of trusting a second upload, so what was previewed is exactly what gets written. One row per (user, model_key); a new upload replaces the old one, and closing the import window deletes it. The name is historical: sales (`order_SO` … `order_OO`, `konsinyasi_penjualan`) and opname imports use the same table with their own keys.

## Shape

- user FK CASCADE, model_key, body, created_at; unique (user, model_key). `backend/core/models/imports.py:6`
- Masters: `import_view`, `confirm_view`; 32 MiB cap. `backend/core/registration/views.py:156`, `backend/core/registration/views.py:185`, `backend/core/api.py:19`
- Every import (masters, sales, opname) stores, reads and discards its file through `store_pending`, `pending_file`, `discard_pending`; sales and opname read the upload with `read_csv_upload` (opname caps it at 5 MiB). `backend/core/api.py:80`, `backend/core/api.py:86`, `backend/core/api.py:90`, `backend/core/api.py:64`
- Opname: `tugas_import`. `backend/core/opname/views.py:104`

## Connected to

- **owns:** none
- **owned-by:** the signed-in user ([hrd-session](hrd-session.md))
- **joins:** [master-registry](master-registry.md) (key = spec key for masters)
- **looks-like-but-is-not:** an import log; it is deleted after confirm

## If you change this

- **Hits:** `CsvImportModal.tsx` (masters) and `SalesCsvModal.tsx` (orders, KP, Tugas Opname)
- **Does not hit:** the target tables until confirm

## Surfaces

| Surface | Role |
|---|---|
| CSV import windows | write / confirm / cancel |

## See

- Source: [imports.py](../../../backend/core/models/imports.py)
