---
type: process
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
universe: live
description: Create/update masters three ways - one record (with nested children), several rows (bulk), CSV upload -> preview -> confirm; all-or-nothing
consumes: [../objects/platform/master-registry.md, ../objects/platform/pending-master-file.md]
produces: [../objects/masters/supplier.md, ../objects/masters/customer.md, ../objects/masters/lokasi-customer.md, ../objects/masters/barang.md, ../objects/masters/lokasi-stock.md, ../objects/masters/online-store.md]
---

# Master registration

An operator creates master rows from one form, a grid of rows, or a CSV. A batch either saves fully or writes nothing.

## Input → Movement → Output

The input is raw values keyed by the spec's column names. Each path parses and validates the whole batch against the `Spec` (types, lengths, references, duplicates), then inserts inside one transaction. The output is new master rows, or a list of row and field errors and no writes.

## Why this shape

Validating the whole batch before inserting is what lets the UI show every error at once. Re-validating after an `IntegrityError` turns a race into a readable error instead of a 500.

## Steps

1. The UI loads `/api/masters/schema/` and renders the screens from it. `admin-frontend/src/masters/schema.tsx`
2. **One record:** `collection_view` POST → `create_record` (parent + nested PIC/lokasi, first PIC becomes default). `backend/core/registration/views.py:80`, `backend/core/registration/services.py:291`
3. **Several rows:** `bulk_view` → `prepare_bulk` → `save_rows`. `backend/core/registration/views.py:129`
4. **CSV:** `import_view` decodes and stores a `PendingMasterFile`, then returns `inspect_csv` (preview + errors). `backend/core/registration/views.py:167`
5. `confirm_view` → `confirm_csv` re-inspects the stored body, then `save_rows`; the pending file is deleted on success. `backend/core/registration/views.py:201`
6. `errors_view` returns the CSV annotated with errors. `backend/core/registration/views.py:214`
7. Shared core: `validate_batch` → `_insert` in `transaction.atomic`. `backend/core/registration/services.py:53`, `:219`
8. Edit: `detail_view` → `update_record` (immutable ids, `locked_after_create`). `backend/core/registration/services.py:411`

## If you change this

- **Hits:** `test_registration.py`; `CsvImportModal.tsx`, `MasterFormPage.tsx`, `MasterListPage.tsx`; `seed_test_data` (uses `create_record` / `save_rows`)
- **Does not hit:** documents or stock. Registration rejects SR/BR/RP/BP files and creates no Stock

## Surfaces

| Surface | Role |
|---|---|
| admin UI master screens | start it |

## See

- Objects: [master-registry](../objects/platform/master-registry.md), [pending-master-file](../objects/platform/pending-master-file.md)
- Spec: [master-registration.md](../../docs/master-registration.md)
- Source: [services.py](../../backend/core/registration/services.py)
