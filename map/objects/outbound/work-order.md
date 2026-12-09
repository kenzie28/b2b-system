---
type: object
cluster: outbound
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:507
description: WO picking list for one SO/KO/TO/OO - qty_diminta, qty_ketemu per line; stock claims hang off its lines
---

# WorkOrder and WorkOrderDetail

The fulfilment document for one order: what to pick and what was found. Product: WO. The surat jalan is a print of it, not a model.

## Why this shape

`order` points at the generic `ReferenceDocument`, so one WO table serves four order types; `save()` restricts it to SO/TO/KO/OO. Claims (SR) attach to a WO **line** and a lokasi, so one line can draw from several racks. The spec posts one WO per order, but the model allows many.

## Shape

- dokumen PK, order FK ReferenceDocument (`work_orders`), tanggal; `save()` → `_validate_order_link`. `backend/core/models/documents.py:507`
- Detail: unique (WO, barang), qty_diminta ≥ 0, qty_ketemu ≥ 0. `backend/core/models/documents.py:530`

## Connected to

- **owns:** WorkOrderDetail
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [outbound-orders](outbound-orders.md), [online-order](online-order.md), [reservasi](../stock/reservasi.md) (`claims` on lines), [delivery-edit](delivery-edit.md)
- **looks-like-but-is-not:** a stock movement. A WO moves nothing; SR/RP/BP and their logs do

## If you change this

- **Hits:** StockReservasi FK to WorkOrderDetail; spec sections "Stock check", "Cancel a claim", "Checkout", "Surat jalan and load"
- **Does not hit:** the order's own lines

## Surfaces

| Surface | Role |
|---|---|
| penjualan screens, surat jalan print | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [penjualan-flow.md](../../../docs/penjualan-flow.md)
