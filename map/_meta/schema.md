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
| `cluster` | masters, documents, inbound, outbound, stock, platform (objects only) |
| `universe` | live, schema-only, leftover, ghost |
| `status` | stub, verified, stale |
| `verified` | `2026-12-09 df8dc4a` (date + commit). Required when status is verified |
| `entity` | owning file, repo-root relative, with line |
| `description` | one line; `index.py` shows it |
| `consumes` / `produces` | links to object cards (processes only) |

## Why a fourth universe

`schema-only` breaks the three-universe default on purpose. The document and stock tables are neither live (nothing writes them) nor ghost (they are migrated and tested, and they are the intended base for the next flows). Calling them ghost would tell agents not to build on them; calling them live would hide that no flow exists.
