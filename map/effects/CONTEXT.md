# Change-impact index

If you are changing X, open these cards first. This is a catalog: the waterfalls live on the cards. If this index and a card disagree, fix the card.

## Changing something that exists

| If you are changing | Open | Watch for |
|---|---|---|
| a master's fields or id rule | the card in [masters](../objects/masters/_index.md), [master-registry](../objects/platform/master-registry.md) | the registry, seed and `docs/master-registration.md` must move together |
| a new column *kind* in registration | [master-registry](../objects/platform/master-registry.md), [master-registration](../processes/master-registration.md) | `parsing.py` and `admin-frontend/src/masters/fields.tsx` both need it |
| money / qty bounds, `UpperCaseCharField` | [partner-base](../objects/masters/partner-base.md) | every table migrates |
| `LokasiStock.Tipe`, or adding a second warehouse | [lokasi-stock](../objects/masters/lokasi-stock.md), [stock](../objects/stock/stock.md) | every stock flow branches on tipe; flows must use `LokasiStock.gudang()`, never a hardcoded id |
| document types or the id format | [reference-document](../objects/documents/reference-document.md), [document-header](../objects/documents/document-header.md) | `ORDER_DOCUMENT_TYPES`, `EDIT_DOCUMENT_TYPES`, the DB check |
| any document header | its card, [document-header](../objects/documents/document-header.md) | saving a detail line alone does not bump `update_terakhir` |
| stock rules (claims, logs, negatives) | [stock](../objects/stock/stock.md), [reservasi](../objects/stock/reservasi.md), [stock-log](../objects/stock/stock-log.md) | the PE floor check uses open `qty_sisa` |
| sign-in, session, permission | [hrd-session](../objects/platform/hrd-session.md), [sign-in](../processes/sign-in.md) | `dev.sh` stand-in, frontend `auth/` |
| proxy / deploy secrets | [api-key](../objects/platform/api-key.md) | nginx template, `docker/.env` |
| sample data | [seed-test-data](../processes/seed-test-data.md) | the `test.sh` reset id list |

## Building next (the path to a full inventory system)

Every document and stock table is **schema-only**: it is built and tested, and no flow writes it. The specs say what the flows do. Build in this order; each step's spec section and cards are listed.

**0. Close the spec gaps first.**
- None open. Closed on 2026-12-09: `BarangSupplier.hrg_beli_rata_rata` added; one warehouse (PB/PE land on `LokasiStock.gudang()`); `HIL01`/`OUT01` seeded; stale "Discrepancies" sections rewritten.

**1. A document API foundation.** Documents have no registry. Build one post service that allocates with `ReferenceDocument.buat`, saves the header and lines, locks the parent row and moves stock in one transaction, plus a frontend document shell. Cards: [reference-document](../objects/documents/reference-document.md), [document-header](../objects/documents/document-header.md), [hrd-session](../objects/platform/hrd-session.md) (creator).

**2. Pembelian** (`docs/pembelian-flow.md`): PO create / edit / cancel → PB receive (stock + barang cost) → PE correct → putaway (BP). Cards: [inbound](../objects/inbound/_index.md), [stock](../objects/stock/stock.md), [barang-pindah](../objects/stock/barang-pindah.md), [stock-log](../objects/stock/stock-log.md), [barang](../objects/masters/barang.md).

**3. Penjualan** (`docs/penjualan-flow.md`): SO/KO/TO/OO entry → stock check and SR → WO → cancel (BR) → checkout (RP, opname) → surat jalan print and load → DE → faktur file → KP. Cards: [outbound](../objects/outbound/_index.md), [stock](../objects/stock/_index.md).

**4. Outside consumers.** Once CI and deploy hosts exist, record every absolute path into this repo on the card it lands on. Deferred by the owner on 2026-12-09.

When a step ships: flip its cards to `universe: live`, add a process card, re-verify the Hits, regenerate the indexes.

## What points in from outside

Not recorded yet (step 4). Known outward pointer: `docker/deploy.sh` reads `../../hrd-system/docker/.env` (on [hrd-session](../objects/platform/hrd-session.md)).
