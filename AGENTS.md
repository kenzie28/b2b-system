# b2b-system

A B2B inventory system for purchasing, sales and stock. It has a Django API (`backend/`), a React admin UI (`admin-frontend/`), a phone app for gudang workers (`warehouse-frontend/`) and a Docker deploy (`docker/`). Sign-in goes through the separate HRD service.

## Where things live

| Path | What it holds |
|---|---|
| `backend/core/models/` | every table, one file per map cluster: `masters`, `documents` (ReferenceDocument and the header bases), `inbound`, `outbound`, `retur`, `stock`, `gudang`, `system` |
| `backend/core/registration/` | the master-data API (forms, bulk entry, CSV import): `registry`, `parsing`, `validation`, `records`, `csv_files`, `serialize` |
| `backend/core/purchasing/`, `sales/`, `retur/`, `gudang/`, `opname/` | the flows: Pembelian, Penjualan, Retur, warehouse, Opname |
| `backend/core/stock.py`, `errors.py` | the stock posting layer every flow uses; `PostError` |
| `backend/core/api.py` | what every view shares: the `admin_api` decorator, paging, CSV replies, uploads and pending CSV files |
| `backend/core/warehouse/`, `sales/picking.py`, `sales/checking.py`, `retur/counting.py` | the warehouse app's API: its sign-in, Picker, Checker, Retur |
| `backend/core/views.py`, `hrd.py`, `access.py` | sign-in, session, password change through HRD; who may sign in to which app and use which module |
| `backend/core/tests/` | the Django tests |
| `admin-frontend/src/` | admin UI. Master screens are generated from `/api/masters/schema/`. `api/` is the shared HTTP client, `components/` what several screens share |
| `warehouse-frontend/src/` | warehouse app for old, slow phones: Preact, no UI library, ES2017 output; barcode camera (`scanner.ts`) |
| `map/` | the System map: one card per model and flow |
| `docker/` | build, deploy, compose (MySQL, Redis, Celery) |

## Route by task

| If you are | Go to |
|---|---|
| orienting, or asking "what is X" | [map/AGENTS.md](map/AGENTS.md) |
| about to change a model, rule, flow or screen | [map/effects/CONTEXT.md](map/effects/CONTEXT.md) |
| checking a business rule | the code and its tests own behaviour; map cards explain why. The old prose spec is in git: `git show 07c6a30:docs/penjualan-flow.md` (and the other `docs/*.md`). If the map and code disagree, say so and ask |

## Commands (run from the repo root)

- `./dev.sh` runs migrate, seed and starts the API on :8040, the admin UI on :5140 and the warehouse app on :5141. If HRD is down it starts a sign-in stand-in.
- `./seed-test.py` always deletes and rebuilds the local SQLite database with test data for every flow and state; then run `./dev.sh`.
- `./test.sh --check` runs the Django tests and the admin and warehouse typechecks.
- `python -I map/_tools/links.py` checks that every map link resolves.

## Rules

- A change to a model or flow updates its map card in the same change, including the behaviour and the owner's decisions behind it.
- A card is `verified` only with a date, a commit and citations.
