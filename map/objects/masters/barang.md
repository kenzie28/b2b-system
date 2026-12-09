---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/masters.py:122
description: Barang (7-digit item) and BarangSupplier history; prices and arrival dates updated by receipts (spec)
---

# Barang and BarangSupplier

The item master: 7-digit id, unit, prices, suppliers. Code: `Barang`, `BarangSupplier` (through table for supplier history).

## Why this shape

Every document line and stock row points at Barang with PROTECT, so a barang that has moved can never be deleted. Registration sets only the identity fields and `supplier_default`. `supplier_terakhir`, `supplier_history`, last-purchase price and arrival dates are meant to be updated by a goods receipt ([penerimaan-barang](../inbound/penerimaan-barang.md)), which is why the registry marks them read-only. There is no unit conversion: every qty is in `satuan`.

## Shape

- id CharField 7 `numeric_id(7)`; barcode unique nullable; nama; satuan default PCS; is_import. `backend/core/models/masters.py:122`
- supplier_default FK (required), supplier_terakhir FK, supplier_history M2M through BarangSupplier. `backend/core/models/masters.py:131`
- hrg_beli_terakhir, hrg_beli_rata_rata, hrg_retail (money). Check: terakhir_datang ≥ pertama_datang. `backend/core/models/masters.py:158`
- `BarangSupplier`: unique (barang, supplier), first/last dates, hrg_beli_terakhir, hrg_beli_rata_rata (per-supplier moving average, written only by PB/PE posting). `backend/core/models/masters.py:96`
- Barang detail payload lists each link in `supplier_history`. `backend/core/registration/services.py:614`
- Registry `barang`, read_only supplier_terakhir / supplier_history. `backend/core/registration/registry.py:176`

## Connected to

- **owns:** BarangSupplier rows
- **owned-by:** none
- **joins:** [supplier](supplier.md); every `*Detail` line; [stock](../stock/stock.md), [stock-log](../stock/stock-log.md), [barang-pindah](../stock/barang-pindah.md), [stock-opname](../stock/stock-opname.md)
- **looks-like-but-is-not:** [stock](../stock/stock.md). Barang has no quantity; quantity is per (barang, lokasi) in Stock

## If you change this

- **Hits:** `SPECS['barang']`; ~10 detail tables' FKs; receipt rules in `docs/pembelian-flow.md` (price/date updates); seed ids 0001001–0001003 (`test.sh` reset list); `docs/domain-model.md`
- **Does not hit:** Stock rows. Registering a barang never creates stock (`docs/master-registration.md`)

## Surfaces

| Surface | Role |
|---|---|
| admin UI Barang screens | read / write |
| PB (spec) | updates price, dates, supplier history |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
