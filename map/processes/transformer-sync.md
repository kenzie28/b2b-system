---
type: process
status: verified
verified: 2026-12-18 d91e529
universe: live
description: Until cutover, the separate transformer copies app80 and konsinyasi into b2b at 05:00, 12:00 and 17:00 through POST /api/ingest/<entity>/; copied documents are records only, stock is set by Migrasi Stock
consumes: []
produces: [../objects/masters/barang.md, ../objects/masters/lokasi-customer.md, ../objects/outbound/outbound-orders.md, ../objects/outbound/work-order.md, ../objects/outbound/surat-jalan.md, ../objects/stock/migrasi-stock.md]
---

# Transformer sync

The old systems stay the masters until cutover; the transformer copies them one way into b2b, and b2b's ingest API writes what it sends.

## Input → Movement → Output

The transformer (its own repo in `transformer/`, not tracked by b2b) reads app80 (MariaDB, read-only user) and konsinyasi (`/api/transformer/`), maps each row to b2b's shape and POSTs batches to `/api/ingest/<entity>/`. Each handler upserts one row by its key (a master's id, a document's `no_sumber`) in its own savepoint and answers per row: created, updated, unchanged, batal, deleted, skipped or error. Masters go first, then stock, then documents.

## Why this shape

**Decision (owner, 2026-12-18): one-way copy, three times a day, until cutover.** app80 and konsinyasi stay the masters; one person reads b2b meanwhile, with no edit lock. At cutover the transformer, this API, `MigrasiStock`, `no_sumber` / `status_sumber` and the MIGRASI user's role go, and people start writing in b2b.

**Decision (owner, 2026-12-18): copied documents are records only.** A copied PO, PB, SO, KO, TO, OO, KP, WO, SJ or DE never posts stock, claims it or runs [pending-release](pending-release.md). Stock is matched separately: app80 `sr_brg.saldo_akhir` at `sr_brg.lokasi` and konsinyasi `StokCabang`, as [Migrasi Stock](../objects/stock/migrasi-stock.md). A copied order that is still open in app80 (pos N) stays PENDING, so at cutover b2b's own flow allocates it when stock arrives.

**Decision (owner, 2026-12-18): cancelled documents.** A document already cancelled at the source never comes over (`skipped`). One that is cancelled later: SO, KO, TO and PO get `batal`; PB, SJ (with its WO), OnlineOrder and KP are deleted.

What each document becomes:

| Source | b2b | Allocation |
|---|---|---|
| app80 `sl_sorder` + its `sl_jual` (or `sl_revjl` when revised) | SO + finished WO + SJ | open (N) with no SJ: PENDING; else qty_alokasi = SJ qty |
| app80 `sr_mo` + its `sr_mc` | TO + finished WO + SJ | as SO |
| konsinyasi PurchaseOrder | KO; from delivery on + finished WO + SJ (qty_gudang, dated `tanggal_delivery`); at selesai a DE when qty_final ≠ qty_gudang | proses_gudang / proses_surat_jalan: PENDING; else qty_alokasi = qty_gudang |
| app80 `sl_struk` (TOKOPEDIA B2B, platform TIKTOK) | OO | allocated in full, no WO: CLOSED |
| app80 `sr_po` / `sr_pb` (kt_pb PBR) | PO / PB | — |
| konsinyasi Penjualan, one per (cabang, periode) | KP | — |

A copied short SJ stays short and makes no Order Ditolak (owner: often out of stock).

What cannot come over is reported, not forced. Examples: a document whose barang or supplier is not in b2b, a PPCB store, a retur receipt (`no_po` such as "Retur AC"), a document with no lines. The transformer drops emails b2b would refuse and keeps the rest of the row. It writes every skip and every b2b error into its run report (`deploy.sh --report`), and sends a refused row again on the next run.

## Steps

1. Key check: 404 while `TRANSFORMER_KEY` is blank, 401 without a matching `X-Transformer-Key` (on top of `X-Api-Key`); gzip JSON body `{"rows": [...]}`. `backend/core/ingest/views.py:51`, `backend/core/ingest/views.py:28`, `backend/b2b_system/settings.py:199`
2. One savepoint per row, one result per row. `backend/core/ingest/entities.py:180`
3. Masters: supplier / customer with PICs (first sent is the default, PICs no longer sent go non-aktif), lokasi customer, konsinyasi lokasi, lokasi stock, barang (`aktif = blokir == 0`). `backend/core/ingest/entities.py:342`
4. Stock and konsinyasi stock as Migrasi Stock. `backend/core/ingest/entities.py:403`, `backend/core/ingest/entities.py:467`
5. Documents, by the MIGRASI user, dated at the source date: PO, PB, outbound orders with their SJ / WO / DE, OO, KP. `backend/core/ingest/entities.py:72`, `backend/core/ingest/entities.py:593`, `backend/core/ingest/entities.py:643`, `backend/core/ingest/entities.py:814`, `backend/core/ingest/entities.py:728`, `backend/core/ingest/entities.py:778`, `backend/core/ingest/entities.py:895`, `backend/core/ingest/entities.py:935`
6. First load without HTTP: `manage.py ingest_file <entity> <file.json.gz>`. `backend/core/management/commands/ingest_file.py:1`

## If you change this

- **Hits:** `HANDLERS` and the transformer's mappers together (the payload is their contract); `work_order_state` for copied work orders; the picker's `_waiting`; LokasiCustomer ids; `ReferenceDocument.buat`
- **Does not hit:** stock posting, claims, pending release, Order Ditolak

## Surfaces

| Surface | Role |
|---|---|
| `POST /api/ingest/<entity>/` (transformer only) | write |
| `manage.py ingest_file` | write (first load) |
| Order detail: No. Sumber | read |

## See

- Objects: [migrasi-stock](../objects/stock/migrasi-stock.md), [reference-document](../objects/documents/reference-document.md), [work-order](../objects/outbound/work-order.md), [lokasi-customer](../objects/masters/lokasi-customer.md), [barang](../objects/masters/barang.md)
- Source: [entities.py](../../backend/core/ingest/entities.py), [views.py](../../backend/core/ingest/views.py); the plan: `transformer-plan.md` at the repo root; the transformer repo: `transformer/` (not tracked)
