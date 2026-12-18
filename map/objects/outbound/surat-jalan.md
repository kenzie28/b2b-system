---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/outbound.py:394
description: Surat Jalan (SJ document) of a work order, made when the checker's count is accepted; lines = the checked qty; the admin prints it
---

# SuratJalan, SuratJalanDetail

The delivery note of a [work order](work-order.md). Code: `SuratJalan` (header, an `SJ` [ReferenceDocument](../documents/reference-document.md)) and `SuratJalanDetail` (its lines).

## Why this shape

**A model with an SJ document, made by the checker; the admin prints it (owner, 2026-12-17).** It used to be only a print of the work order. Now the [checker](../../processes/checker.md)'s accepted count makes it, in the same transaction that sets the work order's final qty, so the number on paper and `qty_ketemu` cannot differ: its lines are every barang counted above 0, with that count. The SJ id is the checker's (the document's user) and the date is the day of the check. The admin prints it from the work order page; the address and contact come from the order at print time (`jenis_alamat`), so an address fixed before the load still prints right.

**One per work order, or none.** A check that counted nothing closes the work order with no Surat Jalan; there is nothing to send.

**Older work orders.** Work orders finished before the checker existed (by the old checkout) got their Surat Jalan in migration `0012_checker_surat_jalan`: checked by their picker at their finish time, lines = their `qty_ketemu`.

## Shape

- SuratJalan: `dokumen` (SJ ReferenceDocument, PK), `work_order` (one-to-one), `tanggal`. `backend/core/models/outbound.py:394`
- SuratJalanDetail: `surat_jalan` FK, `barang` FK, `qty` > 0; unique (surat_jalan, barang). `backend/core/models/outbound.py:416`
- Made in `checking.selesai`. `backend/core/sales/checking.py:207`
- Printed by `print_data` (only with a Surat Jalan, in READY / IN_DELIVERY, or CLOSED once loaded). `backend/core/sales/fulfillment.py:202`, `backend/core/sales/fulfillment.py:196`
- Backfill for earlier work orders. `backend/core/migrations/0012_checker_surat_jalan.py`

## Connected to

- **owns:** its lines
- **owned-by:** [work-order](work-order.md)
- **joins:** [barang](../masters/barang.md)
- **looks-like-but-is-not:** a [delivery-edit](delivery-edit.md) (what the customer kept, after the delivery); the faktur CSV (accepted lines, for accounting)

## If you change this

- **Hits:** `PrintPage.tsx` (No. / Tanggal Surat Jalan, lines), `WorkOrderPage.tsx` (Surat Jalan row, print button), `can_print`, `seed-test.py` (checked work orders have one)
- **Does not hit:** stock (the Surat Jalan moves nothing; the load does)

## Surfaces

| Surface | Role |
|---|---|
| Warehouse app → Checker | write (Kirim) |
| Admin Work order page → Print Surat Jalan | read |

## See

- Process: [checker](../../processes/checker.md), [fulfillment](../../processes/fulfillment.md)
- Source: [outbound.py](../../../backend/core/models/outbound.py)
