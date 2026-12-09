---
type: object
cluster: stock
universe: schema-only
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/documents.py:594
description: Stock - on-hand qty per (barang, lokasi), never negative; the number every flow reads and writes
---

# Stock

On-hand quantity of one barang at one lokasi. This is the "computer stock" the spec checks before reserving.

## Why this shape

There is one row per (barang, lokasi) with qty ≥ 0 at the DB level, so an over-draw fails the transaction instead of going negative. Computer stock is the gudang row plus active RAK rows minus open claims. Reserved, packed and on-truck quantities are separate lokasi rows or claims, not columns here. `update_terakhir` is a **date** set by the flow, not an auto timestamp.

## Shape

- barang FK, lokasi FK, qty ≥ 0 default 0, update_terakhir date. Unique (barang, lokasi). `backend/core/models/documents.py:594`
- No save override. Rows are created on first movement into a lokasi (spec)

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [barang](../masters/barang.md), [lokasi-stock](../masters/lokasi-stock.md); written by PB/PE, [barang-pindah](barang-pindah.md), checkout/load/DE (spec); read by [reservasi](reservasi.md) checks
- **looks-like-but-is-not:** [stock-log](stock-log.md), the history. Stock is the balance and the log does not recompute it

## If you change this

- **Hits:** every stock-moving step in `docs/pembelian-flow.md` "Stock" / "Putaway" and `docs/penjualan-flow.md` "Lokasi" / "Stock check" / "Checkout"; [stock-opname](stock-opname.md) (`qty_komputer`)
- **Does not hit:** Barang. There is no total qty column on Barang

## Surfaces

| Surface | Role |
|---|---|
| stock flows | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [document-flow.md](../../../docs/document-flow.md), "Stock"
