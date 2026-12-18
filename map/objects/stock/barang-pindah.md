---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/stock.py:102
description: A stock move between two lokasi inside the warehouse (Pindah barang)
---

# BarangPindah (BP)

One move of one barang from one lokasi to another. Code: `BarangPindah`. Screen: Gudang → Pindah barang.

## Why this shape

Every BP is paired with one StockLog (same qty, BP as reference), so the log stays the single trail while the BP records intent. Which moves are allowed depends on the warehouse **role** of each end (lantai, rak, inactive rak, packing), not on `tipe` alone. Rusak and hilang are not roles any more: they are [barang-rusak-hilang](barang-rusak-hilang.md) documents. Qty is limited to stock minus open claims; stock on a checker area (PACKING) that belongs to a work order not yet loaded stays there: before the check its `qty_dipick`, after it its `qty_ketemu`. A move from outside into the lantai or an active rak runs [pending-release](../../processes/pending-release.md). Pindah barang is the only writer. **Owner, 2026-12-18:** received qty goes onto a rak with Pindah barang, not Putaway; the purchasing putaway endpoint (`/api/purchasing/putaway/`) and its stock lookup (`/api/purchasing/stock/`) were removed, and the purchase order detail page links to Pindah barang.

## Shape

- dokumen PK, barang, dari, ke, qty > 0, dari ≠ ke. `backend/core/models/stock.py:102`
- `pindah` (all lines or none). `backend/core/gudang/service.py:144`
- Roles and allowed pairs. `backend/core/gudang/service.py:53`, `backend/core/gudang/service.py:43`

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md)
- **joins:** [stock-log](stock-log.md), [lokasi-stock](../masters/lokasi-stock.md), [stock](stock.md)
- **looks-like-but-is-not:** the [picker](../../processes/picker.md)'s move, which also moves stock (to a checker area) but under the WO's id

## If you change this

- **Hits:** `PindahPage.tsx`, Belum di rak "move" link, the Pindah Barang link on the purchase order detail page; `last_rak`; pending release trigger; `git show 07c6a30:docs/gudang-flow.md` "What can move where"
- **Does not hit:** purchase or sales documents

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Pindah barang | read / write |
| Pembelian → purchase order detail | link to Pindah barang |

## See

- Source: [service.py](../../../backend/core/gudang/service.py)
