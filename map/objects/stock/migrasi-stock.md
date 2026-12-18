---
type: object
cluster: stock
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/models/stock.py:208
description: MS: the transformer setting b2b stock (and konsinyasi stock) to match app80 / konsinyasi until cutover; one per ingest batch, lines before → after
---

# MigrasiStock (MS)

Stock set to match the old systems while the [transformer](../../processes/transformer-sync.md) runs. Code: `MigrasiStock`, `MigrasiStockDetail`.

## Why this shape

**Decision (owner, 2026-12-18): stock is matched, not posted from copied documents.** app80's book stock is `sr_brg.saldo_akhir` (its `stock` table is ignored), at the barang's rak `sr_brg.lokasi`; konsinyasi's is `StokCabang`. The first run is the opening balance; every run after sets only the barang whose stock changed. All by the MIGRASI user.

For a barang, the rows sent are its whole RAK and LANTAI stock: a RAK or LANTAI row not sent goes to 0, so a barang that moved rak in app80 moves in b2b. Konsinyasi stock is set one (barang, konsinyasi lokasi) at a time and also writes a KonsinyasiStockLog on the MS. Like BK and PB, it changes stock rows directly and writes no StockLog (a StockLog needs two lokasi). One MS per batch; a batch that changes nothing leaves none.

## Shape

- dokumen PK (type MS), keterangan; lines: barang, lokasi or konsinyasi_lokasi (exactly one), qty_sebelum, qty_sesudah ≥ 0. `backend/core/models/stock.py:208`
- Writers: `ingest_stock`, `ingest_konsinyasi_stock`. `backend/core/ingest/entities.py:403`, `backend/core/ingest/entities.py:467`

## Connected to

- **owns:** none
- **owned-by:** [barang](../masters/barang.md)
- **joins:** [stock](stock.md), [lokasi-stock](../masters/lokasi-stock.md), [konsinyasi-lokasi](../masters/konsinyasi-lokasi.md), [reference-document](../documents/reference-document.md)
- **looks-like-but-is-not:** [barang-ketemu](barang-ketemu.md) or an opname count; it is not a count, and it goes at cutover

## If you change this

- **Hits:** computer stock (it raises and lowers sellable rows); the transformer's stock mapper
- **Does not hit:** StockLog, claims, pending release

## Surfaces

| Surface | Role |
|---|---|
| `POST /api/ingest/stock/`, `/api/ingest/konsinyasi_stock/` | write |

## See

- Process: [transformer-sync](../../processes/transformer-sync.md)
- Source: [entities.py](../../../backend/core/ingest/entities.py)
