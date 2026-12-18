---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/masters.py:204
description: Stock places: the gudang's LANTAI (settings.GUDANG_ID), RAK, PACKING, and DELIVERY (DLV01, OUT01)
---

# LokasiStock

A place where stock can sit. Code: `LokasiStock`, 5-char id, `tipe` in RAK, DELIVERY, LANTAI, PACKING.

## Why this shape

Every quantity is a [stock](../stock/stock.md) row keyed by (barang, lokasi), so states like "on the truck" are lokasi too, not flags.

**Decision (owner, 2026-12-11): one gudang, no GUDANG tipe.** The gudang is not a row. Inside it, stock sits on the **LANTAI** (the floor: received, no rak yet) or on a **RAK**; a **PACKING** row is a packing area, which the warehouse app calls the checker area: the picker puts a work order there and the checker counts it (2026-12-17). There is one LANTAI, `settings.GUDANG_ID` (default `GDG01`): registration refuses LANTAI on any other id, and code reads the floor by that id. A RAK has no parent: the old `gudang` FK and its "RAK must have a GUDANG parent" rule are gone.

**Decision (owner, 2026-12-11): rusak and hilang are not lokasi.** The old HIL01 (lost) and RSK01 (damaged) rows are gone. Rusak and hilang stock is a [Barang Rusak / Barang Hilang](../stock/barang-rusak-hilang.md) document: it takes qty off a lokasi into an open balance and can be put back.

**Decision (owner, 2026-12-12): no TOKO or KONSINYASI tipe.** After a TO is handed over (`OUT01`), this system stops tracking that stock. A store's stock may come back into scope later, and the owner will design that then. A consignment store is a [KonsinyasiLokasi](konsinyasi-lokasi.md), with its own KonsinyasiStock. The `customer_lokasi` FK that only these tipes used is gone.

Code relies on these ids and tipes:

| Id / tipe | Role | Named in |
|---|---|---|
| `settings.GUDANG_ID` (default `GDG01`), tipe LANTAI | the gudang floor; every receipt lands here; Belum di rak | `backend/b2b_system/settings.py:199` |
| tipe RAK | shelves of the one gudang; on `lokasi_available_stock()` when active | `backend/core/stock.py:80` |
| tipe PACKING (e.g. `PCK01`) | checker areas; the picker's Selesai moves picks here, the load takes them | `backend/core/sales/picking.py:45` |
| `DLV01`, tipe DELIVERY | on the truck (load) | `backend/core/stock.py:37` |
| `OUT01`, tipe DELIVERY | handed to the customer | `backend/core/stock.py:38` |

Sellable (computer stock) is the active RAK rows in id order, then the LANTAI. No migration creates the LANTAI row: only the seed registers `GDG01`.

## Shape

- id, nama, tipe (default RAK), aktif. `backend/core/models/masters.py:204`
- Registration: LANTAI only for `settings.GUDANG_ID`; refuses to deactivate a RAK that still holds stock, and to change the tipe of a RAK that stands on the [Denah Gudang](../gudang/denah-gudang.md). `backend/core/registration/validation.py:219`, `backend/core/registration/records.py:337`, `backend/core/registration/records.py:352`
- A RAK may be tied to one rak drawn on the Denah Gudang (`DenahRak.lokasi`, OneToOne), on one blok only. The plan is a picture: nothing in stock, claims or allocation reads it. `backend/core/models/gudang.py:171`
- Warehouse roles for Pindah barang and Rusak / Hilang: LANTAI, RAK, RAK_NONAKTIF, PACKING. `backend/core/gudang/service.py:53`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [stock](../stock/stock.md), [stock-log](../stock/stock-log.md), [barang-pindah](../stock/barang-pindah.md), [barang-rusak-hilang](../stock/barang-rusak-hilang.md), [reservasi](../stock/reservasi.md), [tugas-opname](../gudang/tugas-opname.md), [denah-gudang](../gudang/denah-gudang.md) (RAK only)
- **looks-like-but-is-not:** [lokasi-customer](lokasi-customer.md), [konsinyasi-lokasi](konsinyasi-lokasi.md)

## If you change this

- **Hits:** `SPECS['lokasi_stock']` and the LANTAI rule in `validate_batch`; `DLV01` / `OUT01` in `core/stock.py`; `lokasi_available_stock` and computer stock; `role_of` / `ALLOWED` in gudang service; `the_gudang()` in purchasing (`backend/core/purchasing/service.py:493`); opname eligibility (`backend/core/opname/service.py:129`); `packing_areas` and the PACKING check in the picker (`core/sales/picking.py`); seed lokasi list and `test.sh --reset` ids; admin pickers that filter by tipe (the warehouse app's checker-area choice, `TugasOpnamePage.tsx` LANTAI); the Denah Gudang, which ties only tipe RAK (`core/gudang/denah.py` `parse_rak`, `rak_lokasi`) and locks the tipe of a placed rak
- **Does not hit:** [lokasi-customer](lokasi-customer.md), [konsinyasi-lokasi](konsinyasi-lokasi.md)

## Surfaces

| Surface | Role |
|---|---|
| admin UI Master → Stock lokasi | read / write |
| Gudang screens, order allocation, receipts | read |
| Gudang → Denah Gudang | read (RAK lokasi and their stock); ties a RAK to a drawn rak |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
