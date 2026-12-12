---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/masters.py:228
description: OnlineStore (2-digit id) on TIKTOK or SHOPEE; OO orders point here
---

# OnlineStore

A marketplace shop. Code: `OnlineStore`, 2-digit id, platform TIKTOK or SHOPEE. Note the field is `name`, not `nama`.

## Why this shape

Online orders have no customer company or ship-to on file; the store is the counterparty. Stock leaving for an OO goes to `OUT01` like any other order.

## Shape

- id `numeric_id(2)`, name, platform. `backend/core/models/masters.py:228`
- OO header FK PROTECT. `backend/core/models/documents.py:468`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [online-order](../outbound/online-order.md)
- **looks-like-but-is-not:** [customer](customer.md)

## If you change this

- **Hits:** `SPECS['online_store']`; OO CSV column `online_store` (`backend/core/sales/orders.py:169`); order list search on store name; seed ids 01, 02
- **Does not hit:** SO / KO / TO

## Surfaces

| Surface | Role |
|---|---|
| admin UI Master → Online store | read / write |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
