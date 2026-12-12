---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-12 f89d575
entity: backend/core/models/masters.py:203
description: A consignment store (not a LokasiStock), with its own KonsinyasiStock and KonsinyasiStockLog; KO fills it, KP and DE empty it
---

# KonsinyasiLokasi and KonsinyasiStock

A consignment store and the stock we still own there. Code: `KonsinyasiLokasi` (5-char id), `KonsinyasiStock`, `KonsinyasiStockLog`. Admin: Master → Konsinyasi Lokasi.

## Why this shape

**Decision (owner, 2026-12-12): konsinyasi is not a lokasi tipe.** The old `LokasiStock` tipe KONSINYASI is gone, and so is TOKO. A consignment store is its own master, so the owner can grow it separately ("minimal for now; more fields later").

**Decision (owner, 2026-12-12): consigned stock is still tracked, at the KonsinyasiLokasi.** The gudang's [stock](../stock/stock.md) and [stock-log](../stock/stock-log.md) treat a KO like every other delivered order: at the agreement the units go `DLV01` → `OUT01` and have left the gudang. `KonsinyasiStock` then holds what is at the store until a [KP](../outbound/konsinyasi-penjualan.md) reports it sold. Each change is a `KonsinyasiStockLog` row (signed qty, reference document, user), written only by `post_konsinyasi`, which refuses to go below zero.

Writers of KonsinyasiStock:

| Writer | qty | Reference |
|---|---|---|
| KO agreement: units from the truck and agreement extras | + | the WO, or the agreement DE |
| Delivery edit after close on a KO: more units | + | the DE |
| Delivery edit after close on a KO: fewer units (Salah Kirim back to the lantai, or Barang Rusak off OUT01) | − | the DE |
| KP line | − | the KP |

A delivery edit that returns units checks KonsinyasiStock, not OUT01: the units must still be at the store.

A KO needs exactly one active KonsinyasiLokasi for its [lokasi-customer](lokasi-customer.md) (`konsinyasi_lokasi_for`). Otherwise the order is Blocked, and the agreement is refused.

## Shape

- KonsinyasiLokasi: id (5 alnum), nama, customer_lokasi FK (required), aktif. `backend/core/models/masters.py:203`
- KonsinyasiStock: unique (barang, lokasi), qty ≥ 0. `backend/core/models/documents.py:1022`
- KonsinyasiStockLog: tanggal, barang, lokasi, reference_doc, qty ≠ 0, user. `backend/core/models/documents.py:1046`
- `konsinyasi_lokasi_for`, `konsinyasi_qty`, `post_konsinyasi`. `backend/core/sales/stock.py:191`, `backend/core/sales/stock.py:264`, `backend/core/sales/stock.py:271`
- Agreement and DE moves carry a signed `konsinyasi` qty; `_post_moves` applies it. `backend/core/sales/fulfillment.py:405`, `backend/core/sales/fulfillment.py:416`, `backend/core/sales/fulfillment.py:600`
- Registration: `SPECS['konsinyasi_lokasi']` (path `konsinyasi-lokasi`). `backend/core/registration/registry.py:222`
- Seed: `KNS01` at Toko Maju Blok B (PIC Dedi). `backend/core/management/commands/seed_test_data.py:228`

## Connected to

- **owns:** KonsinyasiStock, KonsinyasiStockLog
- **owned-by:** a [lokasi-customer](lokasi-customer.md)
- **joins:** [konsinyasi-penjualan](../outbound/konsinyasi-penjualan.md), [outbound-orders](../outbound/outbound-orders.md) (KO), [delivery-edit](../outbound/delivery-edit.md), [barang](barang.md), [reference-document](../documents/reference-document.md)
- **looks-like-but-is-not:** [lokasi-stock](lokasi-stock.md). It is not a place in the gudang, Pindah barang cannot reach it, and Opname does not count it

## If you change this

- **Hits:** `konsinyasi_lokasi_for` (orders, reserve, fulfillment); `_destination` / `_post_moves` / `_arrive` in fulfillment; `_parse_lokasi`, `_check_group`, `post_groups` in `core/sales/konsinyasi.py`; `KonsinyasiPages.tsx` picker (`konsinyasi-lokasi` master); `KONSINYASI_EXAMPLE` (`KNS01`); seed `ensure_konsinyasi` and `seed-test.py`
- **Does not hit:** `Stock` / `StockLog` rows, `lokasi_available_stock`, Pindah barang, Opname

## Surfaces

| Surface | Role |
|---|---|
| admin UI Master → Konsinyasi Lokasi | read / write |
| Penjualan → Konsinyasi Penjualan (lokasi picker) | read |
| Work order agreement and delivery edit previews (`konsinyasi` column) | read |

## See

- Source: [masters.py](../../../backend/core/models/masters.py), [documents.py](../../../backend/core/models/documents.py), [stock.py](../../../backend/core/sales/stock.py)
