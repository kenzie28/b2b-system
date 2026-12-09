---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/registration/registry.py:104
description: SPECS - one Spec per master (columns, kinds, children, search, filters); drives API routes, validation, CSV templates and the admin UI
---

# Master registry (SPECS)

The declarative description of every registrable master. One `Spec` per model, built from `Column`s. **This is the file to edit to change what the admin UI shows for masters.**

## Why this shape

One table drives everything: URL routes, parsing, validation, duplicate checks, CSV templates, and through `/api/masters/schema/` the whole admin UI. The frontend generates master list, form and detail pages from the schema, so adding a column needs no React change unless it introduces a new column `kind`.

## Shape

- `Column` (kind, required, length, default, choices, immutable, locked_after_create …). `backend/core/registration/registry.py:16`
- `Spec` (key, path, model, columns, parent_field, children, duplicate_fields, search, filters, read_only). `backend/core/registration/registry.py:36`
- `SPECS` for supplier, supplier_pic, customer, customer_pic, customer_lokasi, barang, lokasi_stock, online_store. `backend/core/registration/registry.py:104`
- `MASTER_KEYS` (top-level screens). `backend/core/registration/registry.py:249`
- Routes generated per spec. `backend/core/registration/urls.py`
- Column kinds parsed in `parse_column`. `backend/core/registration/parsing.py:106`
- Schema payload. `backend/core/registration/services.py:645`

## Connected to

- **owns:** nothing stored
- **owned-by:** none
- **joins:** every [masters](../masters/_index.md) card; [master-registration](../../processes/master-registration.md); [seed-test-data](../../processes/seed-test-data.md)
- **looks-like-but-is-not:** Django forms or DRF serializers; neither is used for masters

## If you change this

- **Hits:** API routes; `parsing.py` (a new kind); `admin-frontend/src/masters/fields.tsx` (a new kind's input); `test_registration.py`; seed command; CSV templates users already downloaded
- **Does not hit:** document models. Documents have no registry and will need their own API

## Surfaces

| Surface | Role |
|---|---|
| `/api/masters/schema/` → admin UI | read |
| seed command | read |

## See

- Source: [registry.py](../../../backend/core/registration/registry.py)
