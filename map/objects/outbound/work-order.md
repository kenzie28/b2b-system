---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/documents.py:609
description: Picking list for one order, written by its allocation (CSV confirm or pending release); its state is derived from SR/BR/RP and logs
---

# WorkOrder (WO)

The picking list for one order. Code: `WorkOrder`, `WorkOrderDetail`.

## Why this shape

The order keeps its lines as entered, with their `qty_alokasi`; the WO carries what is still asked of the gudang (`qty_diminta`, starting at `qty_alokasi` and lowered by a cancel) and what was found (`qty_ketemu`), so short or cancelled lines never rewrite the order. A line allocated 0 gets no WO line, and an order with every line at 0 gets no WO at all (owner, 2026-12-12). Each line's claims are [reservasi](../stock/reservasi.md) rows. State is derived (`work_order_state`): PROSES_GUDANG ("Proses Gudang", was PICKING) until checkout; READY after checkout until load; IN_DELIVERY after load (StockLog to `DLV01` under the WO id); CLOSED after the agreement, a DE, a checkout that found nothing, or cancelling every line. At the agreement, stock goes from `DLV01` to `OUT01`; for a KO it also lands in the KonsinyasiStock of the customer's [KonsinyasiLokasi](../masters/konsinyasi-lokasi.md). [Pending release](../../processes/pending-release.md) (after a receipt, a cancel, a return, an incoming Pindah barang or a kembali) creates WOs automatically.

## Shape

- Header: dokumen PK, order FK → ReferenceDocument (SO/TO/KO/OO only), tanggal. `backend/core/models/documents.py:609`
- Lines: unique per barang, qty_diminta, qty_ketemu ≥ 0. `backend/core/models/documents.py:632`
- Created by `create_work_order` inside `allocate`, in the same transaction as the order's allocation. `backend/core/sales/reserve.py:137`, `backend/core/sales/reserve.py:78`
- State. `backend/core/sales/state.py:41`
- Steps: cancel, checkout, load, agreement, faktur. `backend/core/sales/fulfillment.py:202`, `backend/core/sales/fulfillment.py:297`, `backend/core/sales/fulfillment.py:425`, `backend/core/sales/fulfillment.py:680`, `backend/core/sales/fulfillment.py:746`
- Pending release. `backend/core/sales/reserve.py:188`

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
| CSV confirm, pending release | creates |
| Work order page (cancel, checkout, print, load, agreement, faktur) | read / write |

## See

- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
