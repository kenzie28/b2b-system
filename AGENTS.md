# b2b-system

A B2B inventory system for purchasing, sales and stock. It has a Django API (`backend/`), a React admin UI (`admin-frontend/`) and a Docker deploy (`docker/`). Sign-in goes through the separate HRD service.

## Where things live

| Path | What it holds |
|---|---|
| `backend/core/models/` | every table: masters, documents, stock, gudang |
| `backend/core/registration/` | the master-data API (forms, bulk entry, CSV import) |
| `backend/core/purchasing/`, `sales/`, `gudang/`, `opname/` | the flows: Pembelian, Penjualan, warehouse, Opname |
| `backend/core/views.py`, `hrd.py` | sign-in, session, password change through HRD |
| `admin-frontend/src/` | admin UI. Master screens are generated from `/api/masters/schema/` |
| `docs/` | the spec: domain model and the flows |
| `map/` | the System map: one card per model and flow |
| `docker/` | build, deploy, compose (MySQL, Redis, Celery) |
| root `*.pdf` | generated from `docs/*.md` by `./md-to-pdf.sh`. Never edit them |

## Route by task

| If you are | Go to |
|---|---|
| orienting, or asking "what is X" | [map/AGENTS.md](map/AGENTS.md) |
| about to change a model, rule, flow or screen | [map/effects/CONTEXT.md](map/effects/CONTEXT.md) |
| checking a business rule | `docs/` owns behaviour; code owns shape. If they disagree, say so and ask |

## Commands (run from the repo root)

- `./dev.sh` runs migrate, seed and starts the API on :8040 and the UI on :5140. If HRD is down it starts a sign-in stand-in.
- `./seed-test.py --fresh` rebuilds the local SQLite database with test data for every flow and state; then run `./dev.sh`.
- `./test.sh --check` runs the Django tests and the admin typecheck.
- `./md-to-pdf.sh` rebuilds the root PDFs after a `docs/` edit.
- `python -I map/_tools/links.py` checks that every map link resolves.

## Rules

- A change to a model or flow updates its map card in the same change, plus the spec in `docs/` if behaviour moved.
- A card is `verified` only with a date, a commit and citations.
