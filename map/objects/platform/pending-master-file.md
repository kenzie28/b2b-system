---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/imports.py:6
description: PendingMasterFile - one uploaded CSV per (user, master) held between preview and confirm
---

# PendingMasterFile

An uploaded master CSV, held between preview and confirm. It is not a master row.

## Why this shape

Confirm re-reads the stored body instead of trusting a second upload, so what the user previewed is exactly what gets inserted. There is one per (user, model_key): a new upload replaces the old one.

## Shape

- user FK CASCADE, model_key, body text, created_at; unique (user, model_key). `backend/core/models/imports.py:6`
- Written by `import_view`, consumed by `confirm_view` and `errors_view`. `backend/core/registration/views.py:167`
- Upload cap 32 MiB. `backend/core/registration/views.py:32`

## Connected to

- **owns:** none
- **owned-by:** the signed-in user ([hrd-session](hrd-session.md))
- **joins:** [master-registry](master-registry.md) (model_key = spec key)
- **looks-like-but-is-not:** an import log; it is deleted on a successful confirm

## If you change this

- **Hits:** CSV import screens (`admin-frontend/src/masters/CsvImportModal.tsx`)
- **Does not hit:** the masters themselves until confirm

## Surfaces

| Surface | Role |
|---|---|
| CSV import modal | write / confirm / download errors |

## See

- Source: [imports.py](../../../backend/core/models/imports.py)
