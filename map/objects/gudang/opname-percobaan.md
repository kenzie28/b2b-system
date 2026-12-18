---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/gudang.py:77
description: Each try (at most three) at counting one barang on a Tugas Opname's rak; the final try links its StockOpname
---

# OpnamePercobaan

One try at counting one barang on the warehouse app. Code: `OpnamePercobaan`.

## Why this shape

**Decision (owner, 2026-12-17): three tries per barang.** A count that does not match the rak's stock is "Tidak Sesuai" and costs a try; the third is final. The tries are kept on the server, not the phone, so reloading never gives more, and every try stays on record (who, when, what was typed, what the computer had). `qty_komputer` is never shown to the worker. The try that ends the count (a match, or the third) links the [stock-opname](../stock/stock-opname.md) it wrote.

## Shape

- tugas FK, barang, ke 1–3, qty, qty_komputer, sesuai, user, waktu, opname FK (nullable); unique (tugas, barang, ke). `backend/core/models/gudang.py:77`
- Writer: `kirim`. `backend/core/opname/counting.py:133`

## Connected to

- **owns:** none
- **owned-by:** [tugas-opname](tugas-opname.md)
- **joins:** [stock-opname](../stock/stock-opname.md), [barang](../masters/barang.md)
- **looks-like-but-is-not:** [stock-opname](../stock/stock-opname.md); that is the one count that stands, this is every try

## If you change this

- **Hits:** `counting.kirim`, `rak_state` (tries left)
- **Does not hit:** stock

## Surfaces

| Surface | Role |
|---|---|
| Warehouse app → Opname | write |

## See

- Process: [opname](../../processes/opname.md)
- Source: [counting.py](../../../backend/core/opname/counting.py)
