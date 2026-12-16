---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-13 PENDING
entity: backend/core/models/documents.py:705
description: Picking list for one order, written only by its allocation (CSV confirm or pending release), never earlier; qty_order = qty_alokasi; state derived from SR/RB/RP and logs
---

# WorkOrder (WO)

The picking list for one order. Code: `WorkOrder`, `WorkOrderDetail`.

## Why this shape

The order keeps its lines as entered, with their `qty_alokasi`; the WO carries what is asked of the gudang (`qty_order`) and what was found (`qty_ketemu`), so short lines never rewrite the order. A line allocated 0 gets no WO line, and an order with every line at 0 gets no WO at all (owner, 2026-12-12). Each line's claims are [reservasi](../stock/reservasi.md) rows.

**`qty_order` (owner, 2026-12-12, `docs/design/pending-reserve.md`):** renamed from `qty_diminta`. Once the order is allocated it **always equals the order line's `qty_alokasi`** and never changes: `allocate` checks it (`check_work_order`), and there is no manual cancel that could lower it any more. `qty_ketemu` is unchanged.

**Made only at allocation (owner, 2026-12-13).** The WO's number and date must mark when the work really started: they will be used to measure employee performance, so a WO made days before its order is allocated would give a wrong picture. [Reserve stock](../../processes/pending-reserve.md) therefore holds its claims on the order and barang with no WO; `create_work_order` makes the WO at allocation, claims what is not held yet and moves the held claims onto its lines. A PENDING or cancelled order has no WO. This replaces the DITAHAN state of 2026-12-12 (a WO made on the first Reserve press); migration `0007_reservasi_before_work_order` removed those WOs.

State is derived (`work_order_state`): PROSES_GUDANG ("Proses Gudang") until checkout; READY after checkout until load; IN_DELIVERY after load (StockLog to `DLV01` under the WO id); CLOSED after the agreement, a DE, or a checkout that found nothing. Closing by cancelling every line is gone with the manual cancel. At the agreement, stock goes from `DLV01` to `OUT01`; for a KO it also lands in the KonsinyasiStock of the customer's [KonsinyasiLokasi](../masters/konsinyasi-lokasi.md). [Pending release](../../processes/pending-release.md) (after a receipt, an order cancel that frees held stock, a return, an incoming Pindah barang or a kembali) allocates orders automatically.

## Shape

- Header: dokumen PK, order FK → ReferenceDocument (SO/TO/KO/OO only), tanggal. `backend/core/models/documents.py:705`
- Lines: unique per barang, `qty_order`, `qty_ketemu` ≥ 0. `backend/core/models/documents.py:728`
- Migration: rename `qty_diminta` → `qty_order`, then `qty_order = qty_alokasi` of the order line (undoes old manual cancels in test data). `backend/core/migrations/0005_work_order_qty_order.py`
- Created only by `create_work_order` inside `allocate`, in the same transaction as the order's allocation; held claims move onto its lines. `backend/core/sales/reserve.py:138`, `backend/core/sales/reserve.py:173`
- Migration: DITAHAN WOs removed, their claims kept on the order. `backend/core/migrations/0007_reservasi_before_work_order.py`
- `qty_order == qty_alokasi` check. `backend/core/sales/reserve.py:163`
- State. `backend/core/sales/state.py:39`
- Steps: checkout, load, agreement, faktur. `backend/core/sales/fulfillment.py:248`, `backend/core/sales/fulfillment.py:376`, `backend/core/sales/fulfillment.py:631`, `backend/core/sales/fulfillment.py:697`
- Pending release. `backend/core/sales/reserve.py:275`

## Connected to

- **owns:** WorkOrderDetail, [reservasi](../stock/reservasi.md)
- **owned-by:** one order ([outbound-orders](outbound-orders.md), [online-order](online-order.md))
- **joins:** [stock-log](../stock/stock-log.md) (load uses the WO as reference), [delivery-edit](delivery-edit.md), [stock-opname](../stock/stock-opname.md)
- **looks-like-but-is-not:** a stock move; the WO itself moves nothing, its SR/RP and logs do

## If you change this

- **Hits:** `state.py` (every order's state on every list); `WorkOrderPage.tsx`, `PrintPage.tsx`; reports that use the WO's number or date (employee performance); order summary in `backend/core/sales/views.py:32` (`qty_order`, `qty_reserved`); packed-waiting logic in Pindah barang (`backend/core/gudang/service.py:296`); `seed-test.py`
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| CSV confirm, pending release | creates (the only way) |
| Work order page (checkout, print, load, agreement, faktur) | read / write |

## See

- Design: `docs/design/pending-reserve.md`
- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
