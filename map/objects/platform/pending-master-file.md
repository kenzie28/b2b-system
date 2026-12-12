---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-12 fd1504c
entity: backend/core/models/imports.py:6
description: One uploaded CSV per (user, key) held between preview and confirm; used by masters, orders, KP and Tugas Opname
---

# PendingMasterFile

An uploaded CSV, held between preview and confirm. Not a master row, despite the name.

## Why this shape

Confirm re-reads the stored body instead of trusting a second upload, so what was previewed is exactly what gets written. One row per (user, model_key); a new upload replaces the old one, and closing the import window deletes it. The name is historical: sales (`order_SO` … `order_OO`, `konsinyasi_penjualan`) and opname imports use the same table with their own keys.

## Shape

- user FK CASCADE, model_key, body, created_at; unique (user, model_key). `backend/core/models/imports.py:6`
- Masters: `import_view`, `confirm_view`; 32 MiB cap. `backend/core/registration/views.py:167`, `backend/core/registration/views.py:201`, `backend/core/registration/views.py:32`
- Sales: `_store`, `_pending`. `backend/core/sales/views.py:205`, `backend/core/sales/views.py:211`
- Opname: `tugas_import`. `backend/core/opname/views.py:119`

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
