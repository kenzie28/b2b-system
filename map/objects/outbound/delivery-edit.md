---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-12 fd1504c
entity: backend/core/models/documents.py:656
description: Written by the agreement when a qty differs, and any number of times later on a closed, delivered order
---

# DeliveryEdit (DE)

A correction after delivery. Code: `DeliveryEdit`, `DeliveryEditDetail`.

## Why this shape

At the agreement step the user enters `qty_diterima` per loaded line. If any line differs from `qty_ketemu`, a DE is written (reason Salah Kirim or Barang Rusak) and becomes the reference for the agreement's StockLogs; short units go back to the lantai for Salah Kirim (and can release PENDING orders), or leave `DLV01` into a [Barang Rusak](../stock/barang-rusak-lost.md) for Barang Rusak (owner, 2026-12-11). With no difference, no DE is written and the WO is the reference. A DE closes the WO. `qty_final = qty_asli + qty_selisih`.

**After close** (owner, 2026-12-11): a closed order that was delivered can get more DEs, any number. Each starts from the current qty (`current_delivered`). Fewer units come back from the customer side (OUT01; for a KO they must also be in the KonsinyasiStock of its [KonsinyasiLokasi](../masters/konsinyasi-lokasi.md), which goes down) to the lantai for Salah Kirim, or into a [Barang Rusak](../stock/barang-rusak-lost.md) (BR, sumber the DE) for Barang Rusak; more units come from sellable stock. Only changed lines are stored. The faktur then uses the current qty and the latest DE.

## Shape

- Header: dokumen PK, order FK (SO/TO/KO/OO), tanggal, alasan. `backend/core/models/documents.py:656`
- Lines: unique per barang, qty_asli ≥ 0, qty_selisih signed. `backend/core/models/documents.py:680`
- `_agreement_plan`, `post_agreement`. `backend/core/sales/fulfillment.py:498`, `backend/core/sales/fulfillment.py:634`
- Handed-off test. `backend/core/sales/state.py:34`
- After close: `current_delivered`, `can_delivery_edit`, `post_delivery_edit`. `backend/core/sales/fulfillment.py`

## Connected to

- **owns:** DeliveryEditDetail
- **owned-by:** one order
- **joins:** [work-order](work-order.md), [stock-log](../stock/stock-log.md)
- **looks-like-but-is-not:** [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md); same reasons, inbound side

## If you change this

- **Hits:** agreement plan and moves; delivery edit after close; faktur (qty and `delivery_edit_id`); WO state; StockLog negative-qty rule; Barang Rusak writer and the lantai
- **Does not hit:** the order lines

## Surfaces

| Surface | Role |
|---|---|
| Work order page → Agreement | writes |
| Work order page → Create Delivery Edit (also from the order page) | writes |

## See

- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
