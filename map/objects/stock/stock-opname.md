---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-11 uncommitted (base c2eca45)
entity: backend/core/models/documents.py:728
description: A counted stock correction; today written only by checkout when units are missing
---

# StockOpname

A recorded count: computer qty vs physical qty at one row. Code: `StockOpname`.

## Why this shape

Today only checkout writes it: when a picker finds fewer units than claimed, the shortfall becomes an RB, a StockOpname (`keterangan` names the WO and claim) and a [Barang Lost](barang-rusak-lost.md) that takes the missing qty off the row, with no StockLog. The `tugas` FK to [tugas-opname](../gudang/tugas-opname.md) exists for the opname counting screens, which `git show 07c6a30:docs/gudang-flow.md` lists as later. It is **live** through checkout, but no counting screen writes it.

## Shape

- barang, lokasi, tanggal, qty_komputer ≥ 0, qty_fisik ≥ 0, user (SET_NULL), keterangan, tugas FK nullable; `selisih`. `backend/core/models/documents.py:728`
- Writer: checkout. `backend/core/sales/fulfillment.py:325`
- Reader: latest count shown at checkout. `backend/core/sales/fulfillment.py:235`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [stock](stock.md), [reservasi](reservasi.md), [tugas-opname](../gudang/tugas-opname.md)
- **looks-like-but-is-not:** [tugas-opname](../gudang/tugas-opname.md); that says who counts, this records a count

## If you change this

- **Hits:** checkout; WO page latest-opname display; the future counting screens in `git show 07c6a30:docs/gudang-flow.md` ("Opname counts (later)")
- **Does not hit:** [stock-log](stock-log.md)

## Surfaces

| Surface | Role |
|---|---|
| Work order checkout | writes |

## See

- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
