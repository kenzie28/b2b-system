---
type: object
cluster: documents
universe: live
status: verified
verified: 2026-12-12 fd1504c
entity: backend/core/models/documents.py:35
description: Every document id (A80 + type + yymmdd + user + serial), dibuat, update_terakhir
---

# ReferenceDocument

The shared identity row behind every document: PO, PB, PE, SO, KO, KP, TO, OO, WO, DE, SR, RB, RP, BP, BR, BL, OD. Each header uses it as its primary key. Code: `ReferenceDocument`.

## Why this shape

One table of ids lets [stock-log](../stock/stock-log.md), [work-order](../outbound/work-order.md) and [delivery-edit](../outbound/delivery-edit.md) point at "a document" without knowing its type. The id carries type, date and creator (`A80` + type(2) + yymmdd + user id(7) + serial(5)), so it is readable on paper and doubles as the faktur number. The creator is `request.user`; there is no separate created_by. There is no `batal` here: PurchaseOrder and `OutboundOrder` (SO / KO / TO, cancelled while PENDING) have their own.

## Shape

- id CharField 23; document_type choices (17 codes; `OD` added 2026-12-12 for [order-ditolak](../outbound/order-ditolak.md)); user FK PROTECT; dibuat; update_terakhir. `backend/core/models/documents.py:35`
- Check: type equals id chars 4–5. `backend/core/models/documents.py:70`
- `_validate_identity` on save; `dibuat` never changes. `backend/core/models/documents.py:82`, `backend/core/models/documents.py:95`
- `buat(type, user)`: next serial for today + user, retries on clash. `backend/core/models/documents.py:116`
- Order and edit type sets. `backend/core/models/documents.py:22`

## Connected to

- **owns:** every header via `document_pk` (one-to-one, PROTECT). `backend/core/models/documents.py:26`
- **owned-by:** the signing-in user ([hrd-session](../platform/hrd-session.md))
- **joins:** [stock-log](../stock/stock-log.md) `reference_doc`; [work-order](../outbound/work-order.md) and [delivery-edit](../outbound/delivery-edit.md) `order`
- **looks-like-but-is-not:** [document-header](document-header.md); that is the abstract base each typed header inherits

## If you change this

- **Hits:** every document post (all call `buat`); order list (filters `document_type__in`, `backend/core/sales/views.py:73`); `kind_of` reads chars 4–5 of the id (`backend/core/sales/orders.py:87`); faktur and print pages; users with id above 9,999,999 cannot create documents
- **Does not hit:** masters, [stock-opname](../stock/stock-opname.md), [tugas-opname](../gudang/tugas-opname.md), [barcode-histori](../gudang/barcode-histori.md): those have plain ids

## Surfaces

| Surface | Role |
|---|---|
| every Pembelian, Penjualan and Gudang post | writes |
| order / PO / WO screens | read (the id is the link) |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
