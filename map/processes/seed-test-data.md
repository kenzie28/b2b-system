---
type: process
status: verified
verified: 2026-12-11 de84361
universe: live
description: manage.py seed_test_data [--reset]: sample masters through the registration services, then sample stock rows
consumes: [../objects/platform/master-registry.md]
produces: [../objects/masters/supplier.md, ../objects/masters/customer.md, ../objects/masters/barang.md, ../objects/masters/lokasi-stock.md, ../objects/masters/online-store.md, ../objects/stock/stock.md]
---

# Seed test data

Loads fixed sample data into the local database for development and tests.

## Input → Movement → Output

The input is constants in the command. Masters go through `create_record` / `save_rows`, so they pass the same validation as the UI; existing ids are skipped. Sample stock rows are written straight to `Stock` (no StockLog, no document). `--reset` deletes those ids first.

## Why this shape

Seeding masters through the services keeps sample data valid when rules change: a broken rule fails the seed. Note the seed registers a second gudang `GDG02`, which goes against the one-gudang decision (see [lokasi-stock](../objects/masters/lokasi-stock.md)).

## Steps

1. `./dev.sh` or `./test.sh --seed` → `python3 manage.py seed_test_data`. `dev.sh:98`
2. `handle` → suppliers, customers, toko, simple masters. `backend/core/management/commands/seed_test_data.py:167`
3. `insert` / `insert_rows` → registration services. `backend/core/management/commands/seed_test_data.py:262`
4. `ensure_stock` → `Stock.objects.get_or_create`. `backend/core/management/commands/seed_test_data.py:247`
5. `--reset` deletes in dependency order. `backend/core/management/commands/seed_test_data.py:282`

## If you change this

- **Hits:** `test.sh` reset id list (comment at top); `test_seed.py`; the special lokasi ids the code relies on (HIL01, RSK01, DLV01, OUT01, PCK01)
- **Does not hit:** the Docker MySQL database; seeding writes local SQLite only

## Surfaces

| Surface | Role |
|---|---|
| developer | runs it |

## See

- Source: [seed_test_data.py](../../backend/core/management/commands/seed_test_data.py)
