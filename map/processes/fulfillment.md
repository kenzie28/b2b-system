---
type: process
status: verified
verified: 2026-12-12 PENDING
universe: live
description: WO (not DITAHAN): checkout to a PACKING lokasi (RP; RB + opname + Barang Hilang for shortages) -> load to DLV01 -> agreement to OUT01, plus KonsinyasiStock for a KO (DE if qty differs) -> faktur CSV
consumes: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md, ../objects/stock/stock.md]
produces: [../objects/stock/reservasi.md, ../objects/stock/stock-log.md, ../objects/stock/stock-opname.md, ../objects/outbound/delivery-edit.md, ../objects/stock/stock.md]
---

# Fulfillment: checkout, load, agreement, faktur

Takes a work order from claimed stock to delivered stock. Each step has a preview and a post.

## Input → Movement → Output

**Checkout** takes the found qty per claim and a packing lokasi (tipe PACKING): one RP per claim, a StockLog claim lokasi → packing; missing units become an RB, a StockOpname and a [Barang Hilang](../objects/stock/barang-rusak-lost.md) (BL, sumber the WO) that lowers the stock row. **Load** logs every packed qty packing → `DLV01` under the WO id. **Agreement** takes `qty_diterima` per loaded line and logs `DLV01` → `OUT01`; for a KO the same qty also goes into the KonsinyasiStock of the customer's [KonsinyasiLokasi](../objects/masters/konsinyasi-lokasi.md) (owner, 2026-12-12). Short units going back to the lantai (`settings.GUDANG_ID`) for Salah Kirim, or off the truck into a [Barang Rusak](../objects/stock/barang-rusak-lost.md) (BR, sumber the DE) for Barang Rusak (owner, 2026-12-11); if any qty differs a DE is written and used as the reference. **Faktur** is a CSV of accepted lines (not for KO). **Delivery edit after close**: on a closed, delivered order the admin enters the qty the customer has now; returns go to the lantai (Salah Kirim) or become a [Barang Rusak](../objects/stock/barang-rusak-lost.md) (BR, sumber the DE) for Barang Rusak, increases come from sellable stock; any number of times. On a KO, returns must still be in KonsinyasiStock, and every change moves it too.

## Why this shape

Each step's state is read from what it wrote (RP exists, a log to DLV01, a log from DLV01 or a DE), so the WO header stores no status and cannot drift. Stock shortages found at checkout correct the books immediately so the next allocation sees real numbers.

**No manual cancel (owner, 2026-12-12, `docs/design/pending-reserve.md`).** The WO cancel (`_cancel_plan`, `preview_cancel`, `post_cancel`, their URLs and the cancel panel) is removed: the admin cannot cancel a reservasi. An RB comes only from checkout (the selisih) or from cancelling a PENDING order that holds stock. So a WO line's `qty_order` never changes after allocation, and a WO no longer closes by cancelling every line. A DITAHAN WO (stock held for a PENDING order) refuses every step here with a 409 until its order is allocated.

## Steps

1. WO page data: `work_order_detail`. `backend/core/sales/views.py:270`, `backend/core/sales/fulfillment.py:132`
2. Checkout: `_checkout_plan` (refuses DITAHAN), `post_checkout`. `backend/core/sales/fulfillment.py:206`, `backend/core/sales/fulfillment.py:251`
3. Print picking list: `print_data`. `backend/core/sales/fulfillment.py:309`
4. Load: `post_load` (only in READY). `backend/core/sales/views.py:292`, `backend/core/sales/fulfillment.py:379`
5. Agreement: `_agreement_plan`, `_destination`, `_plan_moves`, `post_agreement`. `backend/core/sales/fulfillment.py:498`, `backend/core/sales/fulfillment.py:405`, `backend/core/sales/fulfillment.py:540`, `backend/core/sales/fulfillment.py:634`
6. Delivery edit after close: `preview_delivery_edit`, `post_delivery_edit`. `backend/core/sales/views.py:314`
7. Faktur: `faktur_csv`. `backend/core/sales/views.py:329`, `backend/core/sales/fulfillment.py:700`
8. State after each step: `work_order_state`. `backend/core/sales/state.py:61`

## If you change this

- **Hits:** `WorkOrderPage.tsx` (no cancel panel; DITAHAN banner), `DeliveryEditCard.tsx`, `PrintPage.tsx`; WO and order state on every list; special lokasi DLV01 / OUT01 / packing; Pindah barang's packed-waiting rule
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| Work order page | start each step |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [reservasi](../objects/stock/reservasi.md), [delivery-edit](../objects/outbound/delivery-edit.md), [stock-opname](../objects/stock/stock-opname.md)
- Spec (removed, in git): `git show 07c6a30:docs/penjualan-flow.md`
- Source: [fulfillment.py](../../backend/core/sales/fulfillment.py)
