---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/stock.py:208
description: One count of one barang at one lokasi (computer vs physical); written by the warehouse app's opname count, picker and checker; links the BH / BK it caused
---

# StockOpname

A recorded count: computer qty vs physical qty at one row. Code: `StockOpname`.

## Why this shape

Three writers, all on the warehouse app:

- The [opname](../../processes/opname.md) count (`tugas` set): one row per barang per [Tugas Opname](../gudang/tugas-opname.md), written by the try that ends the count (a match, or the third). `qty_komputer` is the rak's stock row at that moment, reserved units included: reservasi do not move stock (owner, 2026-12-17). Below the computer, a [Barang Hilang](barang-rusak-hilang.md) takes the difference off; above it, a [Barang Ketemu](barang-ketemu.md) puts it on. Every try, the final one included, is an [opname-percobaan](../gudang/opname-percobaan.md).
- The [picker](../../processes/picker.md), when it finds fewer units than reserved: the shortfall becomes the reservasi's `qty_dibatal`, a StockOpname on its lokasi (`keterangan` names the WO and reservasi) and a Barang Hilang.
- The [checker](../../processes/checker.md), when it counts less than the picker brought: the same on the checker area.

`dokumen_selisih` (owner, 2026-12-17) is the BH or BK the count caused, empty when it matched. A count that finds stock raises computer stock, so the opname count calls `pending_candidates` before the change and `release_pending` after it, in the same transaction ([pending-release](../../processes/pending-release.md)); a count below what the rak's open reservasi hold decides the newest of those orders again ([opname](../../processes/opname.md), step 5).

## Shape

- barang, lokasi, tanggal, qty_komputer ≥ 0, qty_fisik ≥ 0, user (SET_NULL), keterangan, tugas FK nullable, dokumen_selisih FK ReferenceDocument nullable; `selisih`. `backend/core/models/stock.py:208`
- Writers: opname `kirim`, picker `selesai`, checker `_lost_on_area`. `backend/core/opname/counting.py:133`, `backend/core/sales/picking.py:146`, `backend/core/sales/checking.py:192`
- Reader: the agreement's penalty list (who counted last). `backend/core/sales/fulfillment.py:340`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [stock](stock.md), [reservasi](reservasi.md), [tugas-opname](../gudang/tugas-opname.md), [opname-percobaan](../gudang/opname-percobaan.md), [barang-rusak-hilang](barang-rusak-hilang.md), [barang-ketemu](barang-ketemu.md)
- **looks-like-but-is-not:** [tugas-opname](../gudang/tugas-opname.md); that says who counts, this records a count

## If you change this

- **Hits:** the opname count, picker and checker posts; the agreement's penalty list; the pending release hook; the opname reprocess of orders
- **Does not hit:** [stock-log](stock-log.md)

## Surfaces

| Surface | Role |
|---|---|
| Warehouse app → Opname, Picker, Checker | writes |

## See

- Source: [counting.py](../../../backend/core/opname/counting.py), [picking.py](../../../backend/core/sales/picking.py), [checking.py](../../../backend/core/sales/checking.py)
