---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/documents.py:593
description: Qty per (barang, lokasi); computer stock = sellable rows minus open claims
---

# Stock

How many of a barang sit at a lokasi. Code: `Stock`. "Computer stock" is the sum over sellable rows (active gudang rows except HIL01/RSK01, and their active rak) minus open claims.

## Why this shape

One row per (barang, lokasi), never negative. Almost every change goes through `post_log`, which writes a [stock-log](stock-log.md) and applies both sides, decrease first, so a shortfall fails before anything increases. Callers first `lock_barang`, which row-locks the Barang and its Stock rows: two posts on one barang run one after the other. `masuk_sejak` records when a row last went from empty to holding qty; on the gudang row it is the Belum di rak age.

**Three writers bypass `post_log`, so they leave no StockLog:**

| Writer | Why | Where |
|---|---|---|
| PB receive and PE increase (`_increase`) | the PB / PE is the trail | `backend/core/purchasing/service.py:428` |
| PE decrease on the gudang row | rak moves are logged, the final decrease is not | `backend/core/purchasing/service.py:479` |
| checkout shortage (`set_stock_qty`) | the [stock-opname](stock-opname.md) row is the trail | `backend/core/sales/fulfillment.py:334` |

## Shape

- barang FK, lokasi FK, qty ≥ 0, update_terakhir, masuk_sejak; unique (barang, lokasi). `backend/core/models/documents.py:593`
- `masuk_sejak` kept in `save()`. `backend/core/models/documents.py:613`
- `lock_barang`. `backend/core/sales/stock.py:60`
- `_change_row`, `post_log`, `set_stock_qty`. `backend/core/sales/stock.py:207`, `backend/core/sales/stock.py:223`, `backend/core/sales/stock.py:249`
- Sellable walk and computer stock. `backend/core/sales/stock.py:110`, `backend/core/sales/stock.py:156`

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md) × [lokasi-stock](../masters/lokasi-stock.md)
- **joins:** [stock-log](stock-log.md), [reservasi](reservasi.md) (claims reduce what is available, not qty)
- **looks-like-but-is-not:** available qty; a claim does not lower `Stock.qty`, it lowers availability

## If you change this

- **Hits:** every stock post (purchasing, sales, gudang, KP); Belum di rak; Stock per lokasi; order list "computer stock"; seed stock rows
- **Does not hit:** [barang](../masters/barang.md) prices

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Stock per lokasi, Belum di rak | read |
| order list / stock check | read (computer stock) |

## See

- Source: [stock.py](../../../backend/core/sales/stock.py)
