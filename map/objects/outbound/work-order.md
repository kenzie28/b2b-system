---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/documents.py:508
description: Picking list for one order, made by the stock check; its state is derived from SR/BR/RP and logs
---

# WorkOrder (WO)

The picking list for one order. Code: `WorkOrder`, `WorkOrderDetail`.

## Why this shape

The order keeps its lines as entered; the WO carries what was promised (`qty_diminta`) and what was found (`qty_ketemu`), so short or removed lines never rewrite the order. Each line's claims are [reservasi](../stock/reservasi.md) rows. State is derived (`work_order_state`): PICKING until checkout; READY after checkout until load; IN_DELIVERY after load (StockLog to `DLV01` under the WO id); CLOSED after the agreement, a DE, a checkout that found nothing, or cancelling every line. At the agreement, stock goes from `DLV01` to `OUT01`; for a KO it also lands in the KonsinyasiStock of the customer's [KonsinyasiLokasi](../masters/konsinyasi-lokasi.md). A waiting retry (after a receipt, a cancel, a return or an incoming Pindah barang) can create WOs automatically.

## Shape

- Header: dokumen PK, order FK → ReferenceDocument (SO/TO/KO/OO only), tanggal. `backend/core/models/documents.py:508`
- Lines: unique per barang, qty_diminta, qty_ketemu ≥ 0. `backend/core/models/documents.py:531`
- Created by `create_work_order` inside `post_stock_check`. `backend/core/sales/reserve.py:208`, `backend/core/sales/reserve.py:238`
- State. `backend/core/sales/state.py:43`
- Steps: cancel, checkout, load, agreement, faktur. `backend/core/sales/fulfillment.py:198`, `backend/core/sales/fulfillment.py:298`, `backend/core/sales/fulfillment.py:417`, `backend/core/sales/fulfillment.py:668`, `backend/core/sales/fulfillment.py:723`
- Waiting retry. `backend/core/sales/reserve.py:314`

## Connected to

- **owns:** WorkOrderDetail, [reservasi](../stock/reservasi.md)
- **owned-by:** one order ([outbound-orders](outbound-orders.md), [online-order](online-order.md))
- **joins:** [stock-log](../stock/stock-log.md) (load uses the WO as reference), [delivery-edit](delivery-edit.md), [stock-opname](../stock/stock-opname.md)
- **looks-like-but-is-not:** a stock move; the WO itself moves nothing, its SR/RP and logs do

## If you change this

- **Hits:** `state.py` (every order's state on every list); `WorkOrderPage.tsx`, `PrintPage.tsx`; order summary in `backend/core/sales/views.py:32`; packed-waiting logic in Pindah barang (`backend/core/gudang/service.py:296`)
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| Order detail → stock check | creates |
| Work order page (cancel, checkout, print, load, agreement, faktur) | read / write |

## See

- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
