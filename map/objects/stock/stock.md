---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/stock.py:18
description: Qty per (barang, lokasi); computer stock = rows on lokasi_available_stock() minus open claims
---

# Stock

How many of a barang sit at a lokasi. Code: `Stock`. "Computer stock" is the sum over the rows on `lokasi_available_stock()` (renamed from `sellable_walk`, 2026-12-12: the active rak in id order, then the lantai `settings.GUDANG_ID`) minus open claims. It is what an order line's `qty_komputer` snapshots at allocation, and claims are taken along the same list, first rak first. Rusak and hilang stock is on no row: see [barang-rusak-hilang](barang-rusak-hilang.md).

## Why this shape

One row per (barang, lokasi), never negative. Almost every change goes through `post_log`, which writes a [stock-log](stock-log.md) and applies both sides, decrease first, so a shortfall fails before anything increases. Callers first `lock_barang`, which row-locks the Barang and its Stock rows: two posts on one barang run one after the other. `masuk_sejak` records when a row last went from empty to holding qty; on the lantai it is the Belum di rak age.

**These writers bypass `post_log`, so they leave no StockLog:**

| Writer | Why | Where |
|---|---|---|
| PB receive and PE increase (`_increase`) | the PB / PE is the trail | `backend/core/purchasing/service.py:417` |
| PE decrease on the lantai | rak moves are logged, the final decrease is not | `backend/core/purchasing/service.py:468` |
| `write_off`: mark / kembali rusak or hilang, picker, checker and opname shortages (BH) and the checker's found-again kembali, DE Barang Rusak (BR) | the BR / BH is the trail (one end is not a lokasi) | `backend/core/stock.py:266` |
| `ketemu`: an opname count above the computer (BK) | the BK is the trail | `backend/core/stock.py:291` |

Nothing sets a row to a given qty. **Owner, 2026-12-18:** `set_stock_qty`, which did that without any log and had no caller since the checker's missing qty became a BH write-off (2026-12-11), was removed.

## Shape

- barang FK, lokasi FK, qty ≥ 0, update_terakhir, masuk_sejak; unique (barang, lokasi). `backend/core/models/stock.py:18`
- `masuk_sejak` kept in `save()`. `backend/core/models/stock.py:38`
- `lock_barang`. `backend/core/stock.py:47`
- `_change_row`, `post_log`, `write_off`. `backend/core/stock.py:165`, `backend/core/stock.py:181`, `backend/core/stock.py:266`
- `lokasi_available_stock` and computer stock. `backend/core/stock.py:80`, `backend/core/stock.py:119`

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md) × [lokasi-stock](../masters/lokasi-stock.md)
- **joins:** [stock-log](stock-log.md), [reservasi](reservasi.md) (claims reduce what is available, not qty)
- **looks-like-but-is-not:** available qty; a claim does not lower `Stock.qty`, it lowers availability; KonsinyasiStock ([konsinyasi-lokasi](../masters/konsinyasi-lokasi.md)), which holds stock at consignment stores after it left the gudang to OUT01

## If you change this

- **Hits:** every stock post (purchasing, sales, gudang, KP); Belum di rak; Stock per lokasi; order list "computer stock"; seed stock rows
- **Does not hit:** [barang](../masters/barang.md) prices

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Stock per lokasi, Belum di rak | read |
| CSV confirm, pending release, PENDING order detail | read (computer stock) |

## See

- Source: [stock.py](../../../backend/core/stock.py)
