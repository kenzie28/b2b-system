---
type: process
status: verified
verified: 2026-12-17 PENDING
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
2. **One record:** `collection_view` POST → `create_record`. `backend/core/registration/views.py:67`, `backend/core/registration/records.py:153`
3. **Several rows:** `bulk_view` → `prepare_bulk` → `save_rows`. `backend/core/registration/views.py:122`, `backend/core/registration/records.py:224`, `backend/core/registration/records.py:72`
4. **CSV:** `import_view` stores a PendingMasterFile and returns the preview. `backend/core/registration/views.py:156`
5. `confirm_view` re-inspects the stored body, then `save_rows`; the file is deleted. `backend/core/registration/views.py:185`
6. `errors_view` returns the CSV with errors. `backend/core/registration/views.py:200`
7. Core: `validate_batch` → `_insert` in one transaction. `backend/core/registration/validation.py:94`, `backend/core/registration/records.py:37`
8. Edit: `detail_view` → `update_record`; a RAK holding stock cannot be deactivated, and a RAK on the [Denah Gudang](../objects/gudang/denah-gudang.md) cannot change tipe. `backend/core/registration/views.py:101`, `backend/core/registration/records.py:264`, `backend/core/registration/records.py:352`
9. **One PIC per row (owner, 2026-12-13).** A supplier or customer must always have at least one PIC. The form already required one (`create_record`). The CSV and Add Many rows of Supplier and Customer now carry one PIC each as `pic_nama` (required), `pic_jabatan`, `pic_no_hp`, `pic_email`, `pic_aktif` (`Spec.pic_child`, `csv_spec`); `validate_rows` checks the master and its PIC together and `_save_with_pic` makes that PIC the default. So there is no separate Supplier PIC or Customer PIC upload in the UI any more; more PICs are added on the detail page. A PIC cannot be moved to another parent (its parent column is `locked_after_create`), and PICs have no delete. `backend/core/registration/registry.py:315`, `backend/core/registration/registry.py:327`, `backend/core/registration/validation.py:283`, `backend/core/registration/records.py:50`
10. **Children from their parent's page only (owner, 2026-12-13).** Opening a supplier shows tabs Detail and PIC; a customer shows Detail, PIC and Lokasi (`Spec.tab_label`). Each PIC / Lokasi tab has Add and, right next to it, Upload CSV (the full upload window, laid out like the order uploads since 2026-12-13: an example sheet with the rules built from the columns (`admin-frontend/src/masters/csvExamples.ts`), a drop box, Download Template, row errors, preview, Download Errors, Confirm, Cancel). That CSV has no parent column: routes under `<master>/<id>/<pics|lokasi>/` fill in the parent (`_target`, `_file_spec`, `_scoped`), and a pending file is kept apart per parent (`<child>@<id>`). Children have no CSV routes or buttons anywhere else; the master list only uploads its own CSV. The Lokasi Reference download was removed; a lokasi id is on the customer's Lokasi tab. Supplier has no Lokasi table, so no Lokasi tab. `backend/core/registration/views.py:45`, `backend/core/registration/csv_files.py:27`, `backend/core/registration/csv_files.py:33`, `backend/core/registration/urls.py:45`

11. **Kemasan (owner, 2026-12-17).** Opening a barang shows tabs Detail and Kemasan; the New Barang form can add tiers too. A tier is a satuan and its isi in base units; the table adds Rincian (BOX 120 = "10 PACK"). Add and Upload CSV (columns satuan, isi) work like the other child tabs. Clicking a row edits it, and its window has Delete: a tier is the only master row that can be deleted. `_check_kemasan` refuses a tier whose isi is not a multiple of the next smaller tier's (or does not divide the next larger one), a satuan or isi used twice on one barang, or the barang's own base unit; it reads the base unit from the barang being created in the same request (`parent_values`). Editing a barang's satuan to one of its tier names is refused. See [barang](../objects/masters/barang.md) for why. `backend/core/registration/validation.py:30`, `backend/core/registration/validation.py:210`, `backend/core/registration/views.py:101`

## If you change this

- **Hits:** `test_registration.py`; `CsvImportModal.tsx`, `MasterFormPage.tsx`, `MasterListPage.tsx`, `MasterDetailPage.tsx` (child tabs, Kemasan Delete), `csvExamples.ts`; `seed_test_data`; Supplier and Customer CSV files made from an older template (no `pic_nama` column: refused)
- **Does not hit:** documents or stock; registering a barang or lokasi creates no Stock

## Surfaces

| Surface | Role |
|---|---|
| Sidebar Master dropdown (since 2026-12-12): Supplier, Customer, Barang, Stock Lokasi, Konsinyasi Lokasi, Online Store | start it |
| Master list toolbar: Create, Download Template, Upload CSV; no button highlighted (owner, 2026-12-13) | start it |
| PIC tab: Default column; Make Default sets the parent's `default_pic` (moved off the Detail tab, owner 2026-12-13) | write |
| Supplier detail tabs Detail, PIC; Customer detail tabs Detail, PIC, Lokasi; Barang detail tabs Detail, Kemasan; each child tab: Add, Upload CSV (for that parent); Kemasan rows also Delete | start it |

## See

- Objects: [master-registry](../objects/platform/master-registry.md), [pending-master-file](../objects/platform/pending-master-file.md)
- Spec (removed, in git): `git show 07c6a30:docs/master-registration.md`
- Source: [validation.py](../../backend/core/registration/validation.py), [records.py](../../backend/core/registration/records.py), [csv_files.py](../../backend/core/registration/csv_files.py), [serialize.py](../../backend/core/registration/serialize.py)
