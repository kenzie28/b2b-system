---
type: object
cluster: outbound
universe: live
status: verified
verified: 2026-12-12 f89d575
entity: backend/core/models/documents.py:500
description: OD: what an outbound order asked for and did not get, written once at its allocation; one per order at most, review-only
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

A `min_qty_ditunggu` order only reaches allocation when every line meets its min, so it gets `STOCK_KURANG` (or `STOCK_KOSONG` on a min-0 line), never `DI_BAWAH_MIN_QTY`. Cancelling a PENDING order writes **no** OD. Prices are not copied: the order line keeps them. Review-only: there is no "reviewed" flag or action (owner left it open in review point 9).

## Shape

- Header: dokumen PK (`OD`), order OneToOne → ReferenceDocument (SO / KO / TO / OO only, `_validate_order_link`), tanggal of the allocation. `backend/core/models/documents.py:500`
- Lines: unique per barang; snapshot `qty_diminta`, `min_qty_diminta` (NULL on OO), `qty_komputer`, `qty_alokasi`; `qty_ditolak = qty_diminta − qty_alokasi > 0` (check constraints); `alasan`. `backend/core/models/documents.py:524`
- Written only by `allocate`, which also writes one [Saran Purchase Order](../inbound/saran-purchase-order.md) per OD line (owner, 2026-12-12). `backend/core/sales/reserve.py:160`
- Line rule: `line_allocation`. `backend/core/sales/reserve.py:62`
- Read API: list with filters `type`, `customer`, `online_store`, `order`, `tanggal_dari`, `tanggal_sampai`; detail. `backend/core/sales/ditolak.py:25`, `backend/core/sales/views.py:163`, `backend/core/sales/views.py:170`

## Connected to

- **owns:** OrderDitolakDetail
- **owned-by:** one order ([outbound-orders](outbound-orders.md), [online-order](online-order.md)) through [reference-document](../documents/reference-document.md)
- **joins:** [saran-purchase-order](../inbound/saran-purchase-order.md) (one per OD line, same transaction); [work-order](work-order.md) (written in the same allocation; an order with every line rejected has an OD and no WO, and is CLOSED)
- **looks-like-but-is-not:** [delivery-edit](delivery-edit.md) (a correction after delivery); a cancelled order (BATAL has no OD)

## If you change this

- **Hits:** `allocate` and `line_allocation`; Saran Purchase Order (`create_for`); the CSV preview (`allocation_preview`); `ditolak.py` and its views; `OrderDitolakPages.tsx`, order detail link, `ALASAN_LABELS` in `admin-frontend/src/sales/api.ts`; seed allocation cases; `test_sales.py` allocation tests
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
