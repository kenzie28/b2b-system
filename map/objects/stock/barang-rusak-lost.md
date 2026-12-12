---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-12 f89d575
entity: backend/core/models/documents.py:934
description: BR / BL: Barang Rusak / Barang Hilang, stock that left every lokasi; an open balance per barang that kembali puts back; no admin screen for now
---

# BarangRusak (BR), BarangLost (BL)

Stock that is damaged or missing: Barang Rusak and **Barang Hilang**. Code: `BarangRusak`, `BarangLost` (the product name changed from "Barang Lost" to "Barang Hilang" on 2026-12-12, owner; code names, the `BL` code, `LOST` and the `/lost/` URL stay), both on the abstract `StockWriteOff`; each is a document with its own ReferenceDocument.

**Decision (owner, 2026-12-12): no admin screen for now.** The Gudang → Barang Rusak and Barang Lost pages were removed from the admin frontend so admins cannot mark or put back rusak / hilang stock. The gudang API (`catat`, `kembali`) is still there and the seed still uses it; the system writers below (checkout, agreement, Delivery Edit) are unchanged.

## Why this shape

**Decision (owner, 2026-12-11): rusak and hilang are not a lokasi.** They replaced the HIL01 and RSK01 [lokasi-stock](../masters/lokasi-stock.md) rows. A document with qty > 0 takes qty off a lokasi; one with qty < 0 (kembali) puts qty back on a lokasi. The open balance per barang is the sum of qty and never goes below 0. The owner chose "can be undone": repaired or found stock comes back to the lantai or a rak, and that runs [pending-release](../../processes/pending-release.md) because computer stock rises.

The document is the trail: like PB receipts, a write-off changes the [stock](stock.md) row directly and writes no [stock-log](stock-log.md) (a StockLog needs two lokasi). `sumber` names the document that caused it.

| Writer | Kind | lokasi | sumber |
|---|---|---|---|
| `catat` (gudang API, no screen) | BR / BL | LANTAI, RAK (also inactive), PACKING; qty ≤ stock minus open claims (and minus packed qty waiting for its load) | empty |
| `kembali` (gudang API, no screen) | BR / BL, qty < 0 | LANTAI or an active RAK; qty ≤ open balance | empty |
| Agreement, alasan Barang Rusak: the short units | BR | `DLV01` (they come off the truck) | the agreement's DE |
| Delivery Edit after close, alasan Barang Rusak | BR | OUT01, where the units came back from (for a KO, its KonsinyasiStock goes down too) | the DE |
| Checkout, qty not found | BL | the claim's lokasi | the WO |

Checkout still writes its RB and [stock-opname](stock-opname.md) row as before; the BL is what lowers the stock row. At the agreement, Salah Kirim short units still go back to the lantai; Barang Rusak short units become a BR (owner, 2026-12-11) and do not run the pending release.

The document codes: BR is Barang Rusak. Batal Reservasi used BR before; it was renamed **ReservasiBatal (RB)** (owner, 2026-12-11), see [reservasi](reservasi.md).

## Shape

- dokumen PK, barang, lokasi, qty ≠ 0, sumber FK ReferenceDocument (nullable), keterangan ≤ 200. `backend/core/models/documents.py:934`, `backend/core/models/documents.py:962`, `backend/core/models/documents.py:973`
- `write_off`, `write_off_balance` (the posting primitive; callers hold `lock_barang`). `backend/core/sales/stock.py:302`, `backend/core/sales/stock.py:311`
- Gudang `catat`, `kembali`, `saldo`. `backend/core/gudang/writeoff.py:72`, `backend/core/gudang/writeoff.py:107`, `backend/core/gudang/writeoff.py:147`
- API `/api/gudang/rusak/`, `/api/gudang/lost/` (GET list + `saldo`, POST mark), `…/kembali/`. `backend/core/gudang/views.py:134`, `backend/core/gudang/views.py:155`
- Agreement, DE and checkout writers. `backend/core/sales/fulfillment.py:540`, `backend/core/sales/fulfillment.py:823`, `backend/core/sales/fulfillment.py:290`

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md)
- **joins:** [lokasi-stock](../masters/lokasi-stock.md), [stock](stock.md), [delivery-edit](../outbound/delivery-edit.md), [work-order](../outbound/work-order.md)
- **looks-like-but-is-not:** a lokasi; [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md) Barang Rusak, which lowers a receipt (returned to the supplier) and writes no BR

## If you change this

- **Hits:** `post_checkout`; `_plan_moves` / `post_agreement`; `_delivery_edit_moves` / `post_delivery_edit`; computer stock (a write-off lowers a sellable row; kembali raises one); seed `gudang()` step
- **Does not hit:** claims (RB / RP), StockLog

## Surfaces

| Surface | Role |
|---|---|
| `/api/gudang/rusak/`, `/api/gudang/lost/` | read / write (no admin screen since 2026-12-12) |
| Work order → Delivery Edit (Barang Rusak), Checkout | write |

## See

- Source: [writeoff.py](../../../backend/core/gudang/writeoff.py), [stock.py](../../../backend/core/sales/stock.py)
