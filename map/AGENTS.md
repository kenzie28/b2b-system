# b2b-system map

A System map of this repo. Object cards cover the nouns; process cards cover the flows that run; an index lists what each change hits. The code stays the source of truth; cards cite it and record the decisions behind it.

## Where things live

| Folder | What it holds |
|---|---|
| [CONTEXT.md](CONTEXT.md) | how to walk the map, and what each universe means |
| [objects/](objects/CONTEXT.md) | one card per model, in clusters: masters, documents, inbound, outbound, stock, gudang, platform |
| [effects/](effects/CONTEXT.md) | "changing X: open these cards", known drift, what points in from outside |
| [processes/](processes/CONTEXT.md) | the 13 flows that run: System Controls, sign-in, registration, seed, Pembelian, order CSV → stock check → fulfillment, waiting retry, KP, Pindah barang, Cetak Barcode, Tugas Opname |
| [_meta/schema.md](_meta/schema.md) | card types, frontmatter, the four universes |
| `_templates/`, `_tools/` | card starters; `index.py` and `links.py` |

## Glossary (product word = code name)

| Word | Meaning | Code |
|---|---|---|
| Barang | item / SKU, 7-digit id | `Barang` |
| Lokasi stock | a stock place: the gudang (`settings.GUDANG_ID`, default `GDG01`), rak (shelf, under the gudang), toko, konsinyasi, delivery | `LokasiStock` |
| Lokasi customer | a customer's store + ship-to address | `LokasiCustomer` |
| PIC | contact person | `SupplierPIC`, `CustomerPIC` |
| Pembelian | purchasing (inbound); sidebar "Pembelian" | PO, PB, PE |
| PB / Penerimaan barang | goods receipt against a PO | `PenerimaanBarang` |
| PE | correction of a receipt (Salah Kirim / Barang Rusak) | `PenerimaanBarangEdit` |
| Penjualan | sales (outbound); sidebar group "Penjualan" | SO, KO, TO, OO, WO, DE, KP |
| Konsinyasi | consignment: KO sends stock, KP reports monthly sales | `KonsinyasiOrder`, `KonsinyasiPenjualan` |
| WO | work order: the picking list for one order | `WorkOrder` |
| SR / BR / RP | claim stock / cancel a claim / pack a claim | `StockReservasi`, `BatalReservasi`, `ReservasiPacking` |
| BP / Pindah barang | move stock between lokasi | `BarangPindah` |
| Belum di rak | stock on the gudang row, not yet put on a rak | `Stock` rows at the gudang |
| DE | delivery correction | `DeliveryEdit` |
| Opname | stock count; Tugas Opname assigns who counts what | `StockOpname`, `TugasOpname` |
| Surat jalan | delivery note (spec only; no model) | none |
| dibuat / batal | created / cancelled | on `ReferenceDocument` |

## Status at a glance

Rebuilt on main, cards verified 2026-12-11 against `de84361`. Every model card is live: Pembelian (PO, PB, PE), Penjualan (orders from CSV only, WO, claims, DE, KP), Gudang (Pindah barang, barcodes) and Opname (Tugas Opname). Not built: opname counting screens, surat jalan. Open owner question: the "one gudang" rule is only partly enforced, see [lokasi-stock](objects/masters/lokasi-stock.md).
