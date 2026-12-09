---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/masters.py:11
description: Supplier (4-char id) and SupplierPIC; default_pic must belong to the supplier
---

# Supplier and SupplierPIC

A vendor that PO's are raised against, with its contact people. Code: `Supplier`, `SupplierPIC`.

## Why this shape

The id is a 4-character business code the operator types, not an auto-increment, because it appears on paper and in other systems. `default_pic` points at a PIC row, but a FK cannot express "owned by this supplier", so `save()` checks it. Registration fills `default_pic` with the first PIC created for a supplier that has none.

## Shape

- `Supplier(Partner)`: id `UpperCaseCharField` 4, `alnum_id(4)`; `default_pic` FK SupplierPIC PROTECT, nullable. `backend/core/models/masters.py:11`
- `save()` rejects a default_pic from another supplier. `backend/core/models/masters.py:26`
- `SupplierPIC(PIC)`: supplier FK PROTECT, related `pics`. `backend/core/models/masters.py:35`
- Registry: `supplier` (children `supplier_pic`), `supplier_pic` (duplicate check on supplier+nama+no_hp). `backend/core/registration/registry.py:105`
- Default-PIC fill on insert: `backend/core/registration/services.py:219`

## Connected to

- **owns:** SupplierPIC
- **owned-by:** none
- **joins:** [barang](barang.md) (`supplier_default`, `supplier_terakhir`, history via BarangSupplier), [purchase-order](../inbound/purchase-order.md)
- **looks-like-but-is-not:** [customer](customer.md), which has the same base but a 6-char id and `limit_kredit`

## If you change this

- **Hits:** `SPECS['supplier']` and `SPECS['supplier_pic']`; `seed_test_data` sample rows; `test_registration.py`; Barang FKs (PROTECT blocks deletes); `docs/master-registration.md`
- **Does not hit:** Customer, which has its own copy of the default-PIC rule (`backend/core/models/masters.py:60`)

## Surfaces

| Surface | Role |
|---|---|
| admin UI Supplier screens | read / write through `/api/masters/suppliers/` |
| PO (spec) | reads |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
- Spec: [master-registration.md](../../../docs/master-registration.md)
