---
type: object
cluster: retur
universe: live
status: verified
verified: 2026-12-18 PENDING
entity: backend/core/models/retur.py:62
description: SR / OR / KR / TR: undamaged goods a customer sends back, entered by the admin against one order (SR, OR) or a lokasi (KR, TR); moves nothing until the warehouse app's Retur count; state is derived (Diajukan, Sedang Dihitung, Selesai, Batal)
---

# Customer retur (SR, OR, KR, TR)

Goods that come back to the gudang from a customer. Four documents share one abstract base: `SalesRetur` (SR, one Sales Order), `OnlineRetur` (OR, one Online Order), `KonsinyasiRetur` (KR, one konsinyasi lokasi), `TransferRetur` (TR, one lokasi customer, pooled over its Transfer Orders). Each has a `…Detail` line table. Sidebar: Penjualan → Retur.

## Why this shape

**Decisions (owner, 2026-12-18):**

- **One document per source, four codes.** The admin asked for SR, KR, TR and OR document codes. A retur names exactly one sumber, so each kind is its own table with a real foreign key: SR → SalesOrder, OR → OnlineOrder, KR → KonsinyasiLokasi, TR → LokasiCustomer. They share `CustomerRetur` / `CustomerReturDetail` and are always edited together, so they share this card.
- **Undamaged goods only.** Every counted unit goes back to the lantai (`settings.GUDANG_ID`, Belum di rak) as sellable stock. Barang Rusak is not handled by a retur yet.
- **The admin enters every retur, including KR.** There is no customer tiket and no konsinyasi-style self-entry. A KR names the konsinyasi lokasi, not a KO, because konsinyasi stock is pooled at the lokasi.
- **TR is pooled over the lokasi customer.** Transfer stock at a customer's lokasi is not tied to one TO, so a TR caps at what every delivered TO of that lokasi still has there.
- **Delivery Edit after close stays, and it shares one cap with the retur (option A).** A retur claims its qty from the moment it is entered, so a later DE or KP cannot take the same units: see [delivery-edit](../outbound/delivery-edit.md).
- **No price snapshot on the line.** SR and OR order lines never change after allocation, so the Nota Retur reads msrp / diskon (SR) or hrg_jual / diskon_nominal (OR) from them. KR and TR have no nota.
- **No RETUR lokasi.** A count posts OUT01 → lantai straight away; nothing is parked in between.

**State is derived, never stored**, as for orders: `batal` → BATAL; `dihitung` set → SELESAI; `penghitung` set → SEDANG_DIHITUNG; else DIAJUKAN. The constraints keep them consistent: a counted retur has a penghitung and `diterima`, and a cancelled one was never counted.

**What a retur holds (the shared cap).** An open retur holds its `qty_diajukan`; a counted one holds its `qty_diterima`; a cancelled one holds nothing.

- SR / OR: `current_delivered` of the order's work order (after every DE) minus what its SR / OR hold.
- TR: the same, summed over every handed-over TO of the lokasi customer.
- KR: the KonsinyasiStock at the lokasi minus the KR that are not counted yet (a counted KR has already left KonsinyasiStock).
- Every kind also needs the units still on OUT01, after every retur that is not counted yet.

## Shape

- `AlasanRetur`: SALAH_KIRIM, TIDAK_LAKU, LAINNYA. `backend/core/models/retur.py:22`
- `CustomerRetur` (abstract): dokumen PK, tanggal, alasan, keterangan (200), `batal`, `penghitung` (user, set at Hitung Retur), `diterima`, `dihitung`; the constraints come from `customer_retur_constraints`. `backend/core/models/retur.py:62`, `backend/core/models/retur.py:28`
- `CustomerReturDetail` (abstract): barang, `qty_diajukan` > 0, `qty_diterima` (null until counted, 0..qty_diajukan), unique per (retur, barang). `backend/core/models/retur.py:89`, `backend/core/models/retur.py:49`
- Concrete tables: `SalesRetur` `backend/core/models/retur.py:101`, `OnlineRetur` `backend/core/models/retur.py:122`, `KonsinyasiRetur` `backend/core/models/retur.py:143`, `TransferRetur` `backend/core/models/retur.py:165`, with their details
- Kinds, sumber field and nota flag: `KINDS`. `backend/core/retur/customer.py:76`
- State: `retur_state`. `backend/core/retur/customer.py:97`
- Cap: `bisa_diretur`, `_retur_qty`, `_transfer_delivered`, `open_out01`, `konsinyasi_tersedia`, `delivery_edit_floor`. `backend/core/retur/customer.py:175`, `backend/core/retur/customer.py:125`, `backend/core/retur/customer.py:139`, `backend/core/retur/customer.py:153`, `backend/core/retur/customer.py:165`, `backend/core/retur/customer.py:194`
- Migration: `backend/core/migrations/0017_retur.py`

## Connected to

- **owns:** SalesReturDetail, OnlineReturDetail, KonsinyasiReturDetail, TransferReturDetail
- **owned-by:** [reference-document](../documents/reference-document.md) (SR, OR, KR, TR)
- **joins:** [outbound-orders](../outbound/outbound-orders.md) (SR → SO, TR pools TO), [online-order](../outbound/online-order.md) (OR → OO), [konsinyasi-lokasi](../masters/konsinyasi-lokasi.md) (KR, KonsinyasiStock), [lokasi-customer](../masters/lokasi-customer.md) (TR), [work-order](../outbound/work-order.md) (`current_delivered`), [stock-log](../stock/stock-log.md) (OUT01 → lantai at the count), [akses-gudang](../platform/akses-gudang.md) (Retur tick)
- **looks-like-but-is-not:** [delivery-edit](../outbound/delivery-edit.md) (corrects what was delivered and moves stock at once, not counted; the two share one cap); [purchase-retur](purchase-retur.md) (goods going out to a supplier)

## If you change this

- **Hits:** `core/retur/customer.py` (cap, entry, nota), `core/retur/counting.py` (the warehouse count), the DE floor in `_delivery_edit_plan` and the KO availability in `_delivery_edit_moves` (`core/sales/fulfillment.py`), the KP check `_check_group` (`core/sales/konsinyasi.py`), the order detail's `retur` / `can_retur` (`core/sales/views.py`), `admin-frontend/src/retur/`, `warehouse-frontend/src/screens/Retur.tsx`, the seed's `retur()`, `test_retur.py`
- **Does not hit:** allocation, reservasi, Saran Purchase Order, prices

## Surfaces

| Surface | Role |
|---|---|
| Penjualan → Retur (list, New Retur, detail) | writes (enter, cancel); reads; Nota Retur CSV (SR, OR) |
| Order detail (SO, OO) | read (Retur links); Create Retur |
| Work order → Create Delivery Edit | read (Min column: what the retur hold) |
| Warehouse app → Retur | count |

## See

- Process: [retur-customer](../../processes/retur-customer.md)
- Source: [retur.py](../../../backend/core/models/retur.py), [customer.py](../../../backend/core/retur/customer.py), [counting.py](../../../backend/core/retur/counting.py)
