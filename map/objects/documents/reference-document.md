---
type: object
cluster: documents
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/models/documents.py:30
description: Every document id (A80 + type + yymmdd + user + serial), dibuat, update_terakhir
---

# ReferenceDocument

The shared identity row behind every document: PO, PB, PE, SO, KO, KP, TO, OO, WO, DE, SJ, BP, BR, BH, BK, OD, SR, OR, KR, TR, PR, MS (BH was BL until 2026-12-17; migration `0014_opname_counting` rewrote those ids). Each header uses it as its primary key. Code: `ReferenceDocument`.

## Why this shape

**Decision (owner, 2026-12-18): copied documents keep their source number.** `no_sumber` is set only on documents the [transformer](../../processes/transformer-sync.md) copied in, prefixed by the source (`A80:` app80, `KNS:` konsinyasi), unique per document type; `status_sumber` is the source status when last copied (app80 `pos` N / Y, konsinyasi PO status). `disinkron` is true for such a row: a record only, it never posted stock. `buat()` takes a `tanggal` so a copied document's id carries its source date, and the MIGRASI user makes every copied document. New type MS ([Migrasi Stock](../stock/migrasi-stock.md)). All of this goes at cutover.

One table of ids lets [stock-log](../stock/stock-log.md), [work-order](../outbound/work-order.md) and [delivery-edit](../outbound/delivery-edit.md) point at "a document" without knowing its type. The id carries type, date and creator (`A80` + type(2) + yymmdd + user id(7) + serial(5)), so it is readable on paper and doubles as the faktur number. The creator is `request.user`; there is no separate created_by. There is no `batal` here: PurchaseOrder and `OutboundOrder` (SO / KO / TO, cancelled while PENDING) have their own.

## Shape

- id CharField 23; document_type choices (22 codes: `SR`, `OR`, `KR`, `TR`, `PR` added 2026-12-18 for the [retur](../retur/customer-retur.md) (owner: "can u make the type sr or kr tr etc"; SR now means Sales Retur, not the reservasi code removed on 2026-12-17); `OD` added 2026-12-12 for [order-ditolak](../outbound/order-ditolak.md); SR, RB and RP removed and `SJ` added 2026-12-17 for [surat-jalan](../outbound/surat-jalan.md), since a [reservasi](../stock/reservasi.md) is no document and the picker's move is logged under the WO; `BL` renamed `BH` and `BK` added 2026-12-17 for [opname](../../processes/opname.md)); user FK PROTECT; dibuat; update_terakhir. `backend/core/models/documents.py:30`
- Check: type equals id chars 4–5. `backend/core/models/documents.py:67`
- `_validate_identity` on save; `dibuat` never changes. `backend/core/models/documents.py:91`, `backend/core/models/documents.py:78`
- `buat(type, user)`: next serial for today + user, retries on clash. `backend/core/models/documents.py:113`
- Migrations: `0010_reservasi_qty` deletes the SR / RB / RP rows; `0012_checker_surat_jalan` adds SJ; `0017_retur` adds SR, OR, KR, TR, PR.
- Order and edit type sets. `backend/core/models/documents.py:17`
- `no_sumber` ≤ 40 (nullable, unique with document_type), `status_sumber` ≤ 20, `disinkron`, `buat(…, tanggal=…, **fields)`. `backend/core/models/documents.py:67`, `backend/core/models/documents.py:129`

## Connected to

- **owns:** every header via `document_pk` (one-to-one, PROTECT). `backend/core/models/documents.py:21`
- **owned-by:** the signing-in user ([hrd-session](../platform/hrd-session.md))
- **joins:** [stock-log](../stock/stock-log.md) `reference_doc`; [work-order](../outbound/work-order.md) and [delivery-edit](../outbound/delivery-edit.md) `order`
- **looks-like-but-is-not:** [document-header](document-header.md); that is the abstract base each typed header inherits

## If you change this

- **Hits:** every document post (all call `buat`); order list (filters `document_type__in`, `backend/core/sales/views.py:69`); `kind_of` reads chars 4–5 of the id (`backend/core/sales/orders.py:94`); faktur and print pages; users with id above 9,999,999 cannot create documents
- **Does not hit:** masters, [stock-opname](../stock/stock-opname.md), [tugas-opname](../gudang/tugas-opname.md), [barcode-histori](../gudang/barcode-histori.md): those have plain ids

## Surfaces

| Surface | Role |
|---|---|
| every Pembelian, Penjualan and Gudang post | writes |
| order / PO / WO screens | read (the id is the link) |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
