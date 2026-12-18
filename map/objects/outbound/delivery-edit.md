---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/models/outbound.py:431
description: Written by the agreement when a qty differs, and any number of times later on a closed, delivered order
---

# DeliveryEdit (DE)

A correction after delivery. Code: `DeliveryEdit`, `DeliveryEditDetail`.

## Why this shape

At the agreement step the user enters `qty_diterima` per loaded line. If any line differs from `qty_ketemu` (the [checker](../../processes/checker.md)'s count, also on the [Surat Jalan](surat-jalan.md)), a DE is written (reason Salah Kirim or Barang Rusak) and becomes the reference for the agreement's StockLogs; short units go back to the lantai for Salah Kirim (and can release PENDING orders), or leave `DLV01` into a [Barang Rusak](../stock/barang-rusak-hilang.md) for Barang Rusak (owner, 2026-12-11). With no difference, no DE is written and the WO is the reference. A DE closes the WO. `qty_final = qty_asli + qty_selisih`.

**After close** (owner, 2026-12-11): a closed order that was delivered can get more DEs, any number. Each starts from the current qty (`current_delivered`). Fewer units come back from the customer side (OUT01; for a KO they must also be in the KonsinyasiStock of its [KonsinyasiLokasi](../masters/konsinyasi-lokasi.md), which goes down) to the lantai for Salah Kirim, or into a [Barang Rusak](../stock/barang-rusak-hilang.md) (BR, sumber the DE) for Barang Rusak; more units come from sellable stock. Only changed lines are stored. The faktur then uses the current qty and the latest DE.

**One cap with the retur (owner, 2026-12-18, option A).** DE after close stays alongside the [customer retur](../retur/customer-retur.md), and the two may never take back the same units. A DE may not lower a line below what the order's SR / OR hold (`qty_minimal` on each preview row, shown as **Min** on the card); for a TO, below what the lokasi's TR hold beyond its other TOs. On a KO it may take back only KonsinyasiStock that no uncounted KR is waiting for (`konsinyasi_tersedia`). A retur entered first wins: the DE preview names the barang and its minimum.

## Shape

- Header: dokumen PK, order FK (SO/TO/KO/OO), tanggal, alasan. `backend/core/models/outbound.py:431`
- Lines: unique per barang, qty_asli ≥ 0, qty_selisih signed. `backend/core/models/outbound.py:455`
- `_agreement_plan`, `post_agreement`. `backend/core/sales/fulfillment.py:376`, `backend/core/sales/fulfillment.py:505`
- Handed-off test. `backend/core/sales/state.py:37`
- After close: `current_delivered`, `can_delivery_edit`, `_delivery_edit_plan` (retur floor), `_delivery_edit_moves` (KO: `konsinyasi_tersedia`), `post_delivery_edit`. `backend/core/sales/fulfillment.py:647`, `backend/core/sales/fulfillment.py:656`, `backend/core/sales/fulfillment.py:661`, `backend/core/sales/fulfillment.py:708`, `backend/core/sales/fulfillment.py:771`
- Retur floor: `delivery_edit_floor`. `backend/core/retur/customer.py:194`

## Connected to

- **owns:** DeliveryEditDetail
- **owned-by:** one order
- **joins:** [work-order](work-order.md), [stock-log](../stock/stock-log.md)
- **looks-like-but-is-not:** [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md); same reasons, inbound side. [customer-retur](../retur/customer-retur.md): goods counted back by the gudang later, not a correction posted at once; shares the cap

## If you change this

- **Hits:** agreement plan and moves; delivery edit after close; faktur (qty and `delivery_edit_id`); WO state; StockLog negative-qty rule; Barang Rusak writer and the lantai; the retur cap (`bisa_diretur` reads `current_delivered`, `_handed_over` reads any DE as handed over)
- **Does not hit:** the order lines

## Surfaces

| Surface | Role |
|---|---|
| Work order page → Agreement | writes |
| Work order page → Create Delivery Edit (also from the order page) | writes |

## See

- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
