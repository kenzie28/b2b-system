---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-13 PENDING
entity: backend/core/models/masters.py:10
description: Supplier (4-char id) and SupplierPIC; default_pic must belong to the supplier
---

# Supplier and SupplierPIC

A vendor that purchase orders go to. Code: `Supplier`, `SupplierPIC`.

## Why this shape

`default_pic` points at a PIC row, but the PIC row points back at the supplier, so the FK cannot be required at create time. `save()` checks instead that the chosen PIC belongs to this supplier. Everything that references a supplier uses PROTECT: a supplier with a PO or a barang can never be deleted, only set `aktif = False`.

## Shape

- id `UpperCaseCharField` 4, `alnum_id(4)`; Partner fields (nama, npwp, alamat, termin_hari, aktif …). `backend/core/models/masters.py:10`, `backend/core/models/base.py:47`
- default_pic FK nullable + ownership check in `save()`. `backend/core/models/masters.py:12`, `backend/core/models/masters.py:25`
- `SupplierPIC` FK supplier PROTECT, `related_name='pics'`. `backend/core/models/masters.py:34`
- Registry specs `supplier`, `supplier_pic`. `backend/core/registration/registry.py:104`
- At least one PIC (owner, 2026-12-13): the form, Add Many and CSV each create one with the supplier (CSV `pic_*` columns), it becomes `default_pic`; a PIC cannot move to another supplier. Enforced in registration, not in the model. `backend/core/registration/services.py:240`, `backend/core/registration/services.py:265`, [master-registration](../../processes/master-registration.md)

## Connected to

- **owns:** SupplierPIC rows
- **owned-by:** none
- **joins:** [barang](barang.md) (supplier_default, supplier_terakhir, BarangSupplier); [purchase-order](../inbound/purchase-order.md)
- **looks-like-but-is-not:** [customer](customer.md); same Partner base, different id length and no limit_kredit

## If you change this

- **Hits:** `SPECS['supplier']` and `SPECS['supplier_pic']`; purchasing supplier lookup (`backend/core/purchasing/views.py:108`); `last_buy_price` (`backend/core/purchasing/service.py:112`); seed ids SUP1, SUP2, OFF1
- **Does not hit:** stock. A supplier owns no quantity

## Surfaces

| Surface | Role |
|---|---|
| admin UI Master → Supplier (detail tabs Detail, PIC; PIC tab: Add, Upload CSV, Default / Make Default) | read / write |
| Pembelian PO form | reads (lookup) |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
