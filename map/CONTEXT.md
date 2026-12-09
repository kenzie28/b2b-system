# How to walk the map

Read only what the task needs: this file, one cluster `_index.md`, then the cards it points to. Never read all of `objects/`.

## Reading order

1. [AGENTS.md](AGENTS.md): glossary and status.
2. For a change: [effects/CONTEXT.md](effects/CONTEXT.md) names the cards to open.
3. For a "what is": `objects/<cluster>/_index.md`, then one card.
4. Follow the card's **See** link to source. The source wins over the card.

## Universes

Every card has a `universe:` (closed set in [_meta/schema.md](_meta/schema.md)):

| Universe | Meaning | What to do |
|---|---|---|
| live | wired end to end: a view or command writes it, a screen or user reaches it | implement and cite against it |
| schema-only | the table, constraints and model rules exist and `test_domain.py` covers them. No service, view or screen writes it yet | build the flow on top of it, following the spec in `docs/` |
| leftover | still present, no longer the main path | none today |
| ghost | named but not wired | none today; "surat jalan" in the spec has no model |

## Where truth lives

- **Shape** (fields, constraints, save rules): the code. Cite `path:line`.
- **Behaviour** (who does what, in which order, which checks): `docs/*.md`. Cards link to the doc section; they never copy it.
- If code and spec disagree, the card says so under **Why this shape** and the owner decides.

## Keeping it true

- After editing cards: `python -I map/_tools/index.py objects/masters objects/documents objects/inbound objects/outbound objects/stock objects/platform processes`, then `python -I map/_tools/links.py`.
- When a schema-only flow is built: flip its cards to `live` and add a process card.
- Outside consumers (CI, deploy hosts, other services pointing at paths in this repo) are not recorded yet. The owner deferred this on 2026-12-09; add them to the card each one lands on once deployment exists.
