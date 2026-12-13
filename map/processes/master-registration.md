---
type: process
status: verified
verified: 2026-12-13 PENDING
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
2. **One record:** `collection_view` POST → `create_record`. `backend/core/registration/views.py:80`, `backend/core/registration/services.py:368`
3. **Several rows:** `bulk_view` → `prepare_bulk` → `save_rows`. `backend/core/registration/views.py:129`, `backend/core/registration/services.py:438`, `backend/core/registration/services.py:287`
4. **CSV:** `import_view` stores a PendingMasterFile and returns the preview. `backend/core/registration/views.py:167`
5. `confirm_view` re-inspects the stored body, then `save_rows`; the file is deleted. `backend/core/registration/views.py:201`
6. `errors_view` returns the CSV with errors. `backend/core/registration/views.py:214`
7. Core: `validate_batch` → `_insert` in one transaction. `backend/core/registration/services.py:52`, `backend/core/registration/services.py:205`
9. **One PIC per row (owner, 2026-12-13).** A supplier or customer must always have at least one PIC. The form already required one (`create_record`). The CSV and Add Many rows of Supplier and Customer now carry one PIC each as `pic_nama` (required), `pic_jabatan`, `pic_no_hp`, `pic_email`, `pic_aktif` (`Spec.pic_child`, `csv_spec`); `validate_rows` checks the master and its PIC together and `_save_with_pic` makes that PIC the default. So there is no separate Supplier PIC or Customer PIC upload in the UI any more; more PICs are added on the detail page. A PIC cannot be moved to another parent (its parent column is `locked_after_create`), and PICs have no delete. `backend/core/registration/registry.py:278`, `backend/core/registration/registry.py:290`, `backend/core/registration/services.py:240`, `backend/core/registration/services.py:265`
8. Edit: `detail_view` → `update_record`; a RAK holding stock cannot be deactivated. `backend/core/registration/views.py:114`, `backend/core/registration/services.py:478`

## If you change this

- **Hits:** `test_registration.py`; `CsvImportModal.tsx`, `MasterFormPage.tsx`, `MasterListPage.tsx`; `seed_test_data`; Supplier and Customer CSV files made from an older template (no `pic_nama` column: refused)
- **Does not hit:** documents or stock; registering a barang or lokasi creates no Stock

## Surfaces

| Surface | Role |
|---|---|
| Sidebar Master dropdown (since 2026-12-12): Supplier, Customer, Barang, Stock Lokasi, Konsinyasi Lokasi, Online Store | start it |
| Master list toolbar: Create, Download Template, Upload CSV (and for Customer: Download / Upload Lokasi Customer); no button highlighted (owner, 2026-12-13) | start it |

## See

- Objects: [master-registry](../objects/platform/master-registry.md), [pending-master-file](../objects/platform/pending-master-file.md)
- Spec (removed, in git): `git show 07c6a30:docs/master-registration.md`
- Source: [services.py](../../backend/core/registration/services.py)
