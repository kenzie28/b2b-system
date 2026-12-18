---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/stock.py:128
description: BR / BH: Barang Rusak / Barang Hilang, stock that left every lokasi; an open balance per barang that kembali puts back; no admin screen for now
---

# BarangRusak (BR), BarangHilang (BH)

Stock that is damaged or missing: Barang Rusak and Barang Hilang. Code: `BarangRusak`, `BarangHilang`, both on the abstract `StockWriteOff`; each is a document with its own ReferenceDocument.

**Decision (owner, 2026-12-17): the code says Hilang.** The product name changed from "Barang Lost" to "Barang Hilang" on 2026-12-12; on 2026-12-17 the code followed: `BarangLost` → `BarangHilang`, document code `BL` → `BH`, `BARANG_LOST` → `BARANG_HILANG`, `WRITE_OFF_MODELS` key `LOST` → `HILANG`, URL `/api/gudang/lost/` → `/api/gudang/hilang/`. The code is part of every document id, so migration `0014_opname_counting` gave each existing BL document a new id with BH and moved every row that pointed at it. Old migrations still say BarangLost.

**Decision (owner, 2026-12-12): no admin screen for now.** The Gudang → Barang Rusak and Barang Lost pages were removed from the admin frontend so admins cannot mark or put back rusak / hilang stock. The gudang API (`catat`, `kembali`) is still there and the seed still uses it; the system writers below (the warehouse app's picker, checker and opname count, the agreement, Delivery Edit) are unchanged.

## Why this shape

**Decision (owner, 2026-12-11): rusak and hilang are not a lokasi.** They replaced the HIL01 and RSK01 [lokasi-stock](../masters/lokasi-stock.md) rows. A document with qty > 0 takes qty off a lokasi; one with qty < 0 (kembali) puts qty back on a lokasi. The open balance per barang is the sum of qty and never goes below 0. The owner chose "can be undone": repaired or found stock comes back to the lantai or a rak, and that runs [pending-release](../../processes/pending-release.md) because computer stock rises.

The document is the trail: like PB receipts, a write-off changes the [stock](stock.md) row directly and writes no [stock-log](stock-log.md) (a StockLog needs two lokasi). `sumber` names the document that caused it.

| Writer | Kind | lokasi | sumber |
|---|---|---|---|
| `catat` (gudang API, no screen) | BR / BH | LANTAI, RAK (also inactive), PACKING; qty ≤ stock minus open claims (and minus packed qty waiting for its load) | empty |
| `kembali` (gudang API, no screen) | BR / BH, qty < 0 | LANTAI or an active RAK; qty ≤ open balance | empty |
| Agreement, alasan Barang Rusak: the short units | BR | `DLV01` (they come off the truck) | the agreement's DE |
| Delivery Edit after close, alasan Barang Rusak | BR | OUT01, where the units came back from (for a KO, its KonsinyasiStock goes down too) | the DE |
| [Picker](../../processes/picker.md) Selesai, qty not found | BH | the reservasi's lokasi | the WO |
| [Checker](../../processes/checker.md), counted less than the picker brought | BH | the checker area (PACKING) | the WO |
| Checker, counted more than the picker brought (found after all) | BH, qty < 0 (kembali) | the reservasi's lokasi, then moved to the checker area | the WO |
| [Opname](../../processes/opname.md) count, final count below the computer | BH | the counted rak | empty (`keterangan` names the rak and month) |

The picker, the checker and the opname count also write a [stock-opname](stock-opname.md) row, which links the BH as `dokumen_selisih`; the BH is what lowers the stock row. For the picker and checker, the reservasi's `qty_dibatal` records it (owner, 2026-12-17: no Reservasi Batal document). At the agreement, Salah Kirim short units still go back to the lantai; Barang Rusak short units become a BR (owner, 2026-12-11) and do not run the pending release. The checker's kembali puts units straight onto the checker area for their own work order, so it does not run the pending release either.

**Decision (owner, 2026-12-17): an opname count that finds more never undoes an earlier BH.** It writes a [Barang Ketemu](barang-ketemu.md) instead, so each count stays on record and the owner can judge the counters; the two are reconciled later by summing them.

The document codes: BR is Barang Rusak. Batal Reservasi used BR before; it was renamed ReservasiBatal (RB) (owner, 2026-12-11) and removed with the reservasi revamp (owner, 2026-12-17), see [reservasi](reservasi.md).

## Shape

- dokumen PK, barang, lokasi, qty ≠ 0, sumber FK ReferenceDocument (nullable), keterangan ≤ 200. `backend/core/models/stock.py:128`, `backend/core/models/stock.py:156`, `backend/core/models/stock.py:167`
- `write_off`, `write_off_balance`, `WRITE_OFF_MODELS` (the posting primitive; callers hold `lock_barang`). `backend/core/stock.py:266`, `backend/core/stock.py:257`, `backend/core/stock.py:254`
- Gudang `catat`, `kembali`, `saldo`. `backend/core/gudang/writeoff.py:72`, `backend/core/gudang/writeoff.py:107`, `backend/core/gudang/writeoff.py:147`
- API `/api/gudang/rusak/`, `/api/gudang/hilang/` (GET list + `saldo`, POST mark), `…/kembali/`. `backend/core/gudang/views.py:125`, `backend/core/gudang/views.py:146`
- Agreement and DE writers. `backend/core/sales/fulfillment.py:419`, `backend/core/sales/fulfillment.py:695`
- Picker and checker writers: `selesai`; `_lost_on_area`, `_found_again`. `backend/core/sales/picking.py:146`, `backend/core/sales/checking.py:192`, `backend/core/sales/checking.py:163`
- Opname writer: `kirim`. `backend/core/opname/counting.py:133`
- BL → BH id rewrite: `bl_to_bh`. `backend/core/migrations/0014_opname_counting.py:35`

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md)
- **joins:** [lokasi-stock](../masters/lokasi-stock.md), [stock](stock.md), [stock-opname](stock-opname.md), [delivery-edit](../outbound/delivery-edit.md), [work-order](../outbound/work-order.md)
- **looks-like-but-is-not:** a lokasi; [barang-ketemu](barang-ketemu.md), which an opname count writes for found stock and which has no balance or kembali; [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md) Barang Rusak, which lowers a receipt (returned to the supplier) and writes no BR

## If you change this

- **Hits:** `picking.selesai`; `checking.selesai`; `counting.kirim`; `_plan_moves` / `post_agreement`; `_delivery_edit_moves` / `post_delivery_edit`; computer stock (a write-off lowers a sellable row; kembali raises one); seed `gudang()` step
- **Does not hit:** StockLog (the checker's found-again move is a StockLog of its own, after the kembali)

## Surfaces

| Surface | Role |
|---|---|
| `/api/gudang/rusak/`, `/api/gudang/hilang/` | read / write (no admin screen since 2026-12-12) |
| Work order → Delivery Edit (Barang Rusak) | write |
| Warehouse app → Picker, Checker, Opname | write |

## See

- Source: [writeoff.py](../../../backend/core/gudang/writeoff.py), [stock.py](../../../backend/core/stock.py)
