---
type: process
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
universe: live
description: manage.py seed_test_data [--reset] - inserts fixed sample masters through the registration services
consumes: [../objects/platform/master-registry.md]
produces: [../objects/masters/supplier.md, ../objects/masters/customer.md, ../objects/masters/barang.md, ../objects/masters/lokasi-stock.md, ../objects/masters/online-store.md]
---

# Seed test data

Loads a fixed set of sample masters into the local database for development and testing.

## Input → Movement → Output

The input is constants in the command. Each sample row goes through `create_record` / `save_rows`, so it passes the same validation as the UI; existing ids are skipped. The output is sample suppliers, customers, barang, lokasi and stores. `--reset` deletes those ids first.

## Why this shape

Seeding through the services, not the ORM, keeps sample data valid when the rules change: a broken rule fails the seed.

## Steps

1. Run `./dev.sh` or `./test.sh --seed` → `python3 manage.py seed_test_data`. `dev.sh:98`
2. `handle` → ensure_supplier / ensure_customer / ensure_toko / ensure_simple. `backend/core/management/commands/seed_test_data.py:152`
3. `insert` / `insert_rows` → registration services. `backend/core/management/commands/seed_test_data.py:237`
4. `--reset` clears default_pic first, then deletes in dependency order. `backend/core/management/commands/seed_test_data.py:257`

## If you change this

- **Hits:** `test.sh` reset id list (comment at top); `test_seed.py`
- **Does not hit:** the Docker MySQL database. Seeding writes the local SQLite only

## Surfaces

| Surface | Role |
|---|---|
| developer | runs it |

## See

- Source: [seed_test_data.py](../../backend/core/management/commands/seed_test_data.py)
