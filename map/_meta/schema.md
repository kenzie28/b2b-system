# Map schema

The closed set of card types and fields. Files are kebab-case slugs of the code name (`purchase-order.md`).

## Types

| type | One card per | Lives in |
|---|---|---|
| object | model, or one model family that is always edited together (header + its detail lines) | `objects/<cluster>/` |
| process | a flow that actually runs | `processes/` |

## Frontmatter

| Field | Values |
|---|---|
| `type` | object, process |
| `cluster` | masters, documents, inbound, outbound, retur, stock, gudang, platform (objects only) |
| `universe` | live, schema-only, leftover, ghost |
| `status` | stub, verified, stale |
| `verified` | date + commit, e.g. `2026-12-11 de84361`. Required when status is verified |
| `entity` | owning file, repo-root relative, with line |
| `description` | one line; `index.py` shows it |
| `consumes` / `produces` | links to object cards (processes only) |

## Why a fourth universe

`schema-only` breaks the three-universe default on purpose: a table that is migrated and tested, and is the intended base for a flow that is planned, but that no screen reaches yet. Ghost would tell agents not to build on it; live would hide that the flow is missing. On main most tables are live; `schema-only` is kept for the few that are not.
