---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/documents.py:546
description: Written by the agreement when the customer accepts a different qty than loaded
---

# DeliveryEdit (DE)

A correction after delivery. Code: `DeliveryEdit`, `DeliveryEditDetail`.

## Why this shape

At the agreement step the user enters `qty_diterima` per loaded line. If any line differs from `qty_ketemu`, a DE is written (reason Salah Kirim or Barang Rusak) and becomes the reference for the agreement's StockLogs; returns go back to sellable gudang rows and can release waiting orders. With no difference, no DE is written and the WO is the reference. A DE closes the WO. `qty_final = qty_asli + qty_selisih`.

## Shape

- Header: dokumen PK, order FK (SO/TO/KO/OO), tanggal, alasan. `backend/core/models/documents.py:546`
- Lines: unique per barang, qty_asli ≥ 0, qty_selisih signed. `backend/core/models/documents.py:570`
- `_agreement_plan`, `post_agreement`. `backend/core/sales/fulfillment.py:488`, `backend/core/sales/fulfillment.py:603`
- Handed-off test. `backend/core/sales/state.py:33`

## Connected to

- **owns:** DeliveryEditDetail
- **owned-by:** one order
- **joins:** [work-order](work-order.md), [stock-log](../stock/stock-log.md)
- **looks-like-but-is-not:** [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md); same reasons, inbound side

## If you change this

- **Hits:** agreement plan and moves; faktur (`delivery_edit_id` column); WO state; StockLog negative-qty rule
- **Does not hit:** the order lines

## Surfaces

| Surface | Role |
|---|---|
| Work order page → Agreement | writes |

## See

- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
