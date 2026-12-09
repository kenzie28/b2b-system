# b2b-system

A B2B inventory system for purchasing, sales and stock. It has a Django API (`backend/`), a React admin UI (`admin-frontend/`) and a Docker deploy (`docker/`). Sign-in goes through the separate HRD service.

## Where things live

| Path | What it holds |
|---|---|
| `backend/core/models/` | every table: masters, documents, stock |
| `backend/core/registration/` | the master-data API (forms, bulk entry, CSV import) |
| `backend/core/views.py`, `hrd.py` | sign-in, session, password change through HRD |
| `admin-frontend/src/` | admin UI. Master screens are generated from `/api/masters/schema/` |
| `docs/` | the spec: domain model and the four flows (drafts; they say what *will* be built) |
| `map/` | the System map: one card per model and flow, plus a "what does a change hit" index |
| `docker/` | build, deploy, compose (MySQL, Redis, Celery) |
| root `*.pdf` | generated from `docs/*.md` by `./md-to-pdf.sh`. Never edit them |

## Route by task

| If you are | Go to |
|---|---|
| orienting, or asking "what is X" | [map/AGENTS.md](map/AGENTS.md) |
| about to change a model, rule or screen | [map/effects/CONTEXT.md](map/effects/CONTEXT.md) |
| building a flow that is only a spec today (purchasing, sales, stock) | [map/effects/CONTEXT.md](map/effects/CONTEXT.md), "Building next" |
| checking a business rule | `docs/` owns behaviour; code owns shape. If they disagree, say so and ask |

## Commands (run from the repo root)

- `./dev.sh` runs migrate, seed and starts the API on :8040 and the UI on :5140. If HRD is down it starts a sign-in stand-in.
- `./test.sh --check` runs the Django tests and the admin typecheck.
- `./md-to-pdf.sh` rebuilds the root PDFs after a `docs/` edit.
- `python -I map/_tools/links.py` checks that every map link resolves.

## Rules

- A change to a model or flow updates its map card in the same change, plus the spec in `docs/` if behaviour moved.
- A card is `verified` only with a date, a commit and citations.
