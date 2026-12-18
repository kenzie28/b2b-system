---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/models/outbound.py:286
description: Picking list for one order, written only by its allocation (revised or deleted when an opname count decides the order again); picked on the warehouse app (picker), counted blind (checker, final qty_ketemu + Surat Jalan); state derived from those posts and its logs
---

# WorkOrder (WO)

The picking list for one order. Code: `WorkOrder`, `WorkOrderDetail`.

## Why this shape

**Decision (owner, 2026-12-18): every copied Surat Jalan comes with a finished work order.** The [transformer](../../processes/transformer-sync.md) makes it with the Surat Jalan's lines (qty_order = qty_dipick = qty_ketemu) and no picker or checker. It never posted stock, so its state is not derived from posts: it reads IN_DELIVERY while its source order is still out with the store (konsinyasi `delivery` / `revisi`) and CLOSED otherwise. The picker's queue skips it.

The order keeps its lines as entered, with their `qty_alokasi`; the WO carries what is asked of the gudang (`qty_order`), what the picker brought (`qty_dipick`) and the final checked qty (`qty_ketemu`), so short lines never rewrite the order. A line allocated 0 gets no WO line, and an order with every line at 0 gets no WO at all (owner, 2026-12-12). Each line's claims are [reservasi](../stock/reservasi.md) rows.

**`qty_order` (owner, 2026-12-12, `docs/design/pending-reserve.md`):** renamed from `qty_diminta`. Once the order is allocated it **always equals the order line's `qty_alokasi`**: `allocate` checks it (`check_work_order`), and there is no manual cancel that could lower it.

**Made only at allocation (owner, 2026-12-13).** The WO's number and date must mark when the work really started: they will be used to measure employee performance. [Reserve stock](../../processes/pending-reserve.md) therefore holds its claims on the order and barang with no WO; `create_work_order` makes the WO at allocation and moves the held claims onto its lines. A PENDING or cancelled order has no WO. Migration `0007_reservasi_before_work_order` removed the earlier DITAHAN WOs.

**Revised by an opname count (owner, 2026-12-17).** When an [opname](../../processes/opname.md) count leaves a rak below the open reservasi on it, the newest order holding them is decided again before anyone picks it (opname runs in the morning). Its WO follows the new allocation (`revise_work_order`): `qty_order` drops to the new `qty_alokasi`, a line at 0 is removed, and with no line left the WO is deleted and the order is CLOSED. If the order turns PENDING, the WO is deleted with its document (`delete_work_order`); the allocation that later releases it makes a new WO. The cancelled qty is never on the WO, so it does not count as the picker's Hilang. A deleted WO's number can be given again to the next WO only when it was the same user's last document that day (`ReferenceDocument.buat` counts from the last id).

**Picked and checked on the warehouse app (owner, 2026-12-17).** The [picker](../../processes/picker.md) takes it (`picker`, `diterima`), and Selesai closes every reservasi and records the checker area (`selesai`, `packing`, per line `qty_dipick`). The [checker](../../processes/checker.md) takes it (`checker`, `checker_diterima`), counts blind, and Kirim sets the final `qty_ketemu` per line, makes its [Surat Jalan](surat-jalan.md) and sets `checker_selesai`. Only the picker who took it can finish its picking; the admin has no checkout and only watches. A worker never checks their own pick. The database enforces the order: a picker with `diterima`, `selesai` only with a picker, `packing` only when `selesai`, a checker only after `selesai`, `checker_selesai` only with a checker.

State is derived (`work_order_state`): PROSES_GUDANG ("Proses Gudang") until the picker's Selesai; PROSES_CHECKER ("Proses Checker") until the checker's Kirim; READY until load; IN_DELIVERY after load (StockLog to `DLV01` under the WO id); CLOSED after the agreement or a DE, or when the picker found nothing, or the checker counted nothing. A line's `qty_hilang` is the `qty_dibatal` of its reservasi before the check and `qty_order − qty_ketemu` after it. At the agreement, stock goes from `DLV01` to `OUT01`; for a KO it also lands in the KonsinyasiStock of the customer's [KonsinyasiLokasi](../masters/konsinyasi-lokasi.md). [Pending release](../../processes/pending-release.md) allocates orders automatically.

