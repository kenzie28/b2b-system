---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-12 PENDING
entity: backend/core/models/documents.py:609
description: Picking list for one order, written by its allocation (CSV confirm or pending release) or earlier by Reserve stock (DITAHAN); qty_order = qty_alokasi; state derived from SR/RB/RP and logs
---

# WorkOrder (WO)

The picking list for one order. Code: `WorkOrder`, `WorkOrderDetail`.

## Why this shape

The order keeps its lines as entered, with their `qty_alokasi`; the WO carries what is asked of the gudang (`qty_order`) and what was found (`qty_ketemu`), so short lines never rewrite the order. A line allocated 0 gets no WO line, and an order with every line at 0 gets no WO at all (owner, 2026-12-12). Each line's claims are [reservasi](../stock/reservasi.md) rows.

**`qty_order` (owner, 2026-12-12, `docs/design/pending-reserve.md`):** renamed from `qty_diminta`. Once the order is allocated it **always equals the order line's `qty_alokasi`** and never changes: `allocate` checks it (`check_work_order`), and there is no manual cancel that could lower it any more. `qty_ketemu` is unchanged.

**DITAHAN (owner, 2026-12-12):** [Reserve stock](../../processes/pending-reserve.md) creates the WO of a PENDING order early, so its claims have a line to sit on. While the order is PENDING the WO is DITAHAN ("Ditahan", held) and `qty_order` is the qty reserved so far; checkout, print, load, agreement and the jenis alamat refuse it with a 409. At allocation `allocate` reuses this WO instead of making one, claims only the difference and sets `qty_order = qty_alokasi`; the WO goes to PROSES_GUDANG. If the order is cancelled instead, every open claim gets an RB and the WO stays as the record, state BATAL.

State is derived (`work_order_state`): BATAL when its order is batal; DITAHAN while its order is not allocated; else PROSES_GUDANG ("Proses Gudang") until checkout; READY after checkout until load; IN_DELIVERY after load (StockLog to `DLV01` under the WO id); CLOSED after the agreement, a DE, or a checkout that found nothing. Closing by cancelling every line is gone with the manual cancel. At the agreement, stock goes from `DLV01` to `OUT01`; for a KO it also lands in the KonsinyasiStock of the customer's [KonsinyasiLokasi](../masters/konsinyasi-lokasi.md). [Pending release](../../processes/pending-release.md) (after a receipt, an order cancel that frees held stock, a return, an incoming Pindah barang or a kembali) allocates orders automatically.

## Shape

- Header: dokumen PK, order FK → ReferenceDocument (SO/TO/KO/OO only), tanggal. `backend/core/models/documents.py:609`
- Lines: unique per barang, `qty_order`, `qty_ketemu` ≥ 0. `backend/core/models/documents.py:632`
- Migration: rename `qty_diminta` → `qty_order`, then `qty_order = qty_alokasi` of the order line (undoes old manual cancels in test data). `backend/core/migrations/0005_work_order_qty_order.py`
- Created by `create_work_order` inside `allocate`, in the same transaction as the order's allocation; or by `post_reserve` (DITAHAN), then reused by `allocate`. `backend/core/sales/reserve.py:142`, `backend/core/sales/reserve.py:160`, `backend/core/sales/reserve.py:403`
- `qty_order == qty_alokasi` check. `backend/core/sales/reserve.py:150`
- State; DITAHAN / BATAL from the order. `backend/core/sales/state.py:61`, `backend/core/sales/state.py:40`
- Steps: checkout, load, agreement, faktur. `backend/core/sales/fulfillment.py:251`, `backend/core/sales/fulfillment.py:379`, `backend/core/sales/fulfillment.py:634`, `backend/core/sales/fulfillment.py:700`
- Pending release. `backend/core/sales/reserve.py:269`

## Connected to

- **owns:** WorkOrderDetail, [reservasi](../stock/reservasi.md)
- **owned-by:** one order ([outbound-orders](outbound-orders.md), [online-order](online-order.md))
- **joins:** [stock-log](../stock/stock-log.md) (load uses the WO as reference), [delivery-edit](delivery-edit.md), [stock-opname](../stock/stock-opname.md)
- **looks-like-but-is-not:** a stock move; the WO itself moves nothing, its SR/RP and logs do

## If you change this

- **Hits:** `state.py` (every order's state on every list); `WorkOrderPage.tsx` (DITAHAN banner), `PrintPage.tsx`; order summary in `backend/core/sales/views.py:32` (`qty_order`, `qty_reserved`); packed-waiting logic in Pindah barang (`backend/core/gudang/service.py:296`); `seed-test.py` (a DITAHAN WO)
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| CSV confirm, pending release | creates or (DITAHAN) allocates |
| Reserve stock (order list, PENDING order page) | creates DITAHAN |
| Work order page (checkout, print, load, agreement, faktur; DITAHAN banner, every action off) | read / write |

## See

- Design: `docs/design/pending-reserve.md`
- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
