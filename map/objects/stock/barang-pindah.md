---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/documents.py:812
description: A stock move between two lokasi inside the warehouse (Pindah barang)
---

# BarangPindah (BP)

One move of one barang from one lokasi to another. Code: `BarangPindah`. Screen: Gudang → Pindah barang.

## Why this shape

Every BP is paired with one StockLog (same qty, BP as reference), so the log stays the single trail while the BP records intent. Which moves are allowed depends on the warehouse **role** of each end (lantai, rak, inactive rak, packing), not on `tipe` alone. Rusak and hilang are not roles any more: they are [barang-rusak-lost](barang-rusak-lost.md) documents. Qty is limited to stock minus open claims; packed qty waiting for its load stays on the packing area. A move from outside into the lantai or an active rak runs [pending-release](../../processes/pending-release.md). Pindah barang replaced Putaway; the old purchasing putaway endpoint still writes BPs but no screen calls it.

## Shape

- dokumen PK, barang, dari, ke, qty > 0, dari ≠ ke. `backend/core/models/documents.py:812`
- `pindah` (all lines or none). `backend/core/gudang/service.py:172`
- Roles and allowed pairs. `backend/core/gudang/service.py:81`, `backend/core/gudang/service.py:59`
- Leftover writer: `putaway`. `backend/core/purchasing/service.py:716`

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md)
- **joins:** [stock-log](stock-log.md), [lokasi-stock](../masters/lokasi-stock.md), [stock](stock.md)
- **looks-like-but-is-not:** [reservasi](reservasi.md) RP, which also moves stock (to packing) but belongs to a WO

## If you change this

- **Hits:** `PindahPage.tsx`, Belum di rak "move" link; `last_rak`; pending release trigger; `git show 07c6a30:docs/gudang-flow.md` "What can move where"
- **Does not hit:** purchase or sales documents

## Surfaces

| Surface | Role |
|---|---|
| Gudang → Pindah barang | read / write |
| `/api/purchasing/putaway/` | leftover writer, no screen |

## See

- Source: [service.py](../../../backend/core/gudang/service.py)