**A WO taken by an absent worker waits for them.** There is no admin release of a picker or checker yet.

## Shape

- Header: dokumen PK, order FK → ReferenceDocument (SO/TO/KO/OO only), tanggal; `picker`, `diterima`, `selesai`, `packing` (PACKING lokasi); `checker`, `checker_diterima`, `checker_selesai`; constraints on their order. `backend/core/models/outbound.py:286`, `backend/core/models/outbound.py:301`, `backend/core/models/outbound.py:320`
- Lines: unique per barang, `qty_order`, `qty_dipick` ≥ 0, `qty_ketemu` ≥ 0. `backend/core/models/outbound.py:366`, `backend/core/models/outbound.py:379`
- Migrations: `0005_work_order_qty_order` (rename, `qty_order = qty_alokasi`); `0007_reservasi_before_work_order` (DITAHAN removed); `0010_reservasi_qty` (picker fields from RP); `0012_checker_surat_jalan` (checker fields, `qty_dipick`, Surat Jalan for earlier finished WOs).
- Created only by `create_work_order` inside `allocate`; an opname reprocess revises it (`revise_work_order`) or deletes it (`delete_work_order`). `backend/core/sales/reserve.py:144`, `backend/core/sales/reserve.py:266`, `backend/core/sales/reserve.py:179`, `backend/core/sales/reserve.py:171`
- `qty_order == qty_alokasi` check. `backend/core/sales/reserve.py:207`
- State; missing per line. `backend/core/sales/state.py:45`, `backend/core/sales/state.py:75`
- Picker, checker. `backend/core/sales/picking.py:146`, `backend/core/sales/checking.py:207`
- Print, load, agreement, faktur. `backend/core/sales/fulfillment.py:202`, `backend/core/sales/fulfillment.py:268`, `backend/core/sales/fulfillment.py:506`, `backend/core/sales/fulfillment.py:572`
- Pending release; opname reprocess. `backend/core/sales/reserve.py:361`, `backend/core/sales/reserve.py:424`
- Copied work order state: `SYNCED_IN_DELIVERY` in `work_order_state` `backend/core/sales/state.py:45`; left out of `_waiting` `backend/core/sales/picking.py:40`

## Connected to

- **owns:** WorkOrderDetail, [reservasi](../stock/reservasi.md), [surat-jalan](surat-jalan.md)
- **owned-by:** one order ([outbound-orders](outbound-orders.md), [online-order](online-order.md))
- **joins:** [stock-log](../stock/stock-log.md) (picking and load use the WO as reference), [delivery-edit](delivery-edit.md), [stock-opname](../stock/stock-opname.md)
- **looks-like-but-is-not:** a stock move; the WO itself moves nothing, the logs written under its id do

## If you change this

- **Hits:** `state.py` (every order's state on every list); `WorkOrderPage.tsx`, `PrintPage.tsx`; the warehouse app's Picker and Checker; reports that use the WO's number or date (employee performance); order summary in `backend/core/sales/views.py:26`; packed-waiting logic in Pindah barang (`backend/core/gudang/service.py:265`); `seed-test.py`
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| CSV confirm, pending release | creates (the only way) |
| Warehouse app → Opname (a shortfall under its reservasi) | revises or deletes, before picking |
| Warehouse app → Picker, Checker | write (picking, the final qty) |
| Admin Work order page (progress, print, load, agreement, faktur) | read / write |

## See

- Design: `docs/design/pending-reserve.md`
- Process: [picker](../../processes/picker.md), [checker](../../processes/checker.md), [fulfillment](../../processes/fulfillment.md)
- Source: [fulfillment.py](../../../backend/core/sales/fulfillment.py)
