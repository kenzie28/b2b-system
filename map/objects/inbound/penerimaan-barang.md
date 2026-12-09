---
type: object
cluster: inbound
universe: schema-only
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/documents.py:227
description: PB goods receipt - one per PO, dpp_final/ppn_final, lines; adds stock at the gudang (spec)
---

# PenerimaanBarang and PenerimaanBarangDetail

The goods receipt for a PO. Product: PB, "penerimaan barang".

## Why this shape

It is a one-to-one with the PO, so "received twice" is impossible at the DB level. The PB has no `tanggal`; its document date is `dokumen.dibuat`. Per the spec, posting a PB adds qty to the gudang's `Stock` row and updates Barang cost, arrival dates and `BarangSupplier`.

## Shape

- dokumen PK, purchase_order OneToOne PROTECT (`penerimaan`), dpp_final, ppn_final. `backend/core/models/documents.py:227`
- Detail: unique (PB, barang), qty > 0, dpp, ppn. `backend/core/models/documents.py:247`
- No lokasi field, by design: there is one warehouse, so every PB and PE lands on `LokasiStock.gudang()` ([lokasi-stock](../masters/lokasi-stock.md))

## Connected to

- **owns:** PenerimaanBarangDetail
- **owned-by:** [purchase-order](purchase-order.md)
- **joins:** [barang](../masters/barang.md) (cost/dates), [stock](../stock/stock.md) (the gudang row)
- **looks-like-but-is-not:** [penerimaan-barang-edit](penerimaan-barang-edit.md), a correction that hangs off the PO, not the PB

## If you change this

- **Hits:** `Barang.hrg_beli_rata_rata` / `hrg_beli_terakhir` / dates, `BarangSupplier`, the Stock row (all per spec "Barang cost and supplier history" and "Stock"); PE (reads current receipt amounts)
- **Does not hit:** StockLog. The spec says PB/PE write no log, because a supplier is not a lokasi

## Surfaces

| Surface | Role |
|---|---|
| pembelian screens | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [pembelian-flow.md](../../../docs/pembelian-flow.md), "Receive the order"
