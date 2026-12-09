---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/masters.py:231
description: OnlineStore (2-digit id) on TIKTOK or SHOPEE; online orders point here
---

# OnlineStore

A marketplace shop. Code: `OnlineStore`. Note that the field is `name`, not `nama` like every other master.

## Why this shape

Online orders have no customer or lokasi customer, so the store itself is the counterparty. The platform is a closed choice so reports can split by marketplace.

## Shape

- id CharField 2 `numeric_id(2)`; name; platform TIKTOK / SHOPEE. `backend/core/models/masters.py:231`
- Registry `online_store`. `backend/core/registration/registry.py:234`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [online-order](../outbound/online-order.md)
- **looks-like-but-is-not:** [customer](customer.md)

## If you change this

- **Hits:** `Platform` choices (migration + registry choices); OnlineOrder FK; seed ids 01, 02
- **Does not hit:** outbound-orders, which use LokasiCustomer

## Surfaces

| Surface | Role |
|---|---|
| admin UI Online store screens | read / write |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
