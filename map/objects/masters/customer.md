---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/masters.py:43
description: Customer (6-char id, limit_kredit) and CustomerPIC
---

# Customer and CustomerPIC

A buyer: the company that SO, KO and TO orders are for. Code: `Customer`, `CustomerPIC`.

## Why this shape

Same Partner base and default_pic ownership check as [supplier](supplier.md). Orders do not point at the customer directly; they point at a [lokasi-customer](lokasi-customer.md), because one customer has many stores and ship-to addresses. `limit_kredit` is stored but no flow reads it today.

## Shape

- id `UpperCaseCharField` 6, `alnum_id(6)`; `limit_kredit` money. `backend/core/models/masters.py:43`
- default_pic ownership check in `save()`. `backend/core/models/masters.py:59`
- `CustomerPIC` FK customer PROTECT. `backend/core/models/masters.py:68`
- Registry specs `customer`, `customer_pic`, `customer_lokasi` (child). `backend/core/registration/registry.py:100`

## Connected to

- **owns:** CustomerPIC, [lokasi-customer](lokasi-customer.md)
- **owned-by:** none
- **joins:** [outbound-orders](../outbound/outbound-orders.md) through lokasi-customer
- **looks-like-but-is-not:** [online-store](online-store.md); OO orders have no customer

## If you change this

- **Hits:** `SPECS['customer']`; order list search on customer nama (`backend/core/sales/views.py:73`); order summary `customer_nama`; seed ids CUST01, CUST02
- **Does not hit:** OnlineOrder

## Surfaces

| Surface | Role |
|---|---|
| admin UI Master → Customer | read / write |
| Penjualan order screens | read |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
