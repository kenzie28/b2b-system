# b2b-system map

A System map of this repo. Object cards cover the nouns, process cards cover the flows that run, and an index lists what each change hits. The code and `docs/` stay the source of truth; cards cite them.

## Where things live

| Folder | What it holds |
|---|---|
| [CONTEXT.md](CONTEXT.md) | how to walk the map, and what each universe means |
| [objects/](objects/CONTEXT.md) | one card per model, in clusters: masters, documents, inbound, outbound, stock, platform |
| [processes/](processes/CONTEXT.md) | flows that run today: sign-in, master registration, seed |
| [effects/](effects/CONTEXT.md) | "changing X: open these cards", plus the build order for spec-only flows |
| [_meta/schema.md](_meta/schema.md) | card types, frontmatter, the four universes |
| `_templates/`, `_tools/` | card starters; `index.py` and `links.py` |

## Glossary (product word = code name)

| Word | Meaning | Code |
|---|---|---|
| Barang | item / SKU, 7-digit id | `Barang` |
| Lokasi stock | a stock place: the one gudang (warehouse floor, `GDG01`), rak (shelf), toko, konsinyasi, delivery, hilang (lost) | `LokasiStock` |
| Lokasi customer | a customer's store + ship-to address | `LokasiCustomer` |
| PIC | contact person | `SupplierPIC`, `CustomerPIC` |
| Pembelian | purchasing (inbound) | PO, PB, PE |
| PB / Penerimaan barang | goods receipt against a PO | `PenerimaanBarang` |
| PE | correction of a receipt (Salah Kirim / Barang Rusak) | `PenerimaanBarangEdit` |
| Penjualan | sales (outbound) | SO, KO, TO, OO, WO, DE |
| Konsinyasi | consignment: KO sends stock, KP reports monthly sales | `KonsinyasiOrder`, `KonsinyasiPenjualan` |
| WO | work order: the picking list for one order | `WorkOrder` |
| SR / BR / RP | claim stock / cancel a claim / pack a claim | `StockReservasi`, `BatalReservasi`, `ReservasiPacking` |
| BP | move stock between lokasi | `BarangPindah` |
| DE | delivery correction | `DeliveryEdit` |
| Opname | stock count | `StockOpname` |
| Surat jalan | delivery note (spec only; no model) | none |
| dibuat / update_terakhir | created / last updated | on `ReferenceDocument` |
| batal | cancelled | |

## Status at a glance (2026-12-09, commit df8dc4a)

Live: sign-in, master registration. Schema-only: every document and stock table (it exists and is tested, but nothing writes it). Spec-only: the purchasing, sales and stock screens in `docs/`.
