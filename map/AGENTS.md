# b2b-system map

A System map of this repo. Object cards cover the nouns, process cards the flows that run, and an index lists what each change hits. The code stays the source of truth; cards cite it and record the owner's decisions behind it.

## Where things live

| Folder | What it holds |
|---|---|
| [CONTEXT.md](CONTEXT.md) | how to walk the map, the universes, where truth lives |
| [objects/](objects/CONTEXT.md) | one card per model, in clusters: masters, documents, inbound, outbound, retur, stock, gudang, platform |
| [processes/](processes/CONTEXT.md) | one card per flow that runs, from sign-in to the warehouse app's picker, checker, retur and opname |
| [effects/](effects/CONTEXT.md) | "changing X: open these cards", known drift, what points in from outside |
| [_meta/schema.md](_meta/schema.md) | card types, frontmatter, the four universes |
| `_templates/`, `_tools/` | card starters; `index.py` (cluster indexes), `links.py` (link check) |

## Glossary (product word = code name)

One line each; the card holds the rest.

| Word | Meaning | Code |
|---|---|---|
| Barang | item / SKU, 7-digit id | `Barang` |
| Satuan / Kemasan | a barang's base unit / a packaging tier above it; every qty is in the base unit | `Barang.satuan`, `BarangKemasan` |
| Lokasi stock | a place stock sits: the gudang's lantai and rak, a checker area, delivery (DLV01 truck, OUT01 handed over) | `LokasiStock` |
| Lantai / Belum di rak | the gudang floor (`settings.GUDANG_ID`, default GDG01) / stock on it with no rak yet | `LokasiStock` tipe LANTAI |
| Checker area | where the picker puts a WO and the checker counts it | `LokasiStock` tipe PACKING |
| Denah gudang | the gudang floor plan, in blok, its rak tied to RAK lokasi | `DenahBlok`, `DenahRak` |
| Lokasi customer | a customer's store and ship-to address | `LokasiCustomer` |
| Konsinyasi lokasi | a consignment store (not a lokasi stock) and our stock there | `KonsinyasiLokasi`, `KonsinyasiStock` |
| PIC | contact person | `SupplierPIC`, `CustomerPIC` |
| Pembelian | purchasing: PO, PB (goods receipt), PE (receipt correction) | `PurchaseOrder`, `PenerimaanBarang`, `PenerimaanBarangEdit` |
| Saran Purchase Order | a suggestion to buy, one per Order Ditolak line; not a document | `SaranPurchaseOrder` |
| Penjualan | sales: SO, KO (konsinyasi), TO (transfer), OO (online), KP (konsinyasi sales report) | `SalesOrder` … `KonsinyasiPenjualan` |
| Alokasi | deciding an order once: snapshot, allocated qty, OD for the rest, WO and claims | `reserve.allocate` |
| PENDING / BATAL | an order waiting for stock, nothing allocated / a PENDING order the admin cancelled | derived state, `OutboundOrder.batal` |
| OD / Order Ditolak | what an order asked for and did not get at allocation | `OrderDitolak` |
| WO | work order: the picking list of one allocated order | `WorkOrder` |
| Reservasi | a claim on stock at one lokasi; not a document | `StockReservasi` |
| Proses Gudang / Proses Checker | WO not picked yet / picked, waiting for the checker's count | `PROSES_GUDANG`, `PROSES_CHECKER` |
| Warehouse app | the phone app for gudang workers: Picker, Checker, Retur, Opname | `warehouse-frontend/`, `/api/warehouse/` |
| Picker / Checker | takes a WO off the shelves to a checker area / counts it blind; the count is final | `core/sales/picking.py`, `checking.py` |
| SJ / Surat Jalan | the delivery note the checker's count makes; the admin prints it | `SuratJalan` |
| DE | delivery edit: what the customer kept differs from what was loaded | `DeliveryEdit` |
| Retur / SR, OR, KR, TR | undamaged goods back from a customer: Sales / Online Retur (one SO / OO), Konsinyasi Retur (a konsinyasi lokasi), Transfer Retur (a lokasi customer, pooled over its TOs); admin enters, the warehouse app's Retur counts it; shares one cap with DE | `SalesRetur`, `OnlineRetur`, `KonsinyasiRetur`, `TransferRetur` |
| PR / Retur Pembelian | undamaged goods sent back to a supplier; posted directly by the admin, no picking yet | `PurchaseRetur` |
| BP / Pindah barang | a move of stock between lokasi | `BarangPindah` |
| BR / BH | Barang Rusak / Barang Hilang: stock taken off every lokasi; can come back (kembali). BH was BL / `BarangLost` until 2026-12-17 | `BarangRusak`, `BarangHilang` |
| BK / Barang Ketemu | stock an opname count found beyond the computer's; never undoes a BH | `BarangKetemu` |
| Computer stock | stock on the sellable lokasi (active rak by id, then the lantai) minus open claims | `computer_stock`, `lokasi_available_stock` |
| Opname / Tugas Opname | a count of one barang on one lokasi / who counts which rak this month | `StockOpname`, `TugasOpname` |
| Tidak Sesuai / Tercatat | an opname try that does not match (three tries) / a count that stands | `OpnamePercobaan`, `core/opname/counting.py` |
| Akses | who may sign in to the admin app / the warehouse app (and use its Picker / Checker / Retur); the Opname password | `AksesB2B`, `AksesGudang`, `OpnameAkses` |
| dibuat / batal | created / cancelled | `ReferenceDocument` |
| Transformer / no sumber / MS | until cutover, the separate repo that copies app80 and konsinyasi into b2b / a copied document's source number / Migrasi Stock, stock set to match them | `core/ingest/`, `ReferenceDocument.no_sumber`, `MigrasiStock` |

## Status

Each card's `verified:` line is its status, and each cluster's `_index.md` lists them. `PENDING` in place of a commit means the code the card was checked against is not committed yet. Not built: an admin "Hasil Opname" list of the counts.
