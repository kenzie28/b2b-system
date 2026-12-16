# Objects

One card per noun. Open the cluster's `_index.md` first; it is generated.

| Cluster | Holds |
|---|---|
| [masters](masters/_index.md) | partners, barang, lokasi, online stores, shared base classes |
| [documents](documents/_index.md) | `ReferenceDocument` and the header base classes every document shares |
| [inbound](inbound/_index.md) | Pembelian: PO, PB, PE, Saran Purchase Order |
| [outbound](outbound/_index.md) | Penjualan: SO/KO/TO, OO, KP, WO, DE |
| [stock](stock/_index.md) | stock rows, claims, moves, opname, the log |
| [gudang](gudang/_index.md) | warehouse and Opname module tables: locks, barcode history, the Denah Gudang floor plan, Tugas Opname, the Opname password |
| [platform](platform/_index.md) | sign-in, API key, registration registry, pending CSV |

Detail lines (`*Detail`) live on their header's card. SO, KO and TO share one card (`outbound-orders.md`), and SR, RB and RP share one (`reservasi.md`), and BR and BL (Barang Rusak, Barang Hilang) share one (`barang-rusak-lost.md`): each group shares a base class or a quantity rule, so it is always edited together.
