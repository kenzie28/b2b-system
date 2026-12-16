# b2b-system map

A System map of this repo. Object cards cover the nouns; process cards cover the flows that run; an index lists what each change hits. The code stays the source of truth; cards cite it and record the decisions behind it.

## Where things live

| Folder | What it holds |
|---|---|
| [CONTEXT.md](CONTEXT.md) | how to walk the map, and what each universe means |
| [objects/](objects/CONTEXT.md) | one card per model, in clusters: masters, documents, inbound, outbound, stock, gudang, platform |
| [effects/](effects/CONTEXT.md) | "changing X: open these cards", known drift, what points in from outside |
| [processes/](processes/CONTEXT.md) | the 13 flows that run: System Controls, sign-in, registration, seed, Pembelian, order CSV (allocates) → fulfillment, pending release, pending reserve, KP, Pindah barang, Cetak Barcode, Tugas Opname |
| [_meta/schema.md](_meta/schema.md) | card types, frontmatter, the four universes |
| `_templates/`, `_tools/` | card starters; `index.py` and `links.py` |

## Glossary (product word = code name)

| Word | Meaning | Code |
|---|---|---|
| Barang | item / SKU, 7-digit id | `Barang` |
| Lokasi stock | a stock place. One gudang: its lantai (floor, `settings.GUDANG_ID`, default `GDG01`), rak (shelf), packing; outside it delivery (DLV01 truck, OUT01 handed over, after which a store's stock is not tracked) | `LokasiStock` |
| Lantai | the gudang floor: stock that has no rak yet | `LokasiStock` tipe LANTAI |
| BR / BL | Barang Rusak / Barang Hilang: stock that left every lokasi, and can come back (kembali); no admin screen for now | `BarangRusak`, `BarangLost` |
| Lokasi customer | a customer's store + ship-to address | `LokasiCustomer` |
| PIC | contact person | `SupplierPIC`, `CustomerPIC` |
| Pembelian | purchasing (inbound); sidebar dropdown "Pembelian": Purchase Order, Saran Purchase Order | PO, PB, PE |
| Saran Purchase Order | a suggestion to buy, one per Order Ditolak line (barang, qty); not a document, never deleted; status Pending / Dalam Proses (on a PO) / Fulfilled (PO received) / Dismissed (System Controls list only); a PB Edit that lowers qty makes a new one | `SaranPurchaseOrder`, `SaranDismissAkses` |
| PB / Penerimaan barang | goods receipt against a PO | `PenerimaanBarang` |
| PE | correction of a receipt (Salah Kirim / Barang Rusak) | `PenerimaanBarangEdit` |
| Penjualan | sales (outbound); sidebar group "Penjualan" | SO, KO, TO, OO, WO, DE, KP |
| Konsinyasi | consignment: KO sends stock, KP reports monthly sales | `KonsinyasiOrder`, `KonsinyasiPenjualan` |
| Konsinyasi lokasi | a consignment store (not a lokasi stock) and the stock still ours there | `KonsinyasiLokasi`, `KonsinyasiStock` |
| WO | work order: the picking list for one order | `WorkOrder` |
| OD / Order Ditolak | what an order asked for and did not get at its allocation; at most one per order, review-only | `OrderDitolak` |
| Alokasi | deciding an order once: `qty_komputer` snapshot, `qty_alokasi` per line, OD for the rest, WO + claims; at CSV confirm or on release from PENDING | `reserve.allocate` |
| Lokasi available stock | the lokasi stock is sold from, in claim order: active rak by id, then the lantai | `lokasi_available_stock()` |
| PENDING | an SO / KO / TO with `min_qty_ditunggu` and some line below `min_qty_diminta`: nothing allocated, released when stock goes up; the admin may reserve free stock for it (no WO until allocated) | derived state |
| Proses Gudang | an order with a WO not yet checked out (was PICKING) | `PROSES_GUDANG` |
| BATAL (order) | a PENDING order cancelled by the admin; no OD | `OutboundOrder.batal` |
| SR / RB / RP | claim stock / close a claim's rest (checkout selisih or PENDING-order cancel; never by hand) / pack a claim | `StockReservasi`, `ReservasiBatal`, `ReservasiPacking` |
| BP / Pindah barang | move stock between lokasi | `BarangPindah` |
| Belum di rak | stock on the lantai, not yet put on a rak | `Stock` rows at the lantai |
| Denah gudang | the gudang floor plan (sidebar Gudang → Denah Gudang): its outline and the rak drawn on it, each tied to at most one RAK lokasi; saved whole with a versi check | `DenahGudang`, `DenahRak` |
| DE | delivery correction | `DeliveryEdit` |
| Opname | stock count; Tugas Opname assigns who counts what | `StockOpname`, `TugasOpname` |
| Surat jalan | delivery note (spec only; no model) | none |
| dibuat / batal | created / cancelled | on `ReferenceDocument` |

## Status at a glance

Rebuilt on main, cards verified 2026-12-11 against `de84361`. Every model card is live: Pembelian (PO, PB, PE), Penjualan (orders from CSV only and allocated at confirm, PENDING and its release, Order Ditolak, WO, claims, DE, KP), Gudang (Pindah barang, barcodes, Denah Gudang) and Opname (Tugas Opname). Not built: opname counting screens, surat jalan. One gudang (no GUDANG tipe; LANTAI + RAK) and rusak/hilang as documents, not lokasi: see [lokasi-stock](objects/masters/lokasi-stock.md) and [barang-rusak-lost](objects/stock/barang-rusak-lost.md).
