---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/outbound.py:173
description: OD: what an outbound order asked for and did not get, written at its allocation and modified when an opname count decides it again; one per order at most, lines only grow; review-only
---

# OrderDitolak (OD)

The shortfall of one outbound order. Code: `OrderDitolak`, `OrderDitolakDetail`; document type `OD`. Sidebar: Penjualan → Order Ditolak.

## Why this shape

**Decision (owner, 2026-12-12, `docs/design/order-ditolak.md`):** every SO / KO / TO / OO is decided when it is created (or when it leaves PENDING), and what could not be filled is kept, not silently dropped as the old stock check did. Every CSV line stays an order detail, with `qty_komputer` and `qty_alokasi`; an OD line records only the selisih, so `qty_diminta − qty_alokasi` on the order line always equals the OD line's `qty_ditolak` (0 when there is none). An order gets **at most one** OD (OneToOne to the order), written in the same transaction as the allocation. Alasan:

| Alasan | When |
|---|---|
| `STOCK_KOSONG` | computer stock 0: line rejected, `qty_alokasi = 0` |
| `DI_BAWAH_MIN_QTY` | SO / KO / TO, computer stock below `min_qty_diminta`: line rejected |
| `STOCK_KURANG` | line accepted short: `qty_alokasi = qty_komputer < qty_diminta` |

**Decision (owner, 2026-12-17): decided again, the OD is modified, never a second one.** When an [opname](../../processes/opname.md) count leaves a rak below its open reservasi, the newest order holding them is decided again as if it had just come in. Once refused, always refused: a line gets at most `qty_diminta` minus what its OD line already refuses, so an OD line only grows. A line that refuses more takes the new decision's snapshot (`qty_komputer`, `qty_alokasi`, `qty_ditolak`, alasan) and its saran grows; a line refused for the first time is added with a new saran; the header's `tanggal` becomes the latest decision's. An order sent back to PENDING keeps its OD, and the allocation that later releases it modifies the same OD.

A `min_qty_ditunggu` order only reaches allocation when every line meets its min, so it gets `STOCK_KURANG` (or `STOCK_KOSONG` on a min-0 line), never `DI_BAWAH_MIN_QTY`. Cancelling a PENDING order writes **no** OD. Prices are not copied: the order line keeps them. Review-only: there is no "reviewed" flag or action (owner left it open in review point 9).

## Shape

- Header: dokumen PK (`OD`), order OneToOne → ReferenceDocument (SO / KO / TO / OO only, `_validate_order_link`), tanggal of the latest decision. `backend/core/models/outbound.py:173`
- Lines: unique per barang; snapshot `qty_diminta`, `min_qty_diminta` (NULL on OO), `qty_komputer`, `qty_alokasi`; `qty_ditolak = qty_diminta − qty_alokasi > 0` (check constraints); `alasan`. `backend/core/models/outbound.py:201`
- Written only by `allocate` through `_write_order_ditolak`, which also writes one [Saran Purchase Order](../inbound/saran-purchase-order.md) per OD line (owner, 2026-12-12) and grows it when the line grows. `backend/core/sales/reserve.py:266`, `backend/core/sales/reserve.py:229`
- Line rule: `line_allocation`, capped by the OD line in `allocate`. `backend/core/sales/reserve.py:71`
- Read API: list with filters `type`, `customer`, `online_store`, `order`, `tanggal_dari`, `tanggal_sampai`; detail. `backend/core/sales/ditolak.py:25`, `backend/core/sales/views.py:157`, `backend/core/sales/views.py:164`

## Connected to

- **owns:** OrderDitolakDetail
- **owned-by:** one order ([outbound-orders](outbound-orders.md), [online-order](online-order.md)) through [reference-document](../documents/reference-document.md)
- **joins:** [saran-purchase-order](../inbound/saran-purchase-order.md) (one per OD line, same transaction); [work-order](work-order.md) (written in the same allocation; an order with every line rejected has an OD and no WO, and is CLOSED)
- **looks-like-but-is-not:** [delivery-edit](delivery-edit.md) (a correction after delivery); a cancelled order (BATAL has no OD)

## If you change this

- **Hits:** `allocate`, `_write_order_ditolak` and `line_allocation`; the opname reprocess (`reprocess`); Saran Purchase Order (`create_for`, `grow`); the CSV preview (`allocation_preview`); `ditolak.py` and its views; `OrderDitolakPages.tsx`, order detail link, `ALASAN_LABELS` in `admin-frontend/src/sales/api.ts`; seed allocation cases; `test_sales.py` allocation tests
- **Does not hit:** stock; an OD claims and moves nothing (its saran orders nothing either until a PO is made)

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Order Ditolak (list, detail) | read |
| Order detail → Order Ditolak link | read |
| CSV preview | shows the qty_ditolak and alasan each line would get |

## See

- Design: `docs/design/order-ditolak.md`
- Source: [ditolak.py](../../../backend/core/sales/ditolak.py), [reserve.py](../../../backend/core/sales/reserve.py)
