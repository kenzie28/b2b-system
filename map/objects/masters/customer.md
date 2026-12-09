---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/masters.py:44
description: Customer (6-char id, limit_kredit) and CustomerPIC; default_pic must belong to the customer
---

# Customer and CustomerPIC

A buyer, with its credit limit and contact people. Code: `Customer`, `CustomerPIC`. `Customer.alamat` is "Alamat PT".

## Why this shape

Same pattern as [supplier](supplier.md): an operator-typed id and a default PIC that `save()` checks for ownership. Outbound orders do not point at Customer. They point at a [lokasi-customer](lokasi-customer.md) and pick an address kind, so one customer can have many delivery points.

## Shape

- `Customer(Partner)`: id 6, `alnum_id(6)`; `limit_kredit` money; `default_pic` FK CustomerPIC. `backend/core/models/masters.py:44`
- `save()` ownership check. `backend/core/models/masters.py:60`
- `CustomerPIC(PIC)`: customer FK PROTECT, related `pics`. `backend/core/models/masters.py:69`
- Registry: `customer` (children `customer_pic`, `customer_lokasi`), `customer_pic`. `backend/core/registration/registry.py:129`

## Connected to

- **owns:** CustomerPIC, [lokasi-customer](lokasi-customer.md)
- **owned-by:** none
- **joins:** outbound orders through LokasiCustomer only
- **looks-like-but-is-not:** [supplier](supplier.md)

## If you change this

- **Hits:** `SPECS['customer']`, `SPECS['customer_pic']`; the customer form's nested PIC/lokasi children (`_split_children`, `backend/core/registration/services.py:250`); seed; tests; `docs/master-registration.md`
- **Does not hit:** outbound order tables. They reference LokasiCustomer, not Customer. `limit_kredit` is stored but no code checks it yet

## Surfaces

| Surface | Role |
|---|---|
| admin UI Customer screens | read / write |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
- Spec: [master-registration.md](../../../docs/master-registration.md)
