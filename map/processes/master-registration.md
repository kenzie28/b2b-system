---
type: process
status: verified
verified: 2026-12-12 fd1504c
universe: live
description: Create/update masters: one record with children, several rows, or CSV upload -> preview -> confirm; all-or-nothing
consumes: [../objects/platform/master-registry.md, ../objects/platform/pending-master-file.md]
produces: [../objects/masters/supplier.md, ../objects/masters/customer.md, ../objects/masters/lokasi-customer.md, ../objects/masters/barang.md, ../objects/masters/lokasi-stock.md, ../objects/masters/online-store.md]
---

# Master registration

An admin creates master rows from one form, a grid of rows, or a CSV. A batch saves fully or writes nothing.

## Input → Movement → Output

The input is raw values keyed by the spec's column names. Each path validates the whole batch against the `Spec` (types, lengths, references, duplicates), then inserts in one transaction. The output is new master rows, or every row and field error with no writes.

## Why this shape

Validating the whole batch first lets the UI show every error at once. Re-validating after an `IntegrityError` turns a race into a readable error instead of a 500.

## Steps

1. The UI loads `/api/masters/schema/` and builds the screens. `admin-frontend/src/masters/schema.tsx`
2. **One record:** `collection_view` POST → `create_record`. `backend/core/registration/views.py:80`, `backend/core/registration/services.py:336`
3. **Several rows:** `bulk_view` → `prepare_bulk` → `save_rows`. `backend/core/registration/views.py:129`, `backend/core/registration/services.py:406`
4. **CSV:** `import_view` stores a PendingMasterFile and returns the preview. `backend/core/registration/views.py:167`
5. `confirm_view` re-inspects the stored body, then `save_rows`; the file is deleted. `backend/core/registration/views.py:201`
6. `errors_view` returns the CSV with errors. `backend/core/registration/views.py:214`
7. Core: `validate_batch` → `_insert` in one transaction. `backend/core/registration/services.py:51`, `backend/core/registration/services.py:242`
8. Edit: `detail_view` → `update_record`; a RAK holding stock cannot be deactivated. `backend/core/registration/views.py:114`, `backend/core/registration/services.py:446`

## If you change this

- **Hits:** `test_registration.py`; `CsvImportModal.tsx`, `MasterFormPage.tsx`, `MasterListPage.tsx`; `seed_test_data`
- **Does not hit:** documents or stock; registering a barang or lokasi creates no Stock

## Surfaces

| Surface | Role |
|---|---|
| Sidebar Master dropdown (since 2026-12-12): Supplier, Customer, Barang, Stock Lokasi, Konsinyasi Lokasi, Online Store | start it |

## See

- Objects: [master-registry](../objects/platform/master-registry.md), [pending-master-file](../objects/platform/pending-master-file.md)
- Spec (removed, in git): `git show 07c6a30:docs/master-registration.md`
- Source: [services.py](../../backend/core/registration/services.py)
