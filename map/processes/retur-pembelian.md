---
type: process
status: verified
verified: 2026-12-18 d91e529
universe: live
description: Admin posts a PR to a supplier (barang it supplies, qty, dpp / ppn) -> unclaimed stock leaves the gudang at once, lantai first then rak; no picking yet; Nota Retur Pembelian CSV
consumes: [../objects/masters/supplier.md, ../objects/masters/barang.md, ../objects/stock/stock.md, ../objects/stock/reservasi.md]
produces: [../objects/retur/purchase-retur.md, ../objects/stock/stock-log.md, ../objects/stock/stock.md]
---

# Retur pembelian

Undamaged goods go back to a supplier: the admin posts one document, and the stock leaves the gudang in the same step.

## Input → Movement → Output

On Pembelian → Retur Pembelian → New, the admin picks the supplier and enters lines (barang, qty, dpp, ppn; by hand or Fill From CSV), with alasan, tanggal and keterangan. **Review** shows each line's **Tersedia** (unclaimed stock), with the dpp worked out when it is blank. **Post** writes the PR and takes each line's qty off the gudang: from the lantai first, then from the rak (moved to the lantai under the PR), and then the lantai row goes down. The detail page downloads the Nota Retur Pembelian CSV.

## Why this shape

**Owner decisions, 2026-12-18:** posted directly by the admin with no picking for now (a picking step will be added later), and undamaged goods only. The reasoning and the money rules are on [purchase-retur](../objects/retur/purchase-retur.md).

**Only unclaimed stock.** A PR takes only what no order has claimed (`drawable_rows`), so it can never leave a work order or held order short. Lowering stock never releases PENDING orders, so there is no release step.

## Steps

1. Validate (supplier, barang it supplies, qty within `tersedia`, money): `validate`. `backend/core/retur/pembelian.py:50`
2. Review: `preview`. `backend/core/retur/pembelian.py:149`
3. Post, in `the_gudang` and one transaction: `create`, `_take`. `backend/core/retur/pembelian.py:179`, `backend/core/retur/pembelian.py:160`
4. API under `/api/retur/pembelian/`: list, preview, detail, nota. `backend/core/retur/views.py:94`, `backend/core/retur/views.py:111`, `backend/core/retur/views.py:117`, `backend/core/retur/views.py:122`
5. Screen: `admin-frontend/src/retur/PurchaseReturPages.tsx`

## If you change this

- **Hits:** [stock](../objects/stock/stock.md) (lantai, rak), [stock-log](../objects/stock/stock-log.md), the warehouse picking it will get later ([picker](picker.md) pattern), [seed-test-data](seed-test-data.md)
- **Does not hit:** [pembelian](pembelian.md) prices and moving average; Saran Purchase Order; pending release

## Surfaces

| Surface | Role |
|---|---|
| Pembelian → Retur Pembelian | post, read, Nota Retur Pembelian |

## See

- Objects: [purchase-retur](../objects/retur/purchase-retur.md), [stock](../objects/stock/stock.md)
- Alongside: [pembelian](pembelian.md), [retur-customer](retur-customer.md)
- Source: [pembelian.py](../../backend/core/retur/pembelian.py)
