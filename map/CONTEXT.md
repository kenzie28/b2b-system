# How to walk the map

Read only what the task needs: this file, one cluster `_index.md`, then the cards it points to. Never read all of `objects/`.

## Reading order

1. [AGENTS.md](AGENTS.md): glossary and status.
2. For a change: [effects/CONTEXT.md](effects/CONTEXT.md) names the cards to open.
3. For a "what is": `objects/<cluster>/_index.md`, then one card. For "how does X happen": [processes/_index.md](processes/_index.md), then one card.
4. Follow the card's **See** link to source. The source wins over the card.

## Universes

Every card has a `universe:` (closed set in [_meta/schema.md](_meta/schema.md)):

| Universe | Meaning | What to do |
|---|---|---|
| live | wired end to end: a view or command writes it, a screen or user reaches it | implement and cite against it |
| schema-only | table and rules exist and are tested; no screen reaches it yet | build the flow on top of it, following the cards and the old spec in git. No card is schema-only today |
| leftover | still present, no longer the main path | touch only if that path is in scope. No card is leftover today (the purchasing putaway endpoint was removed on 2026-12-18) |
| ghost | named but not wired | do not implement against it. No card is a ghost today |

## Where truth lives

- **Shape** (fields, constraints, save rules): the code. Cite `path:line`.
- **Behaviour** (who does what, in which order, which checks): the code and its tests, explained by the process cards. Owner decisions go on the card they affect. The old prose spec (`docs/*.md`) was removed on 2026-12-11; read it with `git show 07c6a30:docs/<file>.md` when a card points there. `docs/design/` keeps the owner-approved designs that cards cite (Order Ditolak, Reserve stock).
- If code and spec disagree, the card says so under **Why this shape** and the owner decides.

## Keeping it true

- After editing cards: `python -I map/_tools/index.py objects/masters objects/documents objects/inbound objects/outbound objects/stock objects/gudang objects/platform processes`, then `python -I map/_tools/links.py`.
- Outside consumers (deploy hosts, proxies, other services pointing at paths or ports in this repo) go on the card each one lands on, and in [effects/CONTEXT.md](effects/CONTEXT.md#what-points-in-from-outside).
