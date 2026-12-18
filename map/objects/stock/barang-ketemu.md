---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-17 d91e529
entity: backend/core/models/stock.py:180
description: BK: stock an opname count found on a rak beyond the computer's; puts qty on the rak; never changes an earlier Barang Hilang
---

# BarangKetemu (BK)

Stock that an opname count found on a rak beyond what the computer had. Code: `BarangKetemu`, a document with its own ReferenceDocument (code `BK`).

## Why this shape

**Decision (owner, 2026-12-17): a find never changes an earlier Barang Hilang.** When the third and final [opname](../../processes/opname.md) count is above the rak's stock, the difference becomes one BK, which puts it on the rak. The [Barang Hilang](barang-rusak-hilang.md) that took the stock off earlier stays as it was: both are the record of each count, so the owner can see how well people count, and the two are reconciled later by summing them. So a BK has no open balance and no kembali, unlike BR / BH.

Like a BH, it changes the [stock](stock.md) row directly and writes no [stock-log](stock-log.md). Computer stock goes up, so the count runs [pending-release](../../processes/pending-release.md) for the barang.

## Shape

- dokumen PK, barang, lokasi, qty > 0, sumber FK ReferenceDocument (nullable; empty from the opname count), keterangan ≤ 200. `backend/core/models/stock.py:180`
- `ketemu` (callers hold `lock_barang`). `backend/core/stock.py:291`
- Writer: `kirim`. `backend/core/opname/counting.py:133`
- The [stock-opname](stock-opname.md) row of the count links it as `dokumen_selisih`.

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md)
- **joins:** [lokasi-stock](../masters/lokasi-stock.md), [stock](stock.md), [stock-opname](stock-opname.md)
- **looks-like-but-is-not:** a Barang Hilang kembali (qty < 0), which puts back a BH's open balance

## If you change this

- **Hits:** `counting.kirim`; computer stock and the pending release
- **Does not hit:** [barang-rusak-hilang](barang-rusak-hilang.md) balances; StockLog

## Surfaces

| Surface | Role |
|---|---|
| Warehouse app → Opname | write |

## See

- Source: [stock.py](../../../backend/core/stock.py), [counting.py](../../../backend/core/opname/counting.py)
