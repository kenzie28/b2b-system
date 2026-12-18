---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/registration/registry.py:109
description: One Spec per master; drives routes, validation, CSV templates and the generated admin master screens
---

# Master registry (SPECS)

The declarative description of every registrable master. One `Spec` per model, built from `Column`s. Edit this to change what the admin UI shows for masters.

## Why this shape

One table drives URL routes, parsing, validation, duplicate checks, CSV templates and, through `/api/masters/schema/`, the master list / form / detail pages, which the frontend generates. Adding a column needs no React change unless it brings a new column `kind`. Documents do **not** use it: purchasing, sales, gudang and opname each have their own views and CSV specs.

## Shape

- `Column`, `Spec`. `backend/core/registration/registry.py:18`, `backend/core/registration/registry.py:38`
- `SPECS` (supplier, supplier_pic, customer, customer_pic, customer_lokasi, barang, barang_kemasan, lokasi_stock, konsinyasi_lokasi, online_store). `backend/core/registration/registry.py:109`
- `barang_kemasan` (owner, 2026-12-17): a child of barang (tab Kemasan), columns barang, satuan, isi; `read_only=('rincian',)` and `deletable=True`, the only spec that can be deleted (`DELETE` on its detail route; any other spec answers 405). `backend/core/registration/registry.py:224`, `backend/core/registration/views.py:101`
- `MASTER_KEYS`. `backend/core/registration/registry.py:296`
- `pic_child`, `CsvSpec`, `pic_columns`, `csv_spec`: the Supplier / Customer CSV adds `pic_<name>` columns for one required PIC per row. `backend/core/registration/registry.py:303`, `backend/core/registration/registry.py:315`, `backend/core/registration/registry.py:327`
- `parse_column`. Kinds added for Kemasan: `barang` (7-digit id that must exist), `satuan` (text, uppercased), `isi` (whole number 2 to 2147483647). `backend/core/registration/parsing.py:109`, `backend/core/registration/parsing.py:127`, `backend/core/registration/parsing.py:138`, `backend/core/registration/parsing.py:142`
- Schema payload (with `csv_columns`, and `tab_label`, `read_only` and `deletable` per child). `backend/core/registration/serialize.py:97`

## Connected to

- **owns:** nothing stored
- **owned-by:** none
- **joins:** every [masters](../masters/_index.md) card; [pending-master-file](pending-master-file.md)
- **looks-like-but-is-not:** DRF serializers or the sales `FileSpec` (`backend/core/sales/csv_import.py:30`)

## If you change this

- **Hits:** master API routes; `parsing.py` for a new kind; `admin-frontend/src/masters/fields.tsx`; `test_registration.py`; seed command; CSV templates users already downloaded
- **Does not hit:** document APIs

## Surfaces

| Surface | Role |
|---|---|
| `/api/masters/schema/` → admin UI | read |
| seed command | read |

## See

- Source: [registry.py](../../../backend/core/registration/registry.py)
